"""S1 ERRMAT: attachment to the RFC datatake and completeness (prod case 2026-12-02)

S1C datatakes 86766 (RFC DH) and 86767 (RFC DV) showed ERRMAT at 0 % while
S1C_OPER_AMH_ERRMAT_..._20261202T065422 and S1C_OPER_AMV_ERRMAT_..._20261202T065442
were on every interface. The products carried 23105115521328 / 23105115521329: each
consolidation read their stored decimal id as hex. The publications carried no id
at all, so the per-service completeness skipped them.
"""

from datetime import datetime, UTC
from types import SimpleNamespace
from unittest.mock import patch

import opensearchpy
import pytest

from maas_cds import model
from maas_cds.engines.compute.compute_completeness_v2 import ComputeCompletenessEngineV2
from maas_cds.engines.reports import ProductConsolidatorEngine
from maas_cds.model.cds_completeness import CdsCompletenessS1
from maas_cds.model.datatake_s1 import CdsDatatakeS1
from maas_cds.model.publication import CdsPublication


def _date(value):
    return datetime.strptime(value, "%Y%m%dT%H%M%S.%f").replace(tzinfo=UTC)


def _rfc(datatake_id, polarization, start, stop, cls=CdsDatatakeS1, **fields):
    datatake = cls(
        datatake_id=datatake_id,
        satellite_unit="S1C",
        mission="S1",
        instrument_mode="RFC",
        polarization=polarization,
        observation_time_start=_date(start),
        observation_time_stop=_date(stop),
        timeliness="NTC",
        **fields,
    )
    datatake.meta.id = f"S1C-{datatake_id}"
    return datatake


DT_86766 = _rfc("86766", "DH", "20261202T065419.980", "20261202T065439.980")
DT_86767 = _rfc("86767", "DV", "20261202T065439.980", "20261202T065459.980")
# not in prod: a DH datatake 8 min before, inside the matching window
DT_EARLIER_DH = _rfc("86765", "DH", "20261202T064600.000", "20261202T064620.000")
# the next DH one in prod is more than 35 min away
DT_NEXT_DH = _rfc("86790", "DH", "20261202T083000.000", "20261202T083020.000")

ALL_DATATAKES = [DT_EARLIER_DH, DT_86766, DT_86767, DT_NEXT_DH]

AMH_NAME = (
    "S1C_OPER_AMH_ERRMAT_S1C__20261202T072629_V20000101T000000_20261202T065422.EOF.zip"
)
AMH_END = "20261202T065422.000"


class FakeSearch:
    """Stand-in for errmat_datatakes_search, on ALL_DATATAKES"""

    def __init__(self, datatakes):
        self.datatakes = datatakes

    def extra(self, **_):
        return self

    def execute(self):
        return list(self.datatakes)


def _fake_errmat_datatakes_search(satellite_unit, product_type, start, end):
    return FakeSearch(
        datatake
        for datatake in ALL_DATATAKES
        if datatake.satellite_unit == satellite_unit
        and datatake.polarization == f"D{product_type[2]}"
        and datatake.observation_time_start <= end
        and datatake.observation_time_stop >= start
    )


def _matches(document, clause):
    """Evaluate the query clauses of the brother search, as OpenSearch would"""
    ((kind, body),) = clause.items()

    if kind == "term":
        ((field, value),) = body.items()
        return getattr(document, field, None) == value
    if kind == "terms":
        ((field, values),) = body.items()
        return getattr(document, field, None) in values
    if kind == "exists":
        return bool(getattr(document, body["field"], None))
    if kind == "range":
        ((field, bounds),) = body.items()
        value = getattr(document, field, None)
        if value is None:
            return False
        return ("gte" not in bounds or value >= bounds["gte"]) and (
            "lte" not in bounds or value <= bounds["lte"]
        )
    if kind == "bool":
        return (
            all(_matches(document, sub) for sub in body.get("filter", []))
            and all(_matches(document, sub) for sub in body.get("must", []))
            and not any(_matches(document, sub) for sub in body.get("must_not", []))
        )

    raise NotImplementedError(clause)


def _fake_scan(documents):
    def scan(search):
        query = search.to_dict()["query"]
        return iter(doc for doc in documents if _matches(doc, query))

    return scan


