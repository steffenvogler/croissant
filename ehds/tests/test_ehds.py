"""Tests for the EHDS profile of Croissant.

Run from the `ehds/` folder:  pytest tests
"""

from __future__ import annotations

import copy
import json
import pathlib
import warnings

import pytest

from croissant_ehds import build
from croissant_ehds import healthdcat
from croissant_ehds import probes
from croissant_ehds import profile
from croissant_ehds import synth

warnings.filterwarnings("ignore")
EXAMPLES = pathlib.Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture(scope="module")
def cohort(tmp_path_factory) -> tuple[pathlib.Path, dict]:
    root = tmp_path_factory.mktemp("cohort")
    stats = synth.generate(root / "data", n_patients=6, slices=2, image_size=8)
    return root, build.cohort(root, stats)


# ---- synthetic data ----------------------------------------------------------------
def test_generator_is_deterministic(tmp_path):
    synth.generate(tmp_path / "a", n_patients=4, slices=1, image_size=8)
    synth.generate(tmp_path / "b", n_patients=4, slices=1, image_size=8)
    files = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*") if p.is_file())
    assert files
    for rel in files:
        assert synth.sha256(tmp_path / "a" / rel) == synth.sha256(tmp_path / "b" / rel), rel


def test_fhir_resources_validate_against_r4b(cohort):
    pytest.importorskip("fhir.resources")
    root, _ = cohort
    counts = synth.validate_fhir(root / "data" / "fhir")
    assert counts["Patient"] == 6 and counts["ImagingStudy"] == 3


def test_dicom_matches_fhir_imaging_study(cohort):
    pydicom = pytest.importorskip("pydicom")
    root, _ = cohort
    study = json.loads((root / "data" / "fhir" / "ImagingStudy.ndjson").read_text().splitlines()[0])
    dcm = pydicom.dcmread(next((root / "data" / "dicom" / "P0001").rglob("*.dcm")))
    assert study["identifier"][0]["value"] == f"urn:oid:{dcm.StudyInstanceUID}"
    assert study["series"][0]["uid"] == dcm.SeriesInstanceUID
    assert dcm.PatientID == "P0001" and dcm.PatientIdentityRemoved == "YES"


# ---- Croissant metadata ------------------------------------------------------------
def test_cohort_metadata_is_canonical(cohort):
    root, meta = cohort
    path = root / "metadata.json"
    build.write(meta, path)
    assert build.canonicalize(json.loads(path.read_text()), root) == meta


@pytest.mark.parametrize("record_set", [
    "patient_splits", "fhir_patients", "fhir_encounters", "fhir_conditions", "fhir_observations",
    "fhir_medication_requests", "fhir_imaging_studies", "fhir_diagnostic_reports", "fhir_specimens",
    "dicom_manifest", "dicom_instances", "omics_expression", "omics_variants", "omop_person",
    "omop_condition_occurrence", "omop_measurement",
])  # fmt: skip
def test_every_record_set_loads_without_nulls(cohort, record_set):
    import mlcroissant as mlc

    root, meta = cohort
    build.write(meta, root / "metadata.json")
    rows = list(mlc.Dataset(jsonld=str(root / "metadata.json")).records(record_set=record_set))
    assert rows
    nulls = {k for r in rows for k, v in r.items() if v is None}
    assert not nulls, nulls


def test_fhir_extraction_values(cohort):
    import mlcroissant as mlc

    root, meta = cohort
    build.write(meta, root / "metadata.json")
    rows = list(mlc.Dataset(jsonld=str(root / "metadata.json")).records(record_set="fhir_conditions"))
    first = {k.split("/")[-1]: v for k, v in rows[0].items()}
    assert first["patient_id"] == b"P0001"
    assert first["icd10_code"] == b"C34.9" and first["snomed_code"] == b"254637007"


def test_dicom_pixels_have_declared_shape(cohort):
    import mlcroissant as mlc

    root, meta = cohort
    build.write(meta, root / "metadata.json")
    row = next(iter(mlc.Dataset(jsonld=str(root / "metadata.json")).records(record_set="dicom_instances")))
    pixels = row["dicom_instances/pixels"]
    assert len(pixels) == 8 and len(pixels[0]) == 8


# ---- HealthDCAT-AP -----------------------------------------------------------------
def test_official_example_passes_the_validator():
    import rdflib

    graph = rdflib.Graph().parse(healthdcat.SHAPES_DIR / "healthdcat-ap-release-8" / "example-healthdcat-dataset.ttl")
    assert healthdcat.validate(graph).conforms


