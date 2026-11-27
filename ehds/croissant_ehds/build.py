"""Creates EHDS-flavoured Croissant metadata for the synthetic cohort.

The documents are written as plain JSON-LD drafts and then passed through
`mlcroissant` (`canonicalize`), which validates them and emits the canonical
serialisation. Three ingredients make a Croissant file "EHDS-flavoured":

1. Dataset level: the HealthDCAT-AP properties that have no schema.org equivalent
   (access rights, health category, health data access body, legal basis, ...) are
   added as external-vocabulary properties, which Croissant 1.1 allows and
   `mlcroissant` preserves.
2. Field level: three conventions that use only existing Croissant / schema.org
   mechanisms and that `profile.py` can check:
     - subject keys are typed `sc:Patient` in addition to their atomic type;
     - coded fields name their code system with `inDefinedTermSet`;
     - quantities carry a UCUM unit in `unitCode` ("ucum:<code>").
   FHIR-derived fields also point to the FHIR element with `equivalentProperty`.
3. Distribution level: every resource names the standard it follows
   (`dct:conformsTo`), and resources that are synthetic samples of a non-public
   dataset are listed in `adms:sample`.
"""

from __future__ import annotations

import copy
import json
import logging
import pathlib
from typing import Any

from croissant_ehds import synth
from croissant_ehds import vocab

Json = dict[str, Any]

TEXT, INT, FLOAT, DATE, DATETIME = "sc:Text", "sc:Integer", "sc:Float", "sc:Date", "sc:DateTime"
PATIENT_KEY = [TEXT, "sc:Patient"]
# A FHIR element with cardinality 0..*: mlcroissant applies the jsonPath to each
# element of the JSON array, so the path is relative to one element.
REPEATED = {"isArray": True, "arrayShape": "-1"}
NDJSON = "application/jsonlines"


def context() -> Json:
    """The Croissant 1.1 @context extended with the EHDS profile prefixes."""
    import mlcroissant as mlc
    from mlcroissant._src.core.rdf import make_context

    return make_context(mlc.Context(conforms_to=vocab.CROISSANT_1_1), **vocab.PREFIXES)


def canonicalize(draft: Json, folder: str | pathlib.Path | None = None) -> Json:
    """Validates a draft with mlcroissant and returns the canonical JSON-LD.

    Raises `mlcroissant.ValidationError` if the draft is not valid Croissant.
    """
    import mlcroissant as mlc

    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)  # mlcroissant warns about the extended @context.
    try:
        if folder is not None:
            path = pathlib.Path(folder) / ".draft.json"
            path.write_text(json.dumps(draft), encoding="utf-8")
            try:
                dataset = mlc.Dataset(jsonld=str(path))
            finally:
                path.unlink()
        else:
            # A copy: mlcroissant adds `@base` to the @context of the dict it is given.
            dataset = mlc.Dataset(jsonld=copy.deepcopy(draft))
        return json.loads(json.dumps(dataset.metadata.to_json()))
    finally:
        logging.disable(previous)


def write(metadata: Json, path: str | pathlib.Path) -> None:
    """Writes canonical metadata the way the Croissant repository stores it."""
    pathlib.Path(path).write_text(json.dumps(metadata, indent="  ") + "\n", encoding="utf-8")


# --------------------------------------------------------------------------------------
# Small helpers to keep the declarations below readable.
# --------------------------------------------------------------------------------------
def file_object(root: pathlib.Path, file_id: str, path: str, encoding: str | list[str], description: str, standard: str | None = None, **extra: Any) -> Json:  # fmt: skip
    """A `cr:FileObject` for a local file, with size and SHA-256 computed from disk."""
    node: Json = {
        "@type": "cr:FileObject", "@id": file_id, "name": file_id, "description": description,
        "contentUrl": path, "contentSize": f"{(root / path).stat().st_size} B",
        "encodingFormat": encoding, "sha256": synth.sha256(root / path),
    }  # fmt: skip
    if standard:
        node["dct:conformsTo"] = vocab.sante("standard", standard)
    node.update(extra)
    return node


def field(record_set: str, name: str, description: str, data_type: str | list[str] = TEXT, *,
          file: str | None = None, file_set: str | None = None, column: str | None = None,
          file_property: str | None = None, json_path: str | None = None, regex: str | None = None,
          from_field: str | None = None, references: str | None = None, **extra: Any) -> Json:  # fmt: skip
    """A `cr:Field`. `json_path` and `regex` become transforms, applied in that order."""
    node: Json = {"@type": "cr:Field", "@id": f"{record_set}/{name}", "name": name, "description": description, "dataType": data_type}  # fmt: skip
    if from_field:
        source: Json = {"field": {"@id": from_field}}
    else:
        source = {"fileObject": {"@id": file}} if file else {"fileSet": {"@id": file_set}}
        source["extract"] = {"column": column} if column else {"fileProperty": file_property}
        transforms = [{"jsonPath": json_path}] * bool(json_path) + [{"regex": regex}] * bool(regex)
        if transforms:
            source["transform"] = transforms[0] if len(transforms) == 1 else transforms
    node["source"] = source
    if references:
        node["references"] = {"field": {"@id": references}}
    node.update(extra)
    return node