def _amh_product(datatake_id):
    return model.CdsProductS1(
        name=AMH_NAME,
        product_type="AMH_ERRMAT",
        product_level="AUX",
        mission="S1",
        satellite_unit="S1C",
        datatake_id=datatake_id,
        sensing_start_date=datetime(2000, 1, 1, tzinfo=UTC),
        sensing_end_date=_date(AMH_END),
        sensing_duration=849509662000000,
        prip_id="9484cbcc-c1d0-48d8-0de6-010757ce83c9",
        prip_service="PRIP_S1C_Werum",
        prip_publication_date=datetime(2026, 12, 2, 7, 26, 34, tzinfo=UTC),
    )


def _amh_publication(datatake_id="______", mission="S1"):
    return CdsPublication(
        name=AMH_NAME.removesuffix(".zip"),
        product_type="AMH_ERRMAT",
        product_level="AUX",
        mission=mission,
        satellite_unit="S1C",
        datatake_id=datatake_id,
        sensing_start_date=datetime(2000, 1, 1, tzinfo=UTC),
        sensing_end_date=_date(AMH_END),
        sensing_duration=849509662000000,
        service_type="DD",
        service_id="DAS",
        publication_date=datetime(2026, 12, 3, 15, 1, 55, tzinfo=UTC),
    )


# --- consolidation: the stored id is not read as hex again


@pytest.fixture
def engine():
    # the product levels of the dataflow, loaded by on_pre_consolidate in an engine
    with patch.object(
        ProductConsolidatorEngine,
        "LEVEL_TYPE_MAPPING",
        {"S1#AMH_ERRMAT": "AUX", "S1#IW_RAW__0S": "L0_"},
    ):
        yield ProductConsolidatorEngine()


@pytest.fixture
def prip_amh_errmat():
    raw_document = model.PripProduct(
        reportName="https://prip.s1c.werum.copernicus.eu",
        product_id="9484cbcc-c1d0-48d8-0de6-010757ce83c9",
        product_name=AMH_NAME,
        content_length=13931,
        publication_date="2026-12-02T07:26:34.323Z",
        start_date="2000-01-01T00:00:00.000Z",
        end_date="2026-12-02T06:54:22.000Z",
        interface_name="PRIP_S1C_Werum",
        production_service_type="PRIP",
        production_service_name="S1C-Werum",
        ingestionTime="2026-12-02T07:45:24.482Z",
    )
    raw_document.meta.id = "5f0614a06d370cb03c688fdd32bb36db"
    raw_document.full_clean()
    return raw_document


def test_consolidation_keeps_the_stored_datatake_id(engine, prip_amh_errmat):
    document = model.CdsProduct(datatake_id="86766")

    # PRIP, 4 LTA, AUXIP and DD in prod: 6 consolidations after the attachment
    for _ in range(6):
        document = engine.consolidate_from_PripProduct(prip_amh_errmat, document)

    assert document.datatake_id == "86766"


def test_consolidation_without_datatake_id_stays_missing(engine, prip_amh_errmat):

    document = engine.consolidate_from_PripProduct(prip_amh_errmat, model.CdsProduct())

    assert document.datatake_id == "______"


def test_consolidation_reads_the_hex_id_of_the_name(engine, prip_amh_errmat):
    raw_document = prip_amh_errmat
    raw_document.product_name = (
        "S1C_IW_RAW__0SDV_20261202T065856_20261202T065929_010592_01532E_ABCD.SAFE.zip"
    )

    document = engine.consolidate_from_PripProduct(
        raw_document, model.CdsProduct(datatake_id="86766")
    )

    # 0x01532E: the name wins over the stored id
    assert document.datatake_id == "86830"


# --- attachment


def test_errmat_goes_to_the_datatake_its_sensing_ends_in():
    product = _amh_product("______")

    # the earlier DH datatake overlaps [2000-01-01, end] for its full 20 s, the
    # right one for 3 s only: the overlap picked the earlier one
    assert product.get_nearest_datatake([DT_EARLIER_DH, DT_86766]) is DT_86766
    assert product.get_nearest_datatake([DT_86766, DT_EARLIER_DH]) is DT_86766


def test_nearest_errmat_datatake_outside_every_observation():
    end = _date("20261202T065445.000")

    # 25.02 s after 86766's start, 5.02 s after its stop, 14.98 s before 86767... of
    # another polarization: only the distance to the window counts
    assert (
        CdsDatatakeS1.nearest_errmat_datatake(end, [DT_EARLIER_DH, DT_86766])
        is DT_86766
    )
    assert CdsDatatakeS1.nearest_errmat_datatake(end, []) is None