def test_cohort_export_conforms(cohort):
    _, meta = cohort
    graph = healthdcat.to_healthdcat(meta)
    report = healthdcat.validate(graph)
    assert report.access_level == "NON_PUBLIC"
    assert report.conforms, report.violations
    columns = set(graph.subjects(healthdcat.RDF.type, healthdcat.CSVW.Column))
    assert len(columns) == sum(len(rs["field"]) for rs in meta["recordSet"])


@pytest.mark.parametrize("prop", [
    "healthdcatap:hdab", "healthdcatap:healthCategory", "dct:accessRights", "dcatap:applicableLegislation",
    "dcat:theme", "dcat:contactPoint", "dct:type", "keywords", "identifier",
])  # fmt: skip
def test_missing_mandatory_property_is_reported(cohort, prop):
    _, meta = cohort
    meta = copy.deepcopy(meta)
    meta.pop(prop)
    report = healthdcat.validate(healthdcat.to_healthdcat(meta), "NON_PUBLIC")
    assert not report.conforms


@pytest.mark.parametrize("level", ["PUBLIC", "RESTRICTED", "NON_PUBLIC"])
def test_minimal_export_conforms_at_every_access_level(tmp_path, level):
    meta = build.minimal(tmp_path)
    meta["dct:accessRights"] = {"@id": f"http://publications.europa.eu/resource/authority/access-right/{level}"}
    report = healthdcat.validate(healthdcat.to_healthdcat(meta), level)
    assert report.conforms, report.violations


def test_public_data_needs_fewer_properties(tmp_path):
    meta = build.minimal(tmp_path)
    for key in ("dct:provenance", "dcat:contactPoint", "dct:type", "keywords", "rai:dataCollection"):
        meta.pop(key, None)
    meta["dct:accessRights"] = {"@id": "http://publications.europa.eu/resource/authority/access-right/PUBLIC"}
    graph = healthdcat.to_healthdcat(meta)
    assert healthdcat.validate(graph, "PUBLIC").conforms
    paths = {v.path for v in healthdcat.validate(graph, "NON_PUBLIC").violations}
    assert {"dcat:contactPoint", "dcat:keyword", "dct:provenance", "dct:type"} <= paths


# ---- scorecard ---------------------------------------------------------------------
def test_scorecard_on_cohort(cohort):
    root, meta = cohort
    build.write(meta, root / "metadata.json")
    card = profile.check(root / "metadata.json")
    assert card.ok, [c for c in card.checks if c.status == "fail"]
    assert {c.id: c.status for c in card.checks}["M7"] == "pass"


def test_scorecard_detects_split_leakage(cohort):
    root, meta = cohort
    (root / "leak").mkdir(exist_ok=True)
    leak = root / "data" / "cohort" / "splits.csv"
    original = leak.read_text()
    try:
        leak.write_text(original + "P0001,test\n")
        meta = copy.deepcopy(meta)
        for node in meta["distribution"]:
            if node["@id"] == "patient-splits":
                node["sha256"] = synth.sha256(leak)
        build.write(meta, root / "metadata.json")
        assert profile.split_leakage(root / "metadata.json")["conflicting"] == ["P0001"]
    finally:
        leak.write_text(original)


def test_scorecard_flags_unknown_health_category(cohort):
    _, meta = cohort
    meta = copy.deepcopy(meta)
    meta["healthdcatap:healthCategory"] = {"@id": "https://hdeu-dcat.data.health.europa.eu/resource/authority/healthcategories/XXXX"}
    checks = {c.id: c.status for c in profile.check(meta).checks}
    assert checks["K4"] == "fail"


def test_plain_croissant_file_is_not_ready():
    plain = EXAMPLES.parent.parent / "datasets" / "1.1" / "zenodo-head-mri" / "metadata.json"
    if not plain.exists():
        pytest.skip("repository datasets not available")
    card = profile.check(json.loads(plain.read_text()))
    assert not card.ok


# ---- committed examples and probes -------------------------------------------------
@pytest.mark.parametrize("name", ["minimal", "cohort"])
def test_committed_examples_are_up_to_date(name):
    folder = EXAMPLES / name
    meta = json.loads((folder / "metadata.json").read_text())
    if name == "minimal":
        assert build.canonicalize(meta, folder) == meta
    else:
        stats_like = {"n_records": meta["healthdcatap:numberOfRecords"], "n_patients": meta["healthdcatap:numberOfUniqueIndividuals"],
                      "min_age": meta["healthdcatap:minTypicalAge"], "max_age": meta["healthdcatap:maxTypicalAge"], "image_shape": [32, 32]}  # fmt: skip
        assert build.cohort(folder, stats_like) == meta


def test_probes_run_without_crashing():
    results = probes.run()
    assert len(results) >= 20
    assert not [r for r in results if r.status == "error"], [r for r in results if r.status == "error"]
    by_id = {r.id: r.status for r in results}
    assert by_id["P01"] == "supported" and by_id["P22"] == "supported"