def record_set(name: str, description: str, fields: list[Json], key: str | list[str] | None = None, **extra: Any) -> Json:
    """A `cr:RecordSet`. `key` is a field name, or several for a composite key."""
    node: Json = {"@type": "cr:RecordSet", "@id": name, "name": name, "description": description}
    if isinstance(key, list):
        node["key"] = [{"@id": f"{name}/{k}"} for k in key]
    elif key:
        node["key"] = {"@id": f"{name}/{key}"}
    node.update(extra)
    node["field"] = fields
    return node


def coded(system: str) -> Json:
    """Field-level convention: values are codes from this code system."""
    return {"inDefinedTermSet": {"@id": system}}


def fhir(path: str) -> Json:
    """Field-level convention: the FHIR R4 element this field is taken from."""
    return {"equivalentProperty": f"{vocab.FHIR}{path}"}


def ehds_dataset_properties(dataset_iri: str, *, access_level: str, health_categories: list[str],
                            sample_ids: list[str], stats: Json | None = None) -> Json:  # fmt: skip
    """Dataset-level HealthDCAT-AP properties that schema.org cannot express.

    The organisations are fictional (example.org); a real data holder replaces them
    and removes `adms:sample` once the Croissant file points at the real data.
    """
    properties: Json = {
        "identifier": dataset_iri,
        "dct:accessRights": {"@id": vocab.access_right(access_level)},
        "dcatap:applicableLegislation": {"@id": vocab.EHDS_ELI},
        "dcat:theme": vocab.eu("data-theme", "HEAL"),
        "dct:type": vocab.eu("dataset-type", "SYNTHETIC_DATA"),
        "dct:provenance": {
            "@type": "dct:ProvenanceStatement",
            "rdfs:label": "Generated by the croissant-ehds synthetic generator (seeded random numbers). No real person, record or image was used.",
        },
        "dcat:contactPoint": {
            "@type": "vcard:Kind",
            "vcard:hasEmail": {"@id": "mailto:data-access@example.org"},
            "vcard:hasURL": {"@id": "https://example.org/ehds/contact"},
        },
        "healthdcatap:hdab": {
            "@type": "foaf:Agent",
            "foaf:name": "Example Health Data Access Body (fictional)",
            "cv:contactPoint": {
                "@type": "cv:ContactPoint",
                "cv:email": "hdab@example.org",
                "cv:contactPage": {"@id": "https://example.org/hdab/apply"},
            },
        },
        "healthdcatap:healthCategory": [vocab.sante("healthcategories", c) for c in health_categories],
        "dpv:hasPurpose": {
            "@type": "dpv:Purpose",
            "dct:description": "Scientific research related to the health or care sectors, including training, testing and evaluating of algorithms (EHDS Article 53(1)(e)).",
        },
        "dpv:hasLegalBasis": {
            "@type": "dpv:LegalBasis",
            "dct:description": "Secondary use under a data permit issued by a health data access body (EHDS Article 68).",
            "dct:source": {"@id": vocab.EHDS_ELI},
        },
        "prov:wasGeneratedBy": {
            "@type": "prov:Activity",
            "rdfs:label": "Synthetic data generation",
            "dct:type": vocab.sante("health-activity", "MODELS_SIMULATIONS"),
        },
        # Croissant 1.1 "Data Use Conditions": an ODRL offer with a DUO purpose.
        # No `odrl:target`: a reference back to the dataset node is a cycle, which
        # crashes mlcroissant's JSON-LD expansion (see probe D9). The HealthDCAT-AP
        # export adds the target.
        "usageInfo": {
            "@type": "odrl:Offer",
            "@id": f"{dataset_iri}/policy",
            "odrl:permission": {
                "@type": "odrl:Permission",
                "odrl:action": {"@id": "odrl:use"},
                "odrl:constraint": {
                    "@type": "odrl:Constraint",
                    "odrl:leftOperand": {"@id": "odrl:purpose"},
                    "odrl:operator": {"@id": "odrl:isA"},
                    # DUO_0000006: health or medical or biomedical research.
                    "odrl:rightOperand": {"@id": "http://purl.obolibrary.org/obo/DUO_0000006"},
                },
            },
        },
        "adms:sample": [{"@id": f"{dataset_iri}/{file_id}"} for file_id in sample_ids],
    }
    if stats:
        properties.update({
            "healthdcatap:numberOfRecords": stats["n_records"],
            "healthdcatap:numberOfUniqueIndividuals": stats["n_patients"],
            "healthdcatap:minTypicalAge": stats["min_age"],
            "healthdcatap:maxTypicalAge": stats["max_age"],
        })  # fmt: skip
    return properties


