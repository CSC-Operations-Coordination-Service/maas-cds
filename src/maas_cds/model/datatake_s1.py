"""Datatake S1 model definition"""

from datetime import timedelta
import logging
from typing import Callable
from opensearchpy import Q

from maas_cds.model.datatake import CdsDatatake
from maas_cds.model import CdsProduct

# the one find_brother_products_scan searches with: it has the deletion trace
from maas_cds.model.product import CdsProduct as CdsProductWithDeletion
from maas_cds.lib.config import get_good_threshold_config_from_value
from maas_cds.lib.periodutils import (
    compute_total_sensing_product,
    compute_uncovered_sensing,
    Period,
    DuplicationCandidate,
)

from maas_cds.model.enumeration import CompletenessScope

from maas_cds.lib import tolerance


__all__ = ["CdsDatatakeS1"]


LOGGER = logging.getLogger("CdsModelDatatakeS1")


class CdsDatatakeS1(CdsDatatake):
    """CdsDatatake custom class for Sentinel 1"""

    EXCLUDES_PRODUCTED_TYPES = ["AMALFI_REPORT"]

    # Take care of this some datatake are near less than 3s
    MATCHING_DELTA_PRODUCTS = 600  # 15 min

    AI_RAW_PRODUCT_TYPE = "AI_RAW__0_"

    MINIMUM_PERCENTAGE_OVERLAPPING_AREA = {
        "OCN": {"0": 20, "2024-06-06T13:20:00.000Z": 17},
        "SLC": {"0": 0},
    }

    REFERENCE_PRODUCT_TYPE_SENSING = "RAW__0S"

    DEFAULT_MASKS_APPLIED = "EU"

    PRODUCT_TYPES_OVER_SPECIFIC_AREA = {
        "IW": ["OCN"],
        "EW": ["OCN", "SLC"],
        "SM": ["OCN"],
    }

    L0_RAW__PRODUCT_TYPE = ["RAW__0A", "RAW__0C", "RAW__0N", "RAW__0S"]
    L1_SLC__PRODUCT_TYPE = ["SLC__1A", "SLC__1S"]
    L1_GRDH_PRODUCT_TYPE = ["GRDH_1A", "GRDH_1S"]
    L1_GRDM_PRODUCT_TYPE = ["GRDM_1A", "GRDM_1S"]
    L2_OCN__PRODUCT_TYPE = ["OCN__2A", "OCN__2S"]
    LA__PRODUCT_TYPE = ["ETA__AX"]

    @staticmethod
    def is_errmat(product_type):
        """AMH_ERRMAT / AMV_ERRMAT: one per RFC datatake, no datatake id in the name"""
        return "ERRMAT" in product_type

    @staticmethod
    def errmat_datatakes_search(satellite_unit, product_type, start, end):
        """RFC datatakes an ERRMAT can belong to, observed between start and end

        AMH_ERRMAT goes with the DH datatake, AMV_ERRMAT with the DV one.

        Returns:
            Search: on the cds-datatake index, whatever the calling class
        """
        return (
            CdsDatatakeS1.search()
            .filter("term", satellite_unit=satellite_unit)
            .filter("term", instrument_mode="RFC")
            .filter("term", polarization=f"D{product_type[2]}")
            .filter("range", observation_time_start={"lte": end})
            .filter("range", observation_time_stop={"gte": start})
        )

    @staticmethod
    def nearest_errmat_datatake(sensing_end_date, datatakes):
        """The RFC datatake an ERRMAT belongs to: the nearest to its sensing end

        An ERRMAT senses from 2000-01-01 to a few seconds after the start of its
        RFC datatake (2 to 6.3 s for the 218 S1C / S1D ones of 2026-11-21 to
        2026-12-03). Its sensing start says nothing, so the overlap that ranks
        the other products would give every RFC datatake before it a full
        overlap. The distance of the sensing end to the observation ranks them,
        0 inside it; the earliest datatake wins a tie, so the attachment and the
        count of the completeness always pick the same one.

        Returns:
            CdsDatatakeS1: the nearest datatake, None without candidate
        """

        def distance(datatake):
            start = datatake.observation_time_start
            stop = datatake.observation_time_stop

            if sensing_end_date < start:
                return (start - sensing_end_date).total_seconds()
            if sensing_end_date > stop:
                return (sensing_end_date - stop).total_seconds()
            return 0

        return min(
            datatakes,
            key=lambda d: (distance(d), d.observation_time_start),
            default=None,
        )

    def brother_datatake_filter(self, product_type):
        """Override: the ERRMAT of this datatake are found by time, not by id

        The id stored on an ERRMAT is not reliable: the compute sets it in the
        same pass that counts it, before the update is written, and every
        consolidation scrambled it until the fix in fill_common_attributes
        (prod, 2026-12-02). Its sensing end, within MATCHING_DELTA_PRODUCTS of the
        observation, is; the ones nearer to another RFC datatake are left out by
        get_datatake_product_type_brother.
        """
        if self.is_errmat(product_type):
            return Q(
                "range",
                sensing_end_date={
                    "gte": self.observation_time_start
                    - timedelta(seconds=self.MATCHING_DELTA_PRODUCTS),
                    "lte": self.observation_time_stop
                    + timedelta(seconds=self.MATCHING_DELTA_PRODUCTS),
                },
            )

        return super().brother_datatake_filter(product_type)

    def keep_own_errmat(self, product_type, products):
        """The ERRMAT found by time whose nearest RFC datatake is this one

        Args:
            product_type (str): AMH_ERRMAT or AMV_ERRMAT
            products (iterable): the ERRMAT found by brother_datatake_filter

        Returns:
            list: the ERRMAT of this datatake
        """
        products = list(products)

        if not products:
            return products

        margin = timedelta(seconds=2 * self.MATCHING_DELTA_PRODUCTS)
        neighbours = list(
            self.errmat_datatakes_search(
                self.satellite_unit,
                product_type,
                self.observation_time_start - margin,
                self.observation_time_stop + margin,
            )
            .extra(size=50)
            .execute()
        )
        # this datatake too, whichever index it comes from (cds-completeness-*)
        neighbours.append(self)

        return [
            product
            for product in products
            if product.sensing_end_date
            and self.nearest_errmat_datatake(
                product.sensing_end_date, neighbours
            ).datatake_id
            == self.datatake_id
        ]

    @staticmethod
    def is_product_type_without_datatake_id(product_type):
        if product_type == "AI_RAW__0_":
            return True
        elif "ERRMAT" in product_type:
            return True
        else:
            return False

    def product_type_with_missing_periods(self, product_type: str) -> bool:
        """Do we want missing periods for this product type ?"""
        return not product_type.startswith("RF") and product_type.endswith("RAW__0S")

    def product_type_with_duplicated(self, product_type: str) -> bool:
        """Do we want check duplicated for this product type ?"""

        return product_type not in ("AMH_ERRMAT", "AMV_ERRMAT")

    def impact_other_calculation(self, compute_key):
        """Reference product sensing provide expected for OCN or SLC

        Args:
            compute_key (tuple): the key of the compute that will be execute

        Returns:
            list(tuple): compute keys default: []
        """

        compute_product_type = compute_key[1]

        extra_compute_key = []

        if "SLC" in compute_key[1]:

            eta_product_type = f"{compute_key[1][:2]}_ETA__AX"

            if eta_product_type in self.get_all_product_types():

                return [(compute_key[0], eta_product_type)]

        if self.REFERENCE_PRODUCT_TYPE_SENSING in compute_product_type:
            # build compute key to process
            product_types_to_compute = [
                product_type
                for product_type in self.get_all_product_types()
                if self.product_type_over_specific_area(product_type)
            ]

            extra_compute_key = [
                (compute_key[0], product_type)
                for product_type in product_types_to_compute
            ]

        return extra_compute_key

    def get_compute_method(self, product_type: str) -> Callable:
        """Factory that returns the aggregation method for a product type

        Args:
            product_type (str): the product type where we want the compute method

        Returns:
            callable: the method to compute the completeness value
        """

        if "ETA" in product_type:
            # number of brother files
            compute_method = len
        elif "ERRMAT" in product_type:
            compute_method = len
        else:
            # compute total sensing product
            compute_method = compute_total_sensing_product

        return compute_method

    def compute_local_value(self, product_type, related_documents=None):
        """Compute local value for a specific product_type"""

        LOGGER.debug(
            "[%s] - Compute local value for %s",
            self.datatake_id,
            product_type,
        )

        # Find related products for the datatake (brothers)
        brother_of_datatake_documents = self.get_datatake_product_type_brother(
            product_type
        )

        # Compute the local completeness value
        compute_method = self.get_compute_method(product_type)
        value = compute_method(brother_of_datatake_documents)

        if product_type == self.AI_RAW_PRODUCT_TYPE:
            # only the sensing its own AI_RAW leave uncovered: a datatake never
            # loses completeness, and the neighbours' AI_RAW are neither
            # duplicates nor missing periods of this one
            value += compute_uncovered_sensing(
                self.get_ai_raw_of_other_datatakes(),
                [
                    Period(product.start, product.end)
                    for product in brother_of_datatake_documents
                ],
            )

        if related_documents is not None:
            related_documents.extend(brother_of_datatake_documents)
        return value

    def get_ai_raw_of_other_datatakes(self):
        """Sensing of the AI_RAW attached to another datatake, inside this one

        An AI_RAW is attached to the AIS datatake sharing the most sensing with it
        (CdsProductS1.get_compute_key). One over several datatakes, or a long one
        beside a short datatake, also covers its neighbours: they count it too,
        clipped to their observation. Same rule as
        CdsProductS1.counts_for_other_ai_datatake.

        Returns:
            list(Period): sensing periods inside the observation, unsorted
        """
        if not self.timeliness:
            return []

        cache_key = (self.AI_RAW_PRODUCT_TYPE, "other datatakes")

        if (
            self._brother_products_cache is not None
            and cache_key in self._brother_products_cache
        ):
            products = self._brother_products_cache[cache_key]

        else:
            completeness_service = self.get_service_for_completeness()

            if not completeness_service:
                return []

            # deleted products included, filtered below as the brothers are
            products = list(
                CdsProductWithDeletion.search()
                .filter("term", satellite_unit=self.satellite_unit)
                .filter("term", product_type=self.AI_RAW_PRODUCT_TYPE)
                .filter("term", timeliness=self.timeliness)
                .filter("terms", prip_service=completeness_service)
                .filter("exists", field="prip_id")
                .filter("range", sensing_start_date={"lt": self.observation_time_stop})
                .filter("range", sensing_end_date={"gt": self.observation_time_start})
                .exclude("term", datatake_id=self.datatake_id)
                .params(ignore=404, ignore_unavailable=True)
                .scan()
            )

            if self._brother_products_cache is not None:
                self._brother_products_cache[cache_key] = products

        periods = []

        for product in products:
            if not (product.sensing_start_date and product.sensing_end_date):
                continue

            to_be_deleted, _ = product.deletion_trace()

            # live pass: as the brothers, the deleted products do not count
            if to_be_deleted and not self._include_deleted_products:
                continue

            start = max(product.sensing_start_date, self.observation_time_start)
            end = min(product.sensing_end_date, self.observation_time_stop)

            if start < end:
                periods.append(Period(start, end))

        return periods

    def add_prefix_instrument(self, product_type):
        """Add instrument mode at the given product_type

        Note:
            for the SM instrument mode it is S{instrument_swath}_product_type

        Args:
            product_type (str): type of product

        Returns:
            str: product_type prefixed by the instrument mode
        """

        if self.instrument_mode == "SM":
            product_type_with_instrument = f"S{self.instrument_swath}_{product_type}"
        elif self.instrument_mode == "AN":
            product_type_with_instrument = f"N{self.instrument_swath}_{product_type}"
        elif self.instrument_mode == "ZS":
            product_type_with_instrument = f"Z{self.instrument_swath}_{product_type}"
        else:
            product_type_with_instrument = f"{self.instrument_mode[:2]}_{product_type}"

        return product_type_with_instrument

    def product_type_over_specific_area(self, product_type):
        """Get the information if the product type is concerned by specific area completeness

        Args:
            product_type (str): type of the product

        Returns:
            bool: True if the product type is over specific area
        """

        # return false if one of the product type over specific area is in the product type
        datatake_product_type_over_specific_area = (
            self.PRODUCT_TYPES_OVER_SPECIFIC_AREA.get(self.instrument_mode)
        )

        is_product_type_over_specific_area = False

        if datatake_product_type_over_specific_area:
            is_product_type_over_specific_area = not all(
                excluded_product not in product_type
                for excluded_product in datatake_product_type_over_specific_area
            )

        return is_product_type_over_specific_area

    def evaluate_global_expected(self, key_field):
        global_expected = {}

        products_types_expected_list = self.get_all_product_types()

        for product_type in products_types_expected_list:
            expected_for_product_type = self.get_expected_from_product_type(
                product_type
            )

            for key, value in expected_for_product_type.items():
                if key not in global_expected:
                    global_expected[key] = 0

                global_expected[key] += value

        if not global_expected:
            LOGGER.warning(
                "[%s] - No global expected : %s",
                self.datatake_id,
                self.instrument_mode,
            )

        return global_expected.get(key_field, 0)

    def get_expected_value_over_speficic_area(self, product_type):
        """Evaluate expected value for a product type over specific area

        Args:
            product_type (str): the product type

        Returns:
            int: The sensing value of L0 product that intersect the specific area mask
        """

        reference_product_type = self.add_prefix_instrument(
            CdsDatatakeS1.REFERENCE_PRODUCT_TYPE_SENSING
        )

        LOGGER.debug(
            "[%s] - Over specific area expected using product_type : %s",
            self.datatake_id,
            reference_product_type,
        )

        query_scan = self.find_brother_products_scan(reference_product_type)

        raw_l0_sensing_period = []
        type_of_area = product_type[3:6]

        for product in query_scan:
            target_attr_coverage = f"{type_of_area}{self.COVERING_AREA_FIELD}"

            config = self.MINIMUM_PERCENTAGE_OVERLAPPING_AREA.get(type_of_area)
            (_, target_threshold) = get_good_threshold_config_from_value(
                config, str(product.publication_date)
            )
            if getattr(product, target_attr_coverage, 0) > target_threshold:
                raw_l0_sensing_period.append(
                    Period(product.sensing_start_date, product.sensing_end_date)
                )
        l0_sensing_over_specific_area = 0
        for l0_sensing in raw_l0_sensing_period:
            l0_sensing_over_specific_area += (
                l0_sensing.end - l0_sensing.start
            ).total_seconds() * 1000000

        slices_tolerance = len(
            raw_l0_sensing_period
        ) * tolerance.get_completeness_tolerance(
            self.COMPLETENESS_TOLERANCE,
            self.mission,
            CompletenessScope.SLICE,
            product_type,
        )
        return int(l0_sensing_over_specific_area + slices_tolerance)

    def get_slc_1s_count(self):
        """Count all SLC__1S products that are linked to the datatake

        Returns:
            int: count of products
        """
        search = (
            CdsProduct.search()
            .filter("term", datatake_id=self.datatake_id)
            .filter("term", satellite_unit=self.satellite_unit)
            .filter(
                "range",
                sensing_start_date={
                    "lte": self.observation_time_stop + timedelta(hours=1)
                },
            )
            .filter(
                "range",
                sensing_end_date={
                    "gte": self.observation_time_start - timedelta(hours=1)
                },
            )
            .filter("term", product_type=self.add_prefix_instrument("SLC__1S"))
        )

        count = search.count()

        return count

    def get_expected_from_product_type(self, product_type):
        """Evaluate expected for a specific product_type

        Args:
            product_type (str): product_type that we want to get the local expected

        Returns:
            dict: The expected value of this datatake for the given product_type
        """

        if "ETA" in product_type:
            etad = self.get_slc_1s_count()
            return {"etad": etad}

        if "ERRMAT" in product_type:
            return {"errmat": 1}

        sensing_value = 0

        # nominal
        if self.l0_sensing_duration:
            sensing_value = self.l0_sensing_duration

        if self.product_type_over_specific_area(product_type):
            sensing_value = self.get_expected_value_over_speficic_area(product_type)

        # specific
        if product_type == "RF_RAW__0S":
            latest_rf_sensing_value = 2690000
            if self.satellite_unit in ("S1A", "S1B"):
                sensing_value = 2800000
            elif self.satellite_unit in ("S1C", "S1D"):
                sensing_value = 2690000
            else:
                sensing_value = latest_rf_sensing_value
                LOGGER.warning(
                    "[%s] - Missing specific satellite rf expected : %s",
                    self.datatake_id,
                    self.satellite_unit,
                )

        # apply tolerance if we have sensing value
        if sensing_value:
            tolerance_value = tolerance.get_completeness_tolerance(
                self.COMPLETENESS_TOLERANCE,
                self.mission,
                CompletenessScope.LOCAL,
                product_type,
            )
            sensing_value += tolerance_value

            # avoid negative sensing
            sensing_value = max(0, sensing_value)

        return {"sensing": sensing_value}

    def get_all_product_types(
        self,
    ):
        """Return all product type expected for this datatake

        Returns:
            list: List of all product type expected for this datatake
        """

        s1_expected_from_instrument_mode = {
            "IW": self.L0_RAW__PRODUCT_TYPE
            + self.L1_SLC__PRODUCT_TYPE
            + self.L1_GRDH_PRODUCT_TYPE
            + self.L2_OCN__PRODUCT_TYPE
            + self.LA__PRODUCT_TYPE,
            "EW": self.L0_RAW__PRODUCT_TYPE
            + self.L1_SLC__PRODUCT_TYPE
            + self.L1_GRDM_PRODUCT_TYPE
            + self.L2_OCN__PRODUCT_TYPE
            + self.LA__PRODUCT_TYPE,
            "SM": self.L0_RAW__PRODUCT_TYPE
            + self.L1_SLC__PRODUCT_TYPE
            + self.L1_GRDH_PRODUCT_TYPE
            + self.L2_OCN__PRODUCT_TYPE
            + self.LA__PRODUCT_TYPE,
            "WV": self.L0_RAW__PRODUCT_TYPE
            + self.L1_SLC__PRODUCT_TYPE
            + self.L2_OCN__PRODUCT_TYPE,
            "RFC": ["RAW__0S"],
            "AN": ["RAW__0S"],
            "EN": ["RAW__0S"],
            "ZS": ["RAW__0S"],
            "ZI": ["RAW__0S"],
            "ZE": ["RAW__0S"],
            "ZW": ["RAW__0S"],
            "AIS": ["RAW__0_"],
        }

        if self.instrument_mode[:2] not in [
            key[:2] for key in s1_expected_from_instrument_mode
        ]:
            LOGGER.warning(
                "[%s] - No instrument mode expected : %s",
                self.datatake_id,
                self.instrument_mode,
            )

            return []

        expected_product_type = [
            self.add_prefix_instrument(product_type)
            for product_type in s1_expected_from_instrument_mode.get(
                self.instrument_mode, []
            )
        ]

        if not expected_product_type:
            LOGGER.warning(
                "[%s] - No product type expected : %s",
                self.datatake_id,
                self.instrument_mode,
            )

        if self.instrument_mode == "RFC":
            expected_product_type.append(f"AM{self.polarization[1]}_ERRMAT")

        return expected_product_type

    def evaluate_local_expected(self, key_field):
        """Get local expected for a key who is the product_type

        Args:
            key_field (str): key of the expected (in this case the product type)

        Returns:
            dict: expected value for this kind of product
        """
        local_expected_for_product_type = self.get_expected_from_product_type(key_field)

        key_field_value = self.get_global_key_field(key_field)

        expected_value = local_expected_for_product_type.get(key_field_value, None)

        return expected_value

    def find_product_without_datatake_id(self, product_type):
        # We match all product between observation ± delta in seconds
        if product_type == "AI_RAW__0_":
            query = Q(
                "bool",
                filter=[
                    Q("term", satellite_unit=self.satellite_unit),
                    Q("term", timeliness=self.timeliness),
                    Q("term", instrument_mode="AI"),
                    Q("term", product_type="AI_RAW__0_"),
                    Q(
                        "range",
                        sensing_start_date={"gte": self.observation_time_start},
                    ),
                    Q(
                        "range",
                        sensing_end_date={"lte": self.observation_time_stop},
                    ),
                ],
            )

        elif "ERRMAT" in product_type:
            start_date = self.observation_time_stop - timedelta(
                seconds=self.MATCHING_DELTA_PRODUCTS
            )
            end_date = self.observation_time_stop + timedelta(
                seconds=self.MATCHING_DELTA_PRODUCTS
            )

            query = Q(
                "bool",
                filter=[
                    Q("term", satellite_unit=self.satellite_unit),
                    Q("term", product_type=product_type),
                    Q(
                        "range",
                        sensing_end_date={"gte": start_date},
                    ),
                    Q(
                        "range",
                        sensing_end_date={"lte": end_date},
                    ),
                ],
            )
        else:
            LOGGER.warning("Unhandle product_type %s", product_type)

        completeness_service = self.get_service_for_completeness()

        if not completeness_service:
            LOGGER.warning(
                "Try to compute completess but no service identified : %s %s",
                self.satellite_unit,
                product_type,
            )
            completeness_service = ["NO_SERVICE_FOR_THIS"]

        search_request = (
            CdsProduct.search()
            .filter("terms", prip_service=completeness_service)
            .filter("exists", field="prip_id")
            .query(query)
            .params(ignore=404, ignore_unavailable=True)
        )

        query_scan = search_request.scan()

        return query_scan

    def get_datatake_product_type_brother(self, product_type):
        """Get CdsProduct whith the same product type and the same datatake_id

        Args:
            product_type (str): the product type we want to have on the products

        Returns:
            [CdsProduct] : Array of Product that have the product_type
        """
        # TODO MAAS_CDS-1236: make a single query to find all the whole brotherhood

        # Fetch all products once (deleted included): the result is cached and
        # shared by both completeness passes. The deleted products are filtered
        # out in memory during the live pass.
        query_scan = self.find_brother_products_scan(product_type, include_deleted=True)

        if self.is_errmat(product_type):
            query_scan = self.keep_own_errmat(product_type, query_scan)

        brother_of_datatake_documents = []

        for product in query_scan:
            if (
                product.sensing_duration
                and product.sensing_start_date
                and product.sensing_end_date
            ):
                # Keep the product identity and deletion trace so duplicated items
                # can be reported. Only ``start`` / ``end`` are used by the
                # completeness compute, so a DuplicationCandidate is a drop-in
                # replacement for Period.
                to_be_deleted, deletion_issue = product.deletion_trace()

                # Live pass ignores the products already deleted.
                if to_be_deleted and not self._include_deleted_products:
                    continue

                by_interface = product.deletion_trace_by_interface()
                dd_deleted, dd_issue = by_interface["DD"]
                lta_deleted, lta_issue = by_interface["LTA"]

                brother_of_datatake_documents.append(
                    DuplicationCandidate(
                        product.name,
                        product.sensing_start_date,
                        product.sensing_end_date,
                        to_be_deleted,
                        deletion_issue,
                        dd_deleted,
                        dd_issue,
                        lta_deleted,
                        lta_issue,
                        getattr(product, "prip_publication_date", None),
                        getattr(product, "dddas_name", None),
                    )
                )

            else:
                LOGGER.warning(
                    "[%s][%s] - Failed to add it in document brothers [ %s, %s]",
                    self.datatake_id,
                    product.key,
                    product.sensing_start_date,
                    product.sensing_end_date,
                )

        # Sort document by sensing date
        brother_of_datatake_documents.sort(
            key=lambda product: (product.start, product.end)
        )

        return brother_of_datatake_documents

    def get_global_key_field(self, product_type):
        """Override

        Note:
            For sentinel they are only one type of data called sensing

        Args:
            product_type (str): the product_type to get the global key

        Returns:
            str: the global key
        """
        # Product Level A case :
        if "ETA" in product_type:
            return "etad"

        if "ERRMAT" in product_type:
            return "errmat"

        # Unique aggregation in s1
        return "sensing"

    def evaluate_all_global_expected(self):
        """Return global expected

        Returns:
            dict: The global expected of this datatake
        """
        global_expected = {}

        product_types_expected = self.get_all_product_types()

        for product_type in product_types_expected:
            expected_for_product_level = self.get_expected_from_product_type(
                product_type
            )

            for key, value in expected_for_product_level.items():
                if key not in global_expected:
                    global_expected[key] = 0

                global_expected[key] += value

        if not global_expected:
            LOGGER.warning(
                "[%s] - No global expected : %s",
                self.datatake_id,
                self.instrument_mode,
            )

        return global_expected

    def get_related_documents_query(self) -> Q:
        """override"""

        # Default behaviour
        return Q(
            "bool",
            filter=[
                Q("term", satellite_unit=self.satellite_unit),
                Q("term", datatake_id=self.datatake_id),
                Q(
                    "range",
                    sensing_start_date={
                        "lte": self.observation_time_stop + timedelta(hours=1)
                    },
                ),
                Q(
                    "range",
                    sensing_end_date={
                        "gte": self.observation_time_start - timedelta(hours=1)
                    },
                ),
            ],
        )
