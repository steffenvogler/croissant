"""Deterministic synthetic multimodal cohort for EHDS-flavoured Croissant examples.

One call to `generate()` writes, for the same fictional patients:

    fhir/*.ndjson            HL7 FHIR R4 resources, one resource type per file
                             (the FHIR Bulk Data export layout)
    dicom/<patient>/<study>/<series>/<n>.dcm
                             CT-like DICOM instances (pydicom), consistent with the
                             FHIR ImagingStudy resources
    imaging/dicom_manifest.csv
                             flat sidecar table of DICOM header attributes
    omics/expression_tpm.tsv, omics/variants.tsv, omics/variants.vcf
    omop/person.csv, condition_occurrence.csv, measurement.csv
                             the same cohort in OMOP CDM v5.4 layout
    cohort/splits.csv        patient-level train/val/test assignment

Nothing here is derived from real people. Values are drawn from a seeded random
generator; clinical plausibility is deliberately shallow, since the purpose is to
exercise metadata and loaders, not to model disease.

The FHIR resources carry the `HTEST` security label and the DICOM files set
`PatientIdentityRemoved`, the standard markers for test data in both ecosystems.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import pathlib
import random
import uuid

from croissant_ehds import vocab

_UID_NAMESPACE = uuid.UUID("6f1d1c9e-3b1f-4f0e-9a51-0d6c5e7a2b10")
REFERENCE_DATE = dt.date(2024, 12, 31)

# key, ICD-10 code, ICD-10 display, SNOMED CT code, SNOMED CT display, OMOP concept id
# (0 = unmapped; only ids verified against the OHDSI vocabulary are filled in).
CONDITIONS = {
    "nsclc": ("C34.9", "Malignant neoplasm of bronchus or lung, unspecified", "254637007", "Non-small cell lung cancer", 0),
    "t2dm": ("E11.9", "Type 2 diabetes mellitus without complications", "44054006", "Diabetes mellitus type 2", 201826),
    "htn": ("I10", "Essential (primary) hypertension", "59621000", "Essential hypertension", 320128),
    "copd": ("J44.9", "Chronic obstructive pulmonary disease, unspecified", "13645005", "Chronic obstructive lung disease", 255573),
    "ckd3": ("N18.3", "Chronic kidney disease, stage 3", "433144002", "Chronic kidney disease stage 3", 0),
}  # fmt: skip

# LOINC code, display, UCUM unit, mean, standard deviation, decimals
LABS = [
    ("718-7", "Hemoglobin [Mass/volume] in Blood", "g/dL", 13.6, 1.3, 1),
    ("2345-7", "Glucose [Mass/volume] in Serum or Plasma", "mg/dL", 98.0, 12.0, 0),
    ("2160-0", "Creatinine [Mass/volume] in Serum or Plasma", "mg/dL", 0.95, 0.18, 2),
    ("1988-5", "C reactive protein [Mass/volume] in Serum or Plasma", "mg/L", 3.0, 2.0, 1),
]
HBA1C = ("4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood", "%", 7.4, 0.8, 1)

# condition key -> ATC code, display, dosage text
MEDICATIONS = {
    "t2dm": ("A10BA02", "metformin", "500 mg twice daily"),
    "htn": ("C09AA05", "ramipril", "5 mg once daily"),
    "copd": ("R03AC02", "salbutamol", "100 micrograms as needed"),
}

# HGNC symbol, Ensembl gene id
GENES = [
    ("EGFR", "ENSG00000146648"), ("KRAS", "ENSG00000133703"), ("TP53", "ENSG00000141510"),
    ("ALK", "ENSG00000171094"), ("BRCA1", "ENSG00000012048"), ("BRCA2", "ENSG00000139618"),
    ("MYC", "ENSG00000136997"), ("PTEN", "ENSG00000171862"), ("GAPDH", "ENSG00000111640"),
    ("ACTB", "ENSG00000075624"),
]  # fmt: skip

# gene, chromosome, GRCh38 position, ref, alt, protein change (HGVS)
VARIANTS = [
    ("EGFR", "chr7", 55191822, "T", "G", "p.Leu858Arg"),
    ("KRAS", "chr12", 25245351, "C", "A", "p.Gly12Cys"),
    ("TP53", "chr17", 7675088, "C", "T", "p.Arg175His"),
]

_COUNTRIES = ["DE", "FR", "NL", "BE", "ES", "IT"]
_HTEST = {
    "security": [{
        "system": "http://terminology.hl7.org/CodeSystem/v3-ActReason",
        "code": "HTEST",
        "display": "test health data",
    }]
}  # fmt: skip


def dicom_uid(*parts: object) -> str:
    """Deterministic DICOM UID under the UUID-derived `2.25` root."""
    return f"2.25.{uuid.uuid5(_UID_NAMESPACE, '/'.join(map(str, parts))).int}"


def _coding(system: str, code: str, display: str | None = None) -> dict:
    coding = {"system": system, "code": code}
    if display:
        coding["display"] = display
    return coding


def _ref(resource_type: str, resource_id: str) -> dict:
    return {"reference": f"{resource_type}/{resource_id}"}


def _instant(day: dt.date, hour: int, minute: int) -> str:
    """FHIR dateTime with an explicit UTC offset (Central European Time)."""
    return f"{day.isoformat()}T{hour:02d}:{minute:02d}:00+01:00"


def _write_ndjson(path: pathlib.Path, resources: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for resource in resources:
            f.write(json.dumps(resource, separators=(",", ":"), ensure_ascii=False) + "\n")


def _write_table(path: pathlib.Path, rows: list[dict], delimiter: str = ",") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=delimiter, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _ct_slice(seed: int, size: int, index: int, n_slices: int, lesion: bool):
    """A CT-like slice in Hounsfield units: air, a soft-tissue disc, optional lesion."""
    import numpy as np

    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size]
    centre = (size - 1) / 2
    radius = size * (0.36 + 0.06 * np.sin(np.pi * (index + 0.5) / n_slices))
    body = (yy - centre) ** 2 + (xx - centre) ** 2 <= radius**2
    hu = np.full((size, size), -1000.0)
    hu[body] = 40.0 + rng.normal(0.0, 12.0, size=int(body.sum()))
    if lesion:
        ly, lx = centre - size * 0.12, centre + size * 0.15
        blob = (yy - ly) ** 2 + (xx - lx) ** 2 <= (size * 0.09) ** 2
        hu[blob & body] += 55.0
    return np.rint(hu).astype(np.int16)


def _write_dicom(path: pathlib.Path, hu, attrs: dict) -> None:
    import pydicom
    from pydicom.dataset import FileDataset
    from pydicom.dataset import FileMetaDataset
    from pydicom.uid import CTImageStorage
    from pydicom.uid import ExplicitVRLittleEndian

    path.parent.mkdir(parents=True, exist_ok=True)
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = CTImageStorage
    meta.MediaStorageSOPInstanceUID = attrs["SOPInstanceUID"]
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset(str(path), {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID = CTImageStorage
    ds.ImageType = ["DERIVED", "SECONDARY", "AXIAL"]
    ds.Manufacturer = "croissant-ehds synthetic generator"
    ds.PatientName = f"SYNTHETIC^{attrs['PatientID']}"
    ds.PatientBirthDate = ""
    ds.PatientIdentityRemoved = "YES"
    ds.DeidentificationMethod = "Synthetic data, no real patient"
    ds.BodyPartExamined = "CHEST"
    ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated = 16
    ds.BitsStored = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 1  # signed
    ds.RescaleType = "HU"
    for keyword, value in attrs.items():
        setattr(ds, keyword, value)
    ds.Rows, ds.Columns = hu.shape
    # Stored value = (HU - intercept) / slope, as in real CT.
    stored = (hu.astype("float64") - attrs["RescaleIntercept"]) / attrs["RescaleSlope"]
    ds.PixelData = stored.round().astype("<i2").tobytes()
    if int(pydicom.__version__.split(".")[0]) >= 3:
        ds.save_as(str(path), enforce_file_format=True)
    else:  # pragma: no cover - pydicom 2.x
        ds.is_little_endian, ds.is_implicit_VR = True, False
        ds.save_as(str(path), write_like_original=False)


def generate(
    out_dir: str | pathlib.Path,
    n_patients: int = 12,
    seed: int = 20250326,
    slices: int = 4,
    image_size: int = 32,
    numeric_ids: bool = False,
    with_dicom: bool = True,
) -> dict:
    """Writes the synthetic cohort below `out_dir` and returns summary statistics.

    Args:
        out_dir: Target directory (created if needed).
        n_patients: Cohort size. Every second patient is an oncology patient with
            imaging, a tissue specimen and omics data.
        seed: Seed of the random generator; same seed, same bytes for text files.
        slices: DICOM instances per imaging series.
        image_size: Rows and columns of each DICOM instance.
        numeric_ids: Use zero-padded numeric patient ids ("00001") instead of
            "P0001". Used by a fit-gap probe on identifier fidelity.
        with_dicom: Set to False to skip DICOM (no pydicom/numpy needed).
    """
    out = pathlib.Path(out_dir)
    rng = random.Random(seed)
    resources: dict[str, list[dict]] = {
        name: []
        for name in (
            "Patient", "Encounter", "Condition", "Observation", "MedicationRequest",
            "ImagingStudy", "DiagnosticReport", "Specimen",
        )
    }  # fmt: skip
    manifest, expression, variants, splits = [], [], [], []
    omop_person, omop_condition, omop_measurement = [], [], []
    ages = []

    for i in range(n_patients):
        pid = f"{i + 1:05d}" if numeric_ids else f"P{i + 1:04d}"
        oncology = i % 2 == 0
        sex = rng.choice(["female", "male"])
        birth = dt.date(rng.randint(1940, 1992), rng.randint(1, 12), rng.randint(1, 28))
        ages.append((REFERENCE_DATE - birth).days // 365)
        subject = _ref("Patient", pid)
        resources["Patient"].append({
            "resourceType": "Patient", "id": pid, "meta": _HTEST,
            "identifier": [{"system": "https://example.org/ehds-synthetic/pseudonym", "value": pid}],
            "gender": sex, "birthDate": birth.isoformat(),
            "address": [{"country": rng.choice(_COUNTRIES)}],
        })  # fmt: skip
        splits.append({"patient_id": pid, "split": ("train", "train", "train", "train", "val", "test")[i % 6]})
        omop_person.append({
            "person_id": i + 1, "gender_concept_id": 8532 if sex == "female" else 8507,
            "year_of_birth": birth.year, "month_of_birth": birth.month, "day_of_birth": birth.day,
            "race_concept_id": 0, "ethnicity_concept_id": 0,
            "person_source_value": pid, "gender_source_value": sex,
        })  # fmt: skip

        keys = (["nsclc"] if oncology else []) + rng.sample(["t2dm", "htn", "copd", "ckd3"], k=rng.randint(1, 2))
        first_visit = dt.date(2021, 1, 4) + dt.timedelta(days=rng.randint(0, 900))
        visits = [first_visit, first_visit + dt.timedelta(days=rng.randint(30, 400))]
        encounter_ids = []
        for v, day in enumerate(visits):
            eid = f"{pid}-enc{v + 1}"
            encounter_ids.append(eid)
            inpatient = oncology and v == 1
            resources["Encounter"].append({
                "resourceType": "Encounter", "id": eid, "meta": _HTEST, "status": "finished",
                "class": _coding("http://terminology.hl7.org/CodeSystem/v3-ActCode", "IMP" if inpatient else "AMB"),
                "subject": subject,
                "period": {"start": _instant(day, 9, 0), "end": _instant(day + dt.timedelta(days=3 if inpatient else 0), 11, 30)},
            })  # fmt: skip

        for c, key in enumerate(keys):
            icd, icd_display, snomed, snomed_display, concept_id = CONDITIONS[key]
            cid = f"{pid}-cond{c + 1}"
            resources["Condition"].append({
                "resourceType": "Condition", "id": cid, "meta": _HTEST,
                "clinicalStatus": {"coding": [_coding("http://terminology.hl7.org/CodeSystem/condition-clinical", "active")]},
                "verificationStatus": {"coding": [_coding("http://terminology.hl7.org/CodeSystem/condition-ver-status", "confirmed")]},
                "category": [{"coding": [_coding("http://terminology.hl7.org/CodeSystem/condition-category", "encounter-diagnosis")]}],
                # Convention used by the Croissant example: ICD-10 first, SNOMED CT second.
                "code": {"coding": [_coding(vocab.SYSTEM_ICD10, icd, icd_display), _coding(vocab.SYSTEM_SNOMED, snomed, snomed_display)], "text": icd_display},
                "subject": subject, "encounter": _ref("Encounter", encounter_ids[0]),
                "onsetDateTime": visits[0].isoformat(), "recordedDate": _instant(visits[0], 10, 0),
            })  # fmt: skip
            omop_condition.append({
                "condition_occurrence_id": len(omop_condition) + 1, "person_id": i + 1,
                "condition_concept_id": concept_id, "condition_start_date": visits[0].isoformat(),
                "condition_type_concept_id": 32817, "condition_source_value": icd,
            })  # fmt: skip
            if key in MEDICATIONS:
                atc, drug, dosage = MEDICATIONS[key]
                resources["MedicationRequest"].append({
                    "resourceType": "MedicationRequest", "id": f"{pid}-med{c + 1}", "meta": _HTEST,
                    "status": "active", "intent": "order",
                    "medicationCodeableConcept": {"coding": [_coding(vocab.SYSTEM_ATC, atc, drug)], "text": drug},
                    "subject": subject, "encounter": _ref("Encounter", encounter_ids[0]),
                    "authoredOn": _instant(visits[0], 10, 30), "dosageInstruction": [{"text": dosage}],
                })  # fmt: skip

        for v, day in enumerate(visits):
            panel = LABS + ([HBA1C] if "t2dm" in keys else [])
            for loinc, display, unit, mean, sd, decimals in panel:
                shift = 1.5 if (loinc == "2345-7" and "t2dm" in keys) else 1.0
                shift = 1.6 if (loinc == "2160-0" and "ckd3" in keys) else shift
                value = round(max(0.1, rng.gauss(mean * shift, sd)), decimals)
                resources["Observation"].append({
                    "resourceType": "Observation", "id": f"{pid}-obs{len(resources['Observation']) + 1}", "meta": _HTEST,
                    "status": "final",
                    "category": [{"coding": [_coding("http://terminology.hl7.org/CodeSystem/observation-category", "laboratory")]}],
                    "code": {"coding": [_coding(vocab.SYSTEM_LOINC, loinc, display)], "text": display},
                    "subject": subject, "encounter": _ref("Encounter", encounter_ids[v]),
                    "effectiveDateTime": _instant(day, 9, 30),
                    "valueQuantity": {"value": value, "unit": unit, "system": vocab.SYSTEM_UCUM, "code": unit},
                })  # fmt: skip
                omop_measurement.append({
                    "measurement_id": len(omop_measurement) + 1, "person_id": i + 1,
                    "measurement_concept_id": 0, "measurement_date": day.isoformat(),
                    "measurement_type_concept_id": 32817, "value_as_number": value,
                    "unit_source_value": unit, "measurement_source_value": loinc,
                })  # fmt: skip

        if not oncology:
            continue

        study_id, study_uid = f"{pid}-study1", dicom_uid(seed, pid, "study")
        series_uid = dicom_uid(seed, pid, "series")
        instances = []
        for n in range(slices):
            sop_uid = dicom_uid(seed, pid, "instance", n)
            relative = f"{pid}/{study_id}/series1/{n + 1:04d}.dcm"
            location = round(-40.0 + n * 5.0, 1)
            instances.append({"uid": sop_uid, "sopClass": _coding("urn:ietf:rfc:3986", "urn:oid:1.2.840.10008.5.1.4.1.1.2"), "number": n + 1})
            manifest.append({
                "file": relative, "patient_id": pid, "study_id": study_id, "study_instance_uid": study_uid,
                "series_instance_uid": series_uid, "sop_instance_uid": sop_uid, "modality": "CT",
                "body_part_examined": "CHEST", "instance_number": n + 1, "slice_location_mm": location,
                "rows": image_size, "columns": image_size, "pixel_spacing_mm": 10.0, "slice_thickness_mm": 5.0,
                "rescale_slope": 1, "rescale_intercept": -1024,
            })  # fmt: skip
            if with_dicom:
                hu = _ct_slice(seed * 100003 + i * 101 + n, image_size, n, slices, lesion=n in (1, 2))
                _write_dicom(out / "dicom" / relative, hu, {
                    "SOPInstanceUID": sop_uid, "PatientID": pid, "PatientSex": "F" if sex == "female" else "M",
                    "StudyInstanceUID": study_uid, "SeriesInstanceUID": series_uid, "StudyID": study_id,
                    "StudyDate": visits[1].strftime("%Y%m%d"), "Modality": "CT", "SeriesNumber": 1,
                    "InstanceNumber": n + 1, "SliceLocation": location, "ImagePositionPatient": [0.0, 0.0, location],
                    "PixelSpacing": [10.0, 10.0], "SliceThickness": 5.0, "RescaleSlope": 1, "RescaleIntercept": -1024,
                })  # fmt: skip
        ct = _coding(vocab.SYSTEM_DCM, "CT", "Computed Tomography")
        resources["ImagingStudy"].append({
            "resourceType": "ImagingStudy", "id": study_id, "meta": _HTEST, "status": "available",
            "identifier": [{"system": "urn:dicom:uid", "value": f"urn:oid:{study_uid}"}],
            "modality": [ct], "subject": subject, "encounter": _ref("Encounter", encounter_ids[1]),
            "started": _instant(visits[1], 14, 0), "numberOfSeries": 1, "numberOfInstances": slices,
            "series": [{
                "uid": series_uid, "number": 1, "modality": ct, "numberOfInstances": slices,
                "bodySite": _coding(vocab.SYSTEM_SNOMED, "51185008", "Thoracic structure"), "instance": instances,
            }],
        })  # fmt: skip
        resources["DiagnosticReport"].append({
            "resourceType": "DiagnosticReport", "id": f"{pid}-report1", "meta": _HTEST, "status": "final",
            "category": [{"coding": [_coding("http://terminology.hl7.org/CodeSystem/v2-0074", "RAD", "Radiology")]}],
            "code": {"coding": [_coding(vocab.SYSTEM_LOINC, "18748-4", "Diagnostic imaging study")]},
            "subject": subject, "encounter": _ref("Encounter", encounter_ids[1]),
            "effectiveDateTime": _instant(visits[1], 16, 0), "imagingStudy": [_ref("ImagingStudy", study_id)],
            "conclusion": "Synthetic report: solitary nodule in the right upper lobe; no pleural effusion.",
        })  # fmt: skip
        specimen_id = f"{pid}-spec1"
        resources["Specimen"].append({
            "resourceType": "Specimen", "id": specimen_id, "meta": _HTEST, "status": "available",
            "type": {"coding": [_coding(vocab.SYSTEM_SNOMED, "119376003", "Tissue specimen")]},
            "subject": subject, "collection": {"collectedDateTime": _instant(visits[1], 15, 0)},
        })  # fmt: skip
        carried = [VARIANTS[i // 2 % len(VARIANTS)]] + ([VARIANTS[2]] if rng.random() < 0.4 and i // 2 % 3 != 2 else [])
        for gene, chrom, pos, ref_allele, alt, hgvs in carried:
            variants.append({
                "specimen_id": specimen_id, "patient_id": pid, "chrom": chrom, "pos": pos, "ref": ref_allele,
                "alt": alt, "gene_symbol": gene, "hgvs_p": hgvs, "genome_build": "GRCh38", "genotype": "0/1",
            })  # fmt: skip
        mutated = {v[0] for v in carried}
        for symbol, ensembl in GENES:
            scale = 3.0 if symbol in mutated and symbol != "TP53" else 1.0
            tpm = round(rng.lognormvariate(3.0, 0.6) * scale * (20.0 if symbol in ("GAPDH", "ACTB") else 1.0), 2)
            expression.append({"specimen_id": specimen_id, "patient_id": pid, "gene_symbol": symbol, "ensembl_gene_id": ensembl, "tpm": tpm})  # fmt: skip

    for name, items in resources.items():
        _write_ndjson(out / "fhir" / f"{name}.ndjson", items)
    _write_table(out / "imaging" / "dicom_manifest.csv", manifest)
    _write_table(out / "omics" / "expression_tpm.tsv", expression, delimiter="\t")
    _write_table(out / "omics" / "variants.tsv", variants, delimiter="\t")
    _write_vcf(out / "omics" / "variants.vcf", variants)
    _write_table(out / "omop" / "person.csv", omop_person)
    _write_table(out / "omop" / "condition_occurrence.csv", omop_condition)
    _write_table(out / "omop" / "measurement.csv", omop_measurement)
    _write_table(out / "cohort" / "splits.csv", splits)

    records = {name: len(items) for name, items in resources.items()}
    records.update(
        dicom_instances=len(manifest), expression=len(expression), variants=len(variants),
        omop_person=len(omop_person), omop_condition_occurrence=len(omop_condition),
        omop_measurement=len(omop_measurement),
    )  # fmt: skip
    return {
        "n_patients": n_patients, "seed": seed, "min_age": min(ages), "max_age": max(ages),
        "records": records, "n_records": sum(records.values()),
        "image_shape": [image_size, image_size], "with_dicom": with_dicom,
    }  # fmt: skip


def _write_vcf(path: pathlib.Path, variants: list[dict]) -> None:
    """Minimal multi-sample VCF 4.2 with one column per specimen."""
    samples = sorted({v["specimen_id"] for v in variants})
    sites = sorted({(v["chrom"], v["pos"], v["ref"], v["alt"], v["gene_symbol"]) for v in variants},
                   key=lambda s: (int(s[0][3:]), s[1]))  # fmt: skip
    carriers = {(v["chrom"], v["pos"], v["specimen_id"]) for v in variants}
    lines = [
        "##fileformat=VCFv4.2", "##source=croissant-ehds synthetic generator", "##reference=GRCh38",
        '##INFO=<ID=GENE,Number=1,Type=String,Description="HGNC gene symbol">',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        "\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", *samples]),
    ]  # fmt: skip
    for chrom, pos, ref_allele, alt, gene in sites:
        genotypes = ["0/1" if (chrom, pos, s) in carriers else "0/0" for s in samples]
        lines.append("\t".join([chrom, str(pos), ".", ref_allele, alt, ".", "PASS", f"GENE={gene}", "GT", *genotypes]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def sha256(path: str | pathlib.Path) -> str:
    """Hex SHA-256 of a file."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_fhir(fhir_dir: str | pathlib.Path) -> dict[str, int]:
    """Validates every NDJSON resource against the FHIR R4B models.

    Uses `fhir.resources` (pydantic models generated from the FHIR definitions), so
    this is base-specification conformance: cardinalities, data types and required
    bindings. It does not validate against HL7 Europe / EEHRxF profiles; that needs
    the HL7 FHIR validator with the relevant implementation guides.

    Returns the number of validated resources per resource type.
    """
    from fhir.resources.R4B import get_fhir_model_class

    counts: dict[str, int] = {}
    for path in sorted(pathlib.Path(fhir_dir).glob("*.ndjson")):
        for line in path.read_text(encoding="utf-8").splitlines():
            resource = json.loads(line)
            model = get_fhir_model_class(resource["resourceType"])
            model.model_validate(resource)
            counts[resource["resourceType"]] = counts.get(resource["resourceType"], 0) + 1
    return counts