def _base(dataset_iri: str, name: str, description: str, keywords: list[str]) -> Json:
    return {
        "@context": context(),
        "@type": "sc:Dataset",
        "@id": dataset_iri,
        "name": name,
        "description": description,
        "url": dataset_iri,
        "license": "https://creativecommons.org/publicdomain/zero/1.0/",
        "creator": {"@type": "sc:Organization", "name": "Example University Hospital (fictional)", "url": "https://example.org/hospital"},
        "publisher": {"@type": "sc:Organization", "name": "Example University Hospital (fictional)", "url": "https://example.org/hospital"},
        "datePublished": "2026-11-27",
        "version": "0.1.0",
        "inLanguage": "en",
        "keywords": keywords,
        "citeAs": "@misc{croissant_ehds_synthetic, title={EHDS-flavoured Croissant: synthetic examples}, year={2026}, url={https://github.com/mlcommons/croissant}}",
        "rai:dataCollection": "Fully synthetic. Values are drawn from a seeded random generator; no patient data was collected or transformed.",
        "rai:personalSensitiveInformation": "None. The dataset imitates special categories of personal data (health, genetic) but describes no real person.",
        "rai:dataLimitations": "Not clinically realistic. Suitable for testing metadata, loaders and pipelines; unsuitable for training or evaluating clinical models.",
    }  # fmt: skip


def minimal(root: str | pathlib.Path) -> Json:
    """Smallest Croissant file that satisfies HealthDCAT-AP for a non-public dataset.

    Writes a five-row sample CSV below `root` and returns the canonical metadata.
    """
    root = pathlib.Path(root)
    iri = "https://example.org/ehds/datasets/minimal"
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "patients_sample.csv").write_text(
        "patient_id,sex,birth_year,diagnosis_icd10\n"
        "S0001,female,1958,E11.9\nS0002,male,1971,I10\nS0003,female,1949,C34.9\n"
        "S0004,male,1983,J44.9\nS0005,female,1966,N18.3\n",
        encoding="utf-8",
    )
    rs, f = "patients", "patients-sample"
    draft = _base(iri, "EHDS minimal example", "Minimal EHDS-flavoured Croissant description of a fictional non-public patient table. The distribution is a synthetic five-row sample with the same columns as the described dataset.", ["EHDS", "HealthDCAT-AP", "synthetic", "minimal example"])  # fmt: skip
    draft["conformsTo"] = vocab.CROISSANT_1_1
    draft.update(ehds_dataset_properties(iri, access_level="NON_PUBLIC", health_categories=["EHRS"], sample_ids=[f]))
    draft["distribution"] = [
        file_object(root, f, "data/patients_sample.csv", "text/csv", "Synthetic five-row sample of the patient table.", **{"dcat:accessURL": {"@id": "https://example.org/hdab/apply"}}),
    ]  # fmt: skip
    draft["recordSet"] = [
        record_set(rs, "One record per patient.", key="patient_id", fields=[
            field(rs, "patient_id", "Pseudonymous patient identifier.", PATIENT_KEY, file=f, column="patient_id"),
            field(rs, "sex", "Administrative sex.", file=f, column="sex"),
            field(rs, "birth_year", "Year of birth.", INT, file=f, column="birth_year"),
            field(rs, "diagnosis_icd10", "Main diagnosis, ICD-10 code.", file=f, column="diagnosis_icd10", **coded(vocab.SYSTEM_ICD10)),
        ]),
    ]  # fmt: skip
    return canonicalize(draft, root)