@patch.object(
    CdsDatatakeS1, "errmat_datatakes_search", side_effect=_fake_errmat_datatakes_search
)
def test_get_compute_key_attaches_the_scrambled_product(_mock):
    product = _amh_product("23105115521328")

    key = product.get_compute_key()

    assert key == ("S1C-86766", "AMH_ERRMAT")
    assert product.datatake_id == "86766"
    assert product.detached_datatake_id == "23105115521328"


def test_errmat_datatakes_search_query():
    search = CdsDatatakeS1.errmat_datatakes_search(
        "S1C", "AMV_ERRMAT", _date("20261202T064442.000"), _date("20261202T070442.000")
    )

    filters = search.to_dict()["query"]["bool"]["filter"]

    assert {"term": {"polarization": "DV"}} in filters
    assert {"term": {"instrument_mode": "RFC"}} in filters
    assert {"term": {"satellite_unit": "S1C"}} in filters
    assert search._index == CdsDatatakeS1.search()._index


# --- completeness from the products (cds-datatake, the dashboard)


def test_brother_filter_by_time_for_errmat_only():
    assert DT_86766.brother_datatake_filter("AMH_ERRMAT").to_dict() == {
        "range": {
            "sensing_end_date": {
                "gte": _date("20261202T064419.980"),
                "lte": _date("20261202T070439.980"),
            }
        }
    }
    assert DT_86766.brother_datatake_filter("RAW__0S").to_dict() == {
        "term": {"datatake_id": "86766"}
    }


@patch.object(
    CdsDatatakeS1, "errmat_datatakes_search", side_effect=_fake_errmat_datatakes_search
)
@patch.object(
    CdsDatatakeS1, "get_service_for_completeness", return_value=["PRIP_S1C_Werum"]
)
@patch.object(opensearchpy.Search, "scan", autospec=True)
def test_errmat_counts_whatever_its_stored_id(mock_scan, *_mocks):
    own = _amh_product("23105115521328")
    # the earlier DH datatake's own ERRMAT, inside 86766's window too
    other = _amh_product("86765")
    other.name = other.name.replace("065422", "064603")
    other.sensing_end_date = _date("20261202T064603.000")
    mock_scan.side_effect = _fake_scan([own, other])

    datatake = _rfc("86766", "DH", "20261202T065419.980", "20261202T065439.980")
    related = []

    assert datatake.compute_local_value("AMH_ERRMAT", related) == 1
    assert [product.name for product in related] == [AMH_NAME]

    earlier = _rfc("86765", "DH", "20261202T064600.000", "20261202T064620.000")
    assert earlier.compute_local_value("AMH_ERRMAT") == 1


# --- per-service completeness from the publications


@patch.object(
    CdsDatatakeS1, "errmat_datatakes_search", side_effect=_fake_errmat_datatakes_search
)
def test_publication_attached_by_time(_mock):
    publication = _amh_publication()

    publication.check_datatake_id()

    assert publication.datatake_id == "86766"
    assert publication.completeness_key["key"] == "S1C-86766"


@patch.object(
    CdsDatatakeS1, "errmat_datatakes_search", side_effect=_fake_errmat_datatakes_search
)
def test_publication_without_rfc_datatake_stays_missing(_mock):
    publication = _amh_publication()
    publication.sensing_end_date = _date("20261203T000000.000")

    publication.check_datatake_id()

    assert publication.datatake_id == "______"


@patch.object(CdsDatatakeS1, "errmat_datatakes_search")
def test_other_publications_untouched(mock_search):
    raw = _amh_publication(datatake_id="86830")
    raw.product_type = "IW_RAW__0S"

    raw.check_datatake_id()

    assert raw.datatake_id == "86830"
    mock_search.assert_not_called()


