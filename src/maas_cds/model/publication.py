"""Custom CDS model definition for publication"""

from datetime import timedelta
import logging
import typing

from opensearchpy import Keyword
from maas_cds.model.datatake_s1 import CdsDatatakeS1
from maas_cds.model.anomaly_mixin import AnomalyMixin
from maas_cds.model.deletable_mixin import DeletableMixin
from maas_cds.model.dynamic_partition_mixin import DynamicPartitionMixin
from maas_cds.model.product_datatake_mixin import ProductDatatakeMixin

from maas_cds.model import generated
import maas_cds.model.cds_completeness as cds_completeness_model


__all__ = ["CdsPublication"]


LOGGER = logging.getLogger("CdsPublication")


class CdsPublication(
    DeletableMixin,
    DynamicPartitionMixin,
    AnomalyMixin,
    ProductDatatakeMixin,
    generated.CdsPublication,
):
    """CdsPublication custom"""

    cams_tickets = Keyword(multi=True)

    # CAMS ticket propagated from the publication's datatake (datatake.last_attached_ticket).
    # Kept distinct from ``cams_tickets`` which holds direct correlations.
    datatake_cams_ticket = Keyword()

    _PARTITION_FIELDS = [
        "publication_date",
    ]

    def mark_as_deleted(self, issue: "DeletionIssue", service_ids: dict = None):
        """Populate attributes to reflect deletion from the interface.

        Args:
            issue (DeletionIssue): issue
            service_ids (dict): Unused. Defaults to None
        """
        self.deletion_issue = issue.key
        self.deletion_date = issue.deletion_date
        self.deletion_cause = issue.deletion_cause

    def unmark_as_deleted(
        self, issue: "DeletionIssue", service_ids: dict = None
    ) -> bool:
        """Revert the deletion attributes set by `issue`.

        A publication is already scoped to a single service by its service_type /
        service_id, so its deletion attributes are flat and there is nothing to
        iterate over.

        Publications marked before the deletion issue was recorded have no
        deletion_issue: they cannot be attributed to a ticket and are left alone.

        Args:
            issue (DeletionIssue): issue whose marks must be reverted
            service_ids (dict): Unused. Defaults to None

        Returns:
            bool: True if the publication was modified
        """
        if getattr(self, "deletion_issue", None) != issue.key:
            return False

        changed = False

        for name in ("deletion_issue", "deletion_date", "deletion_cause"):
            changed |= self.remove_field(name)

        return changed

    def deletion_trace(self) -> typing.Tuple[bool, typing.Optional[str]]:
        """Trace whether this publication has been deleted from its service.

        Same contract as CdsProduct.deletion_trace, read by the S1 / S2 compute of
        the per-service completeness. Reads the flat attributes set by
        :meth:`mark_as_deleted`: publications marked before the deletion issue was
        recorded only have the deletion date.

        Returns:
            tuple: ``(to_be_deleted, deletion_issue)`` where ``to_be_deleted`` is
                True when the publication has been deleted from its service, and
                ``deletion_issue`` is the related Jira issue key if available.
        """
        deletion_issue = getattr(self, "deletion_issue", None)

        if not deletion_issue and not getattr(self, "deletion_date", None):
            return False, None

        return True, deletion_issue

    def deletion_trace_by_interface(
        self,
    ) -> typing.Dict[str, typing.Tuple[bool, typing.Optional[str]]]:
        """Trace deletion split by interface type (``DD`` / ``LTA``).

        Same contract as CdsProduct.deletion_trace_by_interface. A publication is
        scoped to a single service, so its deletion is only reported on the
        interface of its own ``service_type``.

        Returns:
            dict: ``{"DD": (deleted, issue), "LTA": (deleted, issue)}``
        """
        trace = {"DD": (False, None), "LTA": (False, None)}

        if self.service_type in trace:
            trace[self.service_type] = self.deletion_trace()

        return trace

    @property
    def completeness_document_index(self):

        target_index = cds_completeness_model.CdsCompleteness(
            mission=self.mission,
            satellite_unit=self.satellite_unit,
            service_type=self.service_type,
            service_id=self.service_id,
        ).partition_index_name

        return target_index

    @property
    def completeness_document_class(self):

        target_model_class_name = f"CdsCompleteness{self.mission}"

        target_model_class = getattr(
            cds_completeness_model,
            target_model_class_name,
            cds_completeness_model.CdsCompleteness,
        )

        return target_model_class

    def get_completeness_document(self):

        target_model_class = f"CdsCompleteness{self.mission}"

        datatake_doc = getattr(
            cds_completeness_model,
            target_model_class,
            cds_completeness_model.CdsCompleteness,
        ).get_by_id(
            f"{self.satellite_unit}-{self.datatake_id}",
            [self.completeness_document_index],
        )

        return datatake_doc

    def check_datatake_id(self):
        """Attach an S1 ERRMAT publication to its RFC datatake

        Its name carries no datatake id, so the consolidation leaves it at
        DATATAKE_ID_MISSING_VALUE and the per-service completeness skipped every
        one of them: ERRMAT stayed at 0 % on every RFC datatake (prod, 116,026
        ERRMAT publications, none with a datatake id on 2026-12-04). Same rule
        as the attachment of the product (CdsProductS1.get_compute_key).
        """
        if (
            self.mission != "S1"
            or not self.product_type
            or not CdsDatatakeS1.is_errmat(self.product_type)
            or not self.sensing_end_date
        ):
            return

        delta = timedelta(seconds=CdsDatatakeS1.MATCHING_DELTA_PRODUCTS)
        datatake = CdsDatatakeS1.nearest_errmat_datatake(
            self.sensing_end_date,
            list(
                CdsDatatakeS1.errmat_datatakes_search(
                    self.satellite_unit,
                    self.product_type,
                    self.sensing_end_date - delta,
                    self.sensing_end_date + delta,
                ).execute()
            ),
        )

        if datatake is None:
            LOGGER.warning("No RFC datatake for publication %s", self.name)
            return

        self.datatake_id = datatake.datatake_id

    @property
    def completeness_key(self):
        """This is only made and tested for S1 and S2

        Returns:
            dict: a dict that contains all information to compute completeness
        """
        return {
            "index": self.completeness_document_index,
            "class": self.completeness_document_class,
            "key": "-".join(
                [
                    self.satellite_unit,
                    self.datatake_id,
                ]
            ),
            "satellite_unit": self.satellite_unit,
            "datatake_id": self.datatake_id,
            "product_type": self.product_type,
            "product_level": self.product_level,
            "service_type": self.service_type,
            "service_id": self.service_id,
        }

    @property
    def completeness_splitted_document_index(self):

        target_index = cds_completeness_model.CdsCompletenessSplitted(
            mission=self.mission,
            satellite_unit=self.satellite_unit,
            service_type=self.service_type,
            service_id=self.service_id,
        ).partition_index_name

        return target_index

    @property
    def completeness_splitted_document_class(self):

        target_model_class_name = f"CdsCompletenessSplitted{self.mission}"

        target_model_class = getattr(
            cds_completeness_model,
            target_model_class_name,
            cds_completeness_model.CdsCompletenessSplitted,
        )

        return target_model_class

    def get_completeness_splitted_document(self):

        target_model_class = f"CdsCompletenessSplitted{self.mission}"

        datatake_doc_id = self.completeness_splitted_key["key"]
        datatake_doc = getattr(
            cds_completeness_model,
            target_model_class,
            cds_completeness_model.CdsCompletenessSplitted,
        ).get_by_id(
            datatake_doc_id,
            [self.completeness_splitted_document_index],
        )

        return datatake_doc

    @property
    def completeness_splitted_key(self):
        """This is only made and tested for S3 and S5

        Returns:
            dict: a dict that contains all information to compute completeness grouped
        """
        return {
            "index": self.completeness_splitted_document_index,
            "class": self.completeness_splitted_document_class,
            "key": "-".join(
                [
                    self.datatake_id,  # Already prefixed by satellite
                    self.timeliness,
                    self.product_type,
                ]
            ),
            "mission": self.mission,
            "satellite_unit": self.satellite_unit,
            "datatake_id": self.datatake_id,
            "product_type": self.product_type,
            "product_level": self.product_level,
            "timeliness": self.timeliness,  # Needed for s3-s5
            "service_type": self.service_type,
            "service_id": self.service_id,
        }