def cohort(root: str | pathlib.Path, stats: Json, dataset_iri: str = "https://example.org/ehds/datasets/synthetic-cohort") -> Json:  # fmt: skip
    """Croissant metadata for the multimodal cohort written by `synth.generate`.

    `root` is the folder that will hold `metadata.json`; the generated files are
    expected below `root/data`.
    """
    root = pathlib.Path(root)
    access = {"dcat:accessURL": {"@id": "https://example.org/hdab/apply"}}
    fhir_file = lambda name, text: file_object(root, f"fhir-{name.lower()}", f"data/fhir/{name}.ndjson", NDJSON, text, "FHIR", **access)  # noqa: E731
    table = lambda file_id, path, fmt, text, std=None: file_object(root, file_id, path, fmt, text, std, **access)  # noqa: E731
    distribution = [
        fhir_file("Patient", "FHIR R4 Patient resources, one JSON document per line."),
        fhir_file("Encounter", "FHIR R4 Encounter resources."),
        fhir_file("Condition", "FHIR R4 Condition resources (ICD-10 and SNOMED CT)."),
        fhir_file("Observation", "FHIR R4 laboratory Observation resources (LOINC, UCUM)."),
        fhir_file("MedicationRequest", "FHIR R4 MedicationRequest resources (ATC)."),
        fhir_file("ImagingStudy", "FHIR R4 ImagingStudy resources describing the DICOM studies."),
        fhir_file("DiagnosticReport", "FHIR R4 DiagnosticReport resources (imaging reports)."),
        fhir_file("Specimen", "FHIR R4 Specimen resources for the sequenced tissue samples."),
        {
            "@type": "cr:FileSet", "@id": "dicom-files", "name": "dicom-files",
            "description": "CT-like DICOM instances, laid out as <patient>/<study>/<series>/<instance>.dcm.",
            "encodingFormat": "image/dicom", "includes": "data/dicom/*/*/*/*.dcm",
            "dct:conformsTo": vocab.sante("standard", "DICOM"), **access,
        },
        table("dicom-manifest", "data/imaging/dicom_manifest.csv", "text/csv", "Sidecar table with one row per DICOM instance and selected header attributes.", "DICOM"),
        table("omics-expression", "data/omics/expression_tpm.tsv", "text/tab-separated-values", "Gene expression in transcripts per million, one row per specimen and gene."),
        table("omics-variants", "data/omics/variants.tsv", "text/tab-separated-values", "Somatic variants, one row per specimen and variant (GRCh38)."),
        table("omics-variants-vcf", "data/omics/variants.vcf", "text/x-vcf", "The same variants as VCF 4.2. Described here but not exposed as a RecordSet: mlcroissant has no VCF reader."),
        table("omop-person", "data/omop/person.csv", "text/csv", "OMOP CDM v5.4 PERSON table.", "OMOP-CDM"),
        table("omop-condition-occurrence", "data/omop/condition_occurrence.csv", "text/csv", "OMOP CDM v5.4 CONDITION_OCCURRENCE table.", "OMOP-CDM"),
        table("omop-measurement", "data/omop/measurement.csv", "text/csv", "OMOP CDM v5.4 MEASUREMENT table.", "OMOP-CDM"),
        table("patient-splits", "data/cohort/splits.csv", "text/csv", "Patient-level assignment to train, validation and test."),
    ]  # fmt: skip
    sample_ids = [node["@id"] for node in distribution]

    patient_ref = dict(json_path="reference", regex="^Patient/(.+)$", **fhir("Reference.reference"))
    encounter_ref = dict(json_path="reference", regex="^Encounter/(.+)$", **fhir("Reference.reference"))
    rows, cols = stats["image_shape"]
    record_sets = [
        record_set("split_names", "The ML splits used in this dataset.", key="name", dataType="cr:Split", fields=[
            {"@type": "cr:Field", "@id": "split_names/name", "name": "name", "description": "Name of the split.", "dataType": TEXT},
            # The spec example types this field `cr:Split` only; mlcroissant also requires an atomic type.
            {"@type": "cr:Field", "@id": "split_names/url", "name": "url", "description": "Croissant split concept.", "dataType": ["sc:URL", "cr:Split"]},
        ], data=[
            {"split_names/name": "train", "split_names/url": "http://mlcommons.org/croissant/TrainingSplit"},
            {"split_names/name": "val", "split_names/url": "http://mlcommons.org/croissant/ValidationSplit"},
            {"split_names/name": "test", "split_names/url": "http://mlcommons.org/croissant/TestSplit"},
        ]),
        record_set("patient_splits", "Split assignment per patient. All records of a patient belong to the same split.", key="patient_id", fields=[
            field("patient_splits", "patient_id", "Pseudonymous patient identifier.", PATIENT_KEY, file="patient-splits", column="patient_id"),
            field("patient_splits", "split", "Name of the split the patient belongs to.", file="patient-splits", column="split", references="split_names/name"),
        ]),
        record_set("fhir_patients", "One record per FHIR Patient.", key="id", fields=[
            field("fhir_patients", "id", "Pseudonymous patient identifier (Patient.id).", PATIENT_KEY, file="fhir-patient", column="id", **fhir("Patient.id")),
            field("fhir_patients", "gender", "Administrative gender.", file="fhir-patient", column="gender", **fhir("Patient.gender"), **coded("http://hl7.org/fhir/administrative-gender")),
            field("fhir_patients", "birth_date", "Date of birth.", DATE, file="fhir-patient", column="birthDate", **fhir("Patient.birthDate")),
            field("fhir_patients", "countries", "Countries of residence, ISO 3166-1 alpha-2; one per Patient.address.", file="fhir-patient", column="address", json_path="country", **REPEATED, **fhir("Address.country"), **coded("urn:iso:std:iso:3166")),
        ]),
        record_set("fhir_encounters", "One record per FHIR Encounter.", key="id", fields=[
            field("fhir_encounters", "id", "Encounter identifier.", file="fhir-encounter", column="id", **fhir("Encounter.id")),
            field("fhir_encounters", "patient_id", "Patient the encounter belongs to.", PATIENT_KEY, file="fhir-encounter", column="subject", **patient_ref),
            field("fhir_encounters", "class_code", "Encounter class (AMB ambulatory, IMP inpatient).", file="fhir-encounter", column="class", json_path="code", **fhir("Encounter.class"), **coded("http://terminology.hl7.org/CodeSystem/v3-ActCode")),
            field("fhir_encounters", "period_start", "Start of the encounter.", DATETIME, file="fhir-encounter", column="period", json_path="start", **fhir("Period.start")),
            field("fhir_encounters", "period_end", "End of the encounter.", DATETIME, file="fhir-encounter", column="period", json_path="end", **fhir("Period.end")),
        ]),
        record_set("fhir_conditions", "One record per FHIR Condition (diagnosis).", key="id", fields=[
            field("fhir_conditions", "id", "Condition identifier.", file="fhir-condition", column="id", **fhir("Condition.id")),
            field("fhir_conditions", "patient_id", "Patient the condition belongs to.", PATIENT_KEY, file="fhir-condition", column="subject", **patient_ref),
            field("fhir_conditions", "encounter_id", "Encounter at which the condition was recorded.", file="fhir-condition", column="encounter", **encounter_ref),
            field("fhir_conditions", "icd10_code", "Diagnosis as ICD-10 code (first coding).", file="fhir-condition", column="code", json_path="coding[0].code", **fhir("Condition.code"), **coded(vocab.SYSTEM_ICD10)),
            field("fhir_conditions", "snomed_code", "Diagnosis as SNOMED CT code (second coding).", file="fhir-condition", column="code", json_path="coding[1].code", **fhir("Condition.code"), **coded(vocab.SYSTEM_SNOMED)),
            field("fhir_conditions", "display", "Human-readable diagnosis.", file="fhir-condition", column="code", json_path="text", **fhir("CodeableConcept.text")),
            field("fhir_conditions", "onset", "Onset of the condition.", DATE, file="fhir-condition", column="onsetDateTime", **fhir("Condition.onsetDateTime")),
        ]),
        record_set("fhir_observations", "One record per FHIR laboratory Observation.", key="id", fields=[
            field("fhir_observations", "id", "Observation identifier.", file="fhir-observation", column="id", **fhir("Observation.id")),
            field("fhir_observations", "patient_id", "Patient the observation belongs to.", PATIENT_KEY, file="fhir-observation", column="subject", **patient_ref),
            field("fhir_observations", "encounter_id", "Encounter at which the sample was taken.", file="fhir-observation", column="encounter", **encounter_ref),
            field("fhir_observations", "loinc_code", "Laboratory test as LOINC code.", file="fhir-observation", column="code", json_path="coding[0].code", **fhir("Observation.code"), **coded(vocab.SYSTEM_LOINC)),
            field("fhir_observations", "display", "Human-readable test name.", file="fhir-observation", column="code", json_path="text", **fhir("CodeableConcept.text")),
            field("fhir_observations", "effective", "Clinically relevant time of the observation.", DATETIME, file="fhir-observation", column="effectiveDateTime", **fhir("Observation.effectiveDateTime")),
            field("fhir_observations", "value", "Numeric result, in the unit given by `unit`.", FLOAT, file="fhir-observation", column="valueQuantity", json_path="value", **fhir("Quantity.value")),
            field("fhir_observations", "unit", "Unit of the result as UCUM code.", file="fhir-observation", column="valueQuantity", json_path="code", **fhir("Quantity.code"), **coded(vocab.SYSTEM_UCUM)),
        ]),
        record_set("fhir_medication_requests", "One record per FHIR MedicationRequest (prescription).", key="id", fields=[
            field("fhir_medication_requests", "id", "MedicationRequest identifier.", file="fhir-medicationrequest", column="id", **fhir("MedicationRequest.id")),
            field("fhir_medication_requests", "patient_id", "Patient the prescription is for.", PATIENT_KEY, file="fhir-medicationrequest", column="subject", **patient_ref),
            field("fhir_medication_requests", "atc_code", "Prescribed substance as ATC code.", file="fhir-medicationrequest", column="medicationCodeableConcept", json_path="coding[0].code", **fhir("MedicationRequest.medicationCodeableConcept"), **coded(vocab.SYSTEM_ATC)),
            field("fhir_medication_requests", "display", "Name of the prescribed substance.", file="fhir-medicationrequest", column="medicationCodeableConcept", json_path="text", **fhir("CodeableConcept.text")),
            field("fhir_medication_requests", "authored_on", "When the prescription was written.", DATETIME, file="fhir-medicationrequest", column="authoredOn", **fhir("MedicationRequest.authoredOn")),
        ]),
        record_set("fhir_imaging_studies", "One record per FHIR ImagingStudy. Series and instances are nested arrays in FHIR and are not unnested here; use `dicom_instances` for instance-level records.", key="id", fields=[
            field("fhir_imaging_studies", "id", "ImagingStudy identifier; also the study folder name below data/dicom.", file="fhir-imagingstudy", column="id", **fhir("ImagingStudy.id")),
            field("fhir_imaging_studies", "patient_id", "Patient who was imaged.", PATIENT_KEY, file="fhir-imagingstudy", column="subject", **patient_ref),
            field("fhir_imaging_studies", "study_instance_uids", "DICOM Study Instance UIDs; one per ImagingStudy.identifier.", file="fhir-imagingstudy", column="identifier", json_path="value", regex="^urn:oid:(.+)$", **REPEATED, **fhir("ImagingStudy.identifier")),
            field("fhir_imaging_studies", "modalities", "Modalities as DICOM codes.", file="fhir-imagingstudy", column="modality", json_path="code", **REPEATED, **fhir("ImagingStudy.modality"), **coded(vocab.SYSTEM_DCM)),
            field("fhir_imaging_studies", "started", "When the study started.", DATETIME, file="fhir-imagingstudy", column="started", **fhir("ImagingStudy.started")),
            field("fhir_imaging_studies", "number_of_instances", "Number of DICOM instances in the study.", INT, file="fhir-imagingstudy", column="numberOfInstances", **fhir("ImagingStudy.numberOfInstances")),
        ]),
        record_set("fhir_diagnostic_reports", "One record per FHIR DiagnosticReport (imaging report).", key="id", fields=[
            field("fhir_diagnostic_reports", "id", "DiagnosticReport identifier.", file="fhir-diagnosticreport", column="id", **fhir("DiagnosticReport.id")),
            field("fhir_diagnostic_reports", "patient_id", "Patient the report is about.", PATIENT_KEY, file="fhir-diagnosticreport", column="subject", **patient_ref),
            field("fhir_diagnostic_reports", "imaging_study_ids", "ImagingStudy resources the report describes.", file="fhir-diagnosticreport", column="imagingStudy", json_path="reference", regex="^ImagingStudy/(.+)$", **REPEATED, **fhir("DiagnosticReport.imagingStudy")),
            field("fhir_diagnostic_reports", "effective", "Clinically relevant time of the report.", DATETIME, file="fhir-diagnosticreport", column="effectiveDateTime", **fhir("DiagnosticReport.effectiveDateTime")),
            field("fhir_diagnostic_reports", "conclusion", "Free-text conclusion of the report.", file="fhir-diagnosticreport", column="conclusion", **fhir("DiagnosticReport.conclusion")),
        ]),
        record_set("fhir_specimens", "One record per FHIR Specimen.", key="id", fields=[
            field("fhir_specimens", "id", "Specimen identifier.", file="fhir-specimen", column="id", **fhir("Specimen.id")),
            field("fhir_specimens", "patient_id", "Patient the specimen was taken from.", PATIENT_KEY, file="fhir-specimen", column="subject", **patient_ref),
            field("fhir_specimens", "type_code", "Specimen type as SNOMED CT code.", file="fhir-specimen", column="type", json_path="coding[0].code", **fhir("Specimen.type"), **coded(vocab.SYSTEM_SNOMED)),
            field("fhir_specimens", "collected", "When the specimen was collected.", DATETIME, file="fhir-specimen", column="collection", json_path="collectedDateTime", **fhir("Specimen.collection.collectedDateTime")),
        ]),
        record_set("dicom_manifest", "One record per DICOM instance, read from the sidecar table.", key="file", fields=[
            field("dicom_manifest", "file", "Path of the instance below data/dicom.", file="dicom-manifest", column="file"),
            field("dicom_manifest", "patient_id", "Patient who was imaged (DICOM PatientID).", PATIENT_KEY, file="dicom-manifest", column="patient_id"),
            field("dicom_manifest", "study_id", "Identifier of the FHIR ImagingStudy.", file="dicom-manifest", column="study_id"),
            field("dicom_manifest", "study_instance_uid", "DICOM Study Instance UID.", file="dicom-manifest", column="study_instance_uid"),
            field("dicom_manifest", "series_instance_uid", "DICOM Series Instance UID.", file="dicom-manifest", column="series_instance_uid"),
            field("dicom_manifest", "sop_instance_uid", "DICOM SOP Instance UID.", file="dicom-manifest", column="sop_instance_uid"),
            field("dicom_manifest", "modality", "DICOM Modality.", file="dicom-manifest", column="modality", **coded(vocab.SYSTEM_DCM)),
            field("dicom_manifest", "instance_number", "Position of the instance within its series.", INT, file="dicom-manifest", column="instance_number"),
            field("dicom_manifest", "slice_location_mm", "Slice location along the patient axis.", FLOAT, file="dicom-manifest", column="slice_location_mm", unitCode="ucum:mm"),
            field("dicom_manifest", "pixel_spacing_mm", "In-plane pixel spacing.", FLOAT, file="dicom-manifest", column="pixel_spacing_mm", unitCode="ucum:mm"),
            field("dicom_manifest", "rescale_slope", "Slope m of HU = m * stored value + b.", FLOAT, file="dicom-manifest", column="rescale_slope"),
            field("dicom_manifest", "rescale_intercept", "Intercept b of HU = m * stored value + b.", FLOAT, file="dicom-manifest", column="rescale_intercept"),
        ]),
        record_set("dicom_instances", "One record per DICOM file. Keys are taken from the folder layout because mlcroissant cannot read DICOM header attributes; `file` matches `dicom_manifest/file`, which carries those attributes.", key="file", fields=[
            field("dicom_instances", "file", "Path of the instance below data/dicom.", file_set="dicom-files", file_property="fullpath", regex="^data/dicom/(.+)$"),
            field("dicom_instances", "patient_id", "Patient who was imaged (first folder level).", PATIENT_KEY, file_set="dicom-files", file_property="fullpath", regex="^data/dicom/([^/]+)/.+$"),
            field("dicom_instances", "study_id", "Identifier of the FHIR ImagingStudy (second folder level).", file_set="dicom-files", file_property="fullpath", regex="^data/dicom/[^/]+/([^/]+)/.+$"),
            field("dicom_instances", "instance_number", "Position of the instance within its series (file name).", INT, file_set="dicom-files", file_property="fullpath", regex="^.*/0*([0-9]+)\\.dcm$"),
            field("dicom_instances", "pixels", "Stored pixel values (not rescaled to Hounsfield units).", "cr:Int16", file_set="dicom-files", file_property="content", isArray=True, arrayShape=f"{rows},{cols}"),
        ]),
        record_set("omics_expression", "Gene expression, one record per specimen and gene.", key=["specimen_id", "gene_symbol"], fields=[
            field("omics_expression", "specimen_id", "Specimen that was sequenced.", file="omics-expression", column="specimen_id"),
            field("omics_expression", "patient_id", "Patient the specimen was taken from.", PATIENT_KEY, file="omics-expression", column="patient_id"),
            field("omics_expression", "gene_symbol", "HGNC gene symbol.", file="omics-expression", column="gene_symbol", **coded(vocab.SYSTEM_HGNC)),
            field("omics_expression", "ensembl_gene_id", "Ensembl gene identifier.", file="omics-expression", column="ensembl_gene_id", **coded("http://www.ensembl.org")),
            field("omics_expression", "tpm", "Expression in transcripts per million.", FLOAT, file="omics-expression", column="tpm", unitText="TPM"),
        ]),
        record_set("omics_variants", "Somatic variants, one record per specimen and variant.", key=["specimen_id", "chrom", "pos", "alt"], fields=[
            field("omics_variants", "specimen_id", "Specimen that was sequenced.", file="omics-variants", column="specimen_id"),
            field("omics_variants", "patient_id", "Patient the specimen was taken from.", PATIENT_KEY, file="omics-variants", column="patient_id"),
            field("omics_variants", "chrom", "Chromosome.", file="omics-variants", column="chrom"),
            field("omics_variants", "pos", "1-based position on the reference genome.", INT, file="omics-variants", column="pos"),
            field("omics_variants", "ref", "Reference allele.", file="omics-variants", column="ref"),
            field("omics_variants", "alt", "Alternate allele.", file="omics-variants", column="alt"),
            field("omics_variants", "gene_symbol", "HGNC gene symbol.", file="omics-variants", column="gene_symbol", **coded(vocab.SYSTEM_HGNC)),
            field("omics_variants", "hgvs_p", "Protein change in HGVS notation.", file="omics-variants", column="hgvs_p"),
            field("omics_variants", "genome_build", "Reference genome assembly.", file="omics-variants", column="genome_build"),
        ]),
        record_set("omop_person", "OMOP CDM PERSON, one record per person.", key="person_id", fields=[
            field("omop_person", "person_id", "OMOP person identifier.", [INT, "sc:Patient"], file="omop-person", column="person_id"),
            field("omop_person", "gender_concept_id", "OMOP standard concept for gender.", INT, file="omop-person", column="gender_concept_id", **coded("https://athena.ohdsi.org")),
            field("omop_person", "year_of_birth", "Year of birth.", INT, file="omop-person", column="year_of_birth"),
            field("omop_person", "person_source_value", "Patient identifier in the source data (FHIR Patient.id).", file="omop-person", column="person_source_value"),
        ]),
        record_set("omop_condition_occurrence", "OMOP CDM CONDITION_OCCURRENCE with the source patient identifier joined in.", key="condition_occurrence_id", fields=[
            field("omop_condition_occurrence", "condition_occurrence_id", "Identifier of the condition record.", INT, file="omop-condition-occurrence", column="condition_occurrence_id"),
            field("omop_condition_occurrence", "person_id", "Person the condition belongs to.", [INT, "sc:Patient"], file="omop-condition-occurrence", column="person_id", references="omop_person/person_id"),
            field("omop_condition_occurrence", "condition_concept_id", "OMOP standard concept (0 = unmapped).", INT, file="omop-condition-occurrence", column="condition_concept_id", **coded("https://athena.ohdsi.org")),
            field("omop_condition_occurrence", "condition_start_date", "Start date of the condition.", DATE, file="omop-condition-occurrence", column="condition_start_date"),
            field("omop_condition_occurrence", "condition_source_value", "Diagnosis code in the source data (ICD-10).", file="omop-condition-occurrence", column="condition_source_value", **coded(vocab.SYSTEM_ICD10)),
            field("omop_condition_occurrence", "person_source_value", "Patient identifier in the source data.", from_field="omop_person/person_source_value"),
        ]),
        record_set("omop_measurement", "OMOP CDM MEASUREMENT (laboratory results).", key="measurement_id", fields=[
            field("omop_measurement", "measurement_id", "Identifier of the measurement record.", INT, file="omop-measurement", column="measurement_id"),
            field("omop_measurement", "person_id", "Person the measurement belongs to.", [INT, "sc:Patient"], file="omop-measurement", column="person_id"),
            field("omop_measurement", "measurement_date", "Date of the measurement.", DATE, file="omop-measurement", column="measurement_date"),
            field("omop_measurement", "value_as_number", "Numeric result, in the unit given by `unit_source_value`.", FLOAT, file="omop-measurement", column="value_as_number"),
            field("omop_measurement", "unit_source_value", "Unit of the result as UCUM code.", file="omop-measurement", column="unit_source_value", **coded(vocab.SYSTEM_UCUM)),
            field("omop_measurement", "measurement_source_value", "Laboratory test in the source data (LOINC).", file="omop-measurement", column="measurement_source_value", **coded(vocab.SYSTEM_LOINC)),
        ]),
    ]  # fmt: skip

    draft = _base(
        dataset_iri,
        "EHDS synthetic multimodal cohort",
        "Synthetic cohort of fictional patients described the way a non-public EHDS dataset would be: HL7 FHIR R4 resources (patients, encounters, diagnoses, laboratory results, prescriptions, imaging studies and reports, specimens), CT-like DICOM images, gene expression and somatic variants, and the same cohort in OMOP CDM layout. All records are linked by a pseudonymous patient identifier. Every distribution is a synthetic sample.",
        ["EHDS", "HealthDCAT-AP", "FHIR", "DICOM", "OMOP", "omics", "multimodal", "synthetic"],
    )  # fmt: skip
    draft["conformsTo"] = [vocab.CROISSANT_1_1, *(vocab.sante("standard", s)["@id"] for s in ("FHIR", "DICOM", "OMOP-CDM"))]
    draft.update(ehds_dataset_properties(dataset_iri, access_level="NON_PUBLIC", health_categories=["EHRS", "HGPD", "HPML"], sample_ids=sample_ids, stats=stats))  # fmt: skip
    draft.update({
        "healthdcatap:healthTheme": [vocab.sante("health-theme", "CANCER_DISEASE"), vocab.sante("health-theme", "NONCOMMUNICABLE_DISEASES")],
        "healthdcatap:hasCodingSystem": [vocab.sante("coding-system", c) for c in ("ICD-10", "SNOMED-CT", "LOINC", "ATC", "UCUM", "HGNC", "DICOM-CT", "OHDSI-VOCAB")],
        "healthdcatap:populationCoverage": "Fictional adults with chronic conditions; every second patient has non-small cell lung cancer with imaging and tumour sequencing.",
        "dpv:hasPersonalData": [{"@id": f"{vocab.PREFIXES['dpvpd']}{c}"} for c in ("Age", "Gender", "HealthRecord", "Genetic")],
        "temporalCoverage": "2021-01-04/2024-12-31",
        "healthdcatap:retentionPeriod": {"@type": "dct:PeriodOfTime", "dcat:startDate": "2026-11-27", "dcat:endDate": "2036-11-27"},
        "dct:spatial": [vocab.eu("country", c) for c in ("BEL", "DEU", "ESP", "FRA", "ITA", "NLD")],
        "rai:dataBiases": "Sampling is uniform over a fixed list of conditions and countries and does not reflect any real population.",
    })  # fmt: skip
    draft["distribution"] = distribution
    draft["recordSet"] = record_sets
    return canonicalize(draft, root)