@patch("maas_cds.engines.compute.compute_completeness_v2.MaasConfigManager")
@patch("maas_cds.engines.compute.compute_completeness.MaasConfigManager")
@patch.object(CdsCompletenessS1, "get_expected_value", return_value=1)
@patch.object(CdsCompletenessS1, "get_all_product_types", return_value=["AMH_ERRMAT"])
@patch.object(
    CdsDatatakeS1, "errmat_datatakes_search", side_effect=_fake_errmat_datatakes_search
)
@patch.object(opensearchpy.Search, "scan", autospec=True)
def test_engine_v2_counts_the_errmat_publication(mock_scan, *_mocks):
    publication = _amh_publication()
    mock_scan.side_effect = _fake_scan([publication])

    completeness = _rfc(
        "86766",
        "DH",
        "20261202T065419.980",
        "20261202T065439.980",
        cls=CdsCompletenessS1,
        service_type="DD",
        service_id="DAS",
        observation_duration=20_000_000,
    )
    completeness.meta.index = "cds-completeness-s1-s1c-dd-das"

    engine = ComputeCompletenessEngineV2()
    engine.payload = SimpleNamespace(document_class="CdsPublication")
    engine.input_documents = [publication]

    with patch.object(
        CdsCompletenessS1, "get_by_id", return_value=completeness
    ) as mock_get_by_id:
        actions = list(engine.action_iterator())

    mock_get_by_id.assert_called_once_with(
        "S1C-86766", [publication.completeness_document_index]
    )
    # the publication, now attached, then the completeness document
    assert [action["_source"].get("datatake_id") for action in actions] == [
        "86766",
        "86766",
    ]
    assert completeness.AMH_ERRMAT_local_value == 1


# --- the v1 engine, as in prod: the product attached in memory, the index stale


def _fake_execute(search):
    """Stand-in for Search.execute, on ALL_DATATAKES: the RFC datatake searches"""
    query = search.to_dict()["query"]
    return [datatake for datatake in ALL_DATATAKES if _matches(datatake, query)]


def _v1_engine():
    from maas_cds.engines.compute.compute_completeness import (
        ComputeCompletenessEngine,
    )

    with patch("maas_cds.engines.compute.compute_completeness.MaasConfigManager"):
        return ComputeCompletenessEngine()


@pytest.mark.parametrize("stored_datatake_id", ["______", "23105115521328"])
@patch.object(opensearchpy.Search, "execute", autospec=True, side_effect=_fake_execute)
@patch.object(
    CdsDatatakeS1, "get_service_for_completeness", return_value=["PRIP_S1C_Werum"]
)
@patch.object(opensearchpy.Search, "scan", autospec=True)
def test_engine_v1_from_product_first_pass(
    mock_scan, _mock_service, _mock_search, stored_datatake_id
):
    """86766: computed 9 s after the PRIP consolidation, before the attachment of
    the product was written"""
    # the index still holds the product as consolidated
    mock_scan.side_effect = _fake_scan([_amh_product(stored_datatake_id)])

    datatake = _rfc("86766", "DH", "20261202T065419.980", "20261202T065439.980")

    engine = _v1_engine()
    engine.payload = SimpleNamespace(document_class="CdsProductS1")
    engine.input_documents = [_amh_product(stored_datatake_id)]

    # the scrambled id the product leaves is no datatake
    with patch.object(
        CdsDatatakeS1,
        "get_by_id",
        side_effect=lambda key: datatake if key == "S1C-86766" else None,
    ):
        actions = list(engine.action_iterator())

    # the product, attached, then the datatake
    assert [action["_source"].get("datatake_id") for action in actions] == [
        "86766",
        "86766",
    ]
    assert actions[1]["_source"]["AMH_ERRMAT_local_value"] == 1
    assert actions[1]["_source"]["errmat_global_percentage"] == 100.0


@patch.object(opensearchpy.Search, "execute", autospec=True, side_effect=_fake_execute)
@patch.object(
    CdsDatatakeS1, "get_service_for_completeness", return_value=["PRIP_S1C_Werum"]
)
@patch.object(opensearchpy.Search, "scan", autospec=True)
def test_engine_v1_from_datatake(mock_scan, *_mocks):
    """update.cds-datatake-s1, the replay of the datatakes stored at 0 %"""
    mock_scan.side_effect = _fake_scan([_amh_product("23105115521328")])

    datatake = _rfc("86766", "DH", "20261202T065419.980", "20261202T065439.980")
    datatake.AMH_ERRMAT_local_value = 0

    engine = _v1_engine()
    engine.payload = SimpleNamespace(document_class="CdsDatatakeS1")
    engine.input_documents = [datatake]

    (action,) = engine.action_iterator()

    assert action["_source"]["AMH_ERRMAT_local_value"] == 1
    assert action["_source"]["errmat_global_percentage"] == 100.0
