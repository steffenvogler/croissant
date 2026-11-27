"""Executable fit-gap probes: what Croissant 1.1 / mlcroissant can do for EHDS data.

Each probe builds a tiny dataset in a temporary folder, runs the installed
`mlcroissant` on it and reports what happened. The fit-gap analysis (FIT_GAP.md)
cites probes by id, so every claim in it can be re-checked with

    python -m croissant_ehds probes

Status values:
    supported   works as needed
    workaround  works, but only with a convention or a detour (detail says which)
    gap         does not work; the expected behaviour is in `expected`
"""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import hashlib
import json
import logging
import pathlib
import tempfile
import traceback
from typing import Any, Callable

from croissant_ehds import vocab

Json = dict[str, Any]


@dataclasses.dataclass(frozen=True)
class Result:
    """Outcome of one probe."""

    id: str
    area: str
    title: str
    priority: str  # critical | convenience | nice-to-have (priority if it is a gap)
    status: str  # supported | workaround | gap
    expected: str
    observed: str


_PROBES: list[tuple[str, str, str, str, str, Callable[[pathlib.Path], tuple[str, str]]]] = []


def probe(probe_id: str, area: str, title: str, priority: str, expected: str):
    """Registers a probe function returning (status, observed)."""

    def register(fn: Callable[[pathlib.Path], tuple[str, str]]):
        _PROBES.append((probe_id, area, title, priority, expected, fn))
        return fn

    return register


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
@contextlib.contextmanager
def _quiet():
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(previous)


def _doc(**extra: Any) -> Json:
    from croissant_ehds.build import context

    return {
        "@context": context(), "@type": "sc:Dataset", "conformsTo": vocab.CROISSANT_1_1,
        "name": "probe", "description": "probe", "url": "https://example.org/probe",
        "license": "https://creativecommons.org/publicdomain/zero/1.0/", "version": "1.0.0",
        "creator": {"@type": "sc:Organization", "name": "probe"}, "datePublished": "2026-01-01",
        "citeAs": "probe", **extra,
    }  # fmt: skip


def _file(root: pathlib.Path, file_id: str, rel: str, content: str | bytes, encoding: str) -> Json:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode() if isinstance(content, str) else content
    path.write_bytes(data)
    file_id = f"file-{file_id}"
    return {"@type": "cr:FileObject", "@id": file_id, "name": file_id, "contentUrl": rel,
            "encodingFormat": encoding, "sha256": hashlib.sha256(data).hexdigest()}  # fmt: skip


def _field(rs: str, name: str, data_type: Any = "sc:Text", **source: Any) -> Json:
    extra = {k: source.pop(k) for k in ("references", "isArray", "arrayShape") if k in source}
    if "from_field" in source:
        src: Json = {"field": {"@id": source.pop("from_field")}}
    else:
        src = {"fileSet": {"@id": source.pop("file_set")}} if "file_set" in source else {"fileObject": {"@id": f"file-{source.pop('file')}"}}
        src["extract"] = {"column": source.pop("column")} if "column" in source else {"fileProperty": source.pop("file_property")}
        if "transform" in source:
            src["transform"] = source.pop("transform")
    if "references" in extra:
        extra["references"] = {"field": {"@id": extra["references"]}}
    return {"@type": "cr:Field", "@id": f"{rs}/{name}", "name": name, "dataType": data_type, "source": src, **extra}


def _rs(name: str, *fields: Json, **extra: Any) -> Json:
    return {"@type": "cr:RecordSet", "@id": name, "name": name, **extra, "field": list(fields)}


def _load(root: pathlib.Path, doc: Json) -> Any:
    import mlcroissant as mlc

    path = root / "metadata.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    with _quiet():
        return mlc.Dataset(jsonld=str(path))


def _records(root: pathlib.Path, doc: Json, record_set: str) -> list[Json]:
    with _quiet():
        return [{k.split("/")[-1]: v for k, v in r.items()} for r in _load(root, doc).records(record_set=record_set)]


def _error(e: BaseException) -> str:
    cause = e.__cause__ or e
    return f"{type(cause).__name__}: {str(cause).splitlines()[0][:160]}"


def _text(value: Any) -> Any:
    return value.decode() if isinstance(value, bytes) else value


# --------------------------------------------------------------------------------------
# Metadata and catalogue
# --------------------------------------------------------------------------------------
@probe("P01", "catalogue", "External-vocabulary properties survive load and to_json()", "critical",
       "HealthDCAT-AP, DPV, ODRL and PROV properties on Dataset, FileObject, RecordSet and Field are preserved")  # fmt: skip
def _p01(root):
    doc = _doc(**{
        "healthdcatap:healthCategory": vocab.sante("healthcategories", "EHRS"),
        "dct:accessRights": {"@id": vocab.access_right("NON_PUBLIC")},
        "dpv:hasPurpose": {"@type": "dpv:Purpose", "dct:description": "research"},
    })  # fmt: skip
    f = _file(root, "f", "data/a.csv", "a\n1\n", "text/csv") | {"dcat:accessURL": {"@id": "https://example.org/apply"}}
    doc["distribution"] = [f]
    doc["recordSet"] = [_rs("r", _field("r", "a", file="f", column="a") | {"prov:wasDerivedFrom": "https://example.org/src"}, **{"prov:wasAttributedTo": {"@type": "prov:Agent"}})]
    out = _load(root, doc).metadata.to_json()
    kept = [
        "healthdcatap:healthCategory" in out, "dct:accessRights" in out, "dpv:hasPurpose" in out,
        "dcat:accessURL" in out["distribution"][0], "prov:wasAttributedTo" in out["recordSet"][0],
        "prov:wasDerivedFrom" in out["recordSet"][0]["field"][0],
    ]  # fmt: skip
    return ("supported" if all(kept) else "gap"), f"{sum(kept)}/{len(kept)} properties preserved"


@probe("P02", "catalogue", "Typed literals in extension properties keep their datatype", "convenience",
       '{"@value": "2026-01-01", "@type": "xsd:date"} is written back with its datatype')  # fmt: skip
def _p02(root):
    doc = _doc(**{"healthdcatap:retentionPeriod": {"@type": "dct:PeriodOfTime", "dcat:startDate": {"@value": "2026-01-01", "@type": "xsd:date"}}})
    out = _load(root, doc).metadata.to_json()["healthdcatap:retentionPeriod"]["dcat:startDate"]
    if isinstance(out, dict) and "@type" in out:
        return "supported", f"written back as {out}"
    return "gap", f"written back as {out!r}: datatype dropped; the HealthDCAT-AP export has to restore xsd:date"


@probe("P03", "catalogue", "Extension properties may reference the dataset node", "convenience",
       "an ODRL policy with odrl:target pointing back at the dataset @id loads")  # fmt: skip
def _p03(root):
    iri = "https://example.org/probe"
    doc = _doc(**{"@id": iri, "usageInfo": {"@type": "odrl:Offer", "@id": f"{iri}/policy",
               "odrl:permission": {"odrl:action": {"@id": "odrl:use"}, "odrl:target": {"@id": iri}}}})  # fmt: skip
    try:
        _load(root, doc).metadata.to_json()
        return "supported", "loads"
    except Exception as e:  # noqa: BLE001
        return "gap", f"{_error(e)} (reference cycle in JSON-LD expansion); target omitted, export adds it"


@probe("P04", "catalogue", "Multilingual name and description", "convenience", "language maps round-trip")
def _p04(root):
    doc = _doc(description={"en": "Synthetic cohort", "de": "Synthetische Kohorte", "fr": "Cohorte synthétique"})
    out = _load(root, doc).metadata.to_json()["description"]
    return ("supported" if isinstance(out, dict) and len(out) == 3 else "gap"), f"description={out}"


@probe("P05", "catalogue", "Catalogue-only description (no distribution)", "critical",
       "a non-public dataset can be described before any file is shared")  # fmt: skip
def _p05(root):
    issues = _load(root, _doc()).metadata.ctx.issues
    return ("supported" if not issues.errors else "gap"), f"errors={len(issues.errors)}, warnings={len(issues.warnings)}"


@probe("P06", "access", "FileObject for a file inside a secure processing environment", "critical",
       "a FileObject without a public contentUrl or checksum (the file is only reachable after a data permit) validates")  # fmt: skip
def _p06(root):
    import mlcroissant as mlc

    base = {"@type": "cr:FileObject", "@id": "f", "name": "f", "encodingFormat": "text/csv"}
    cases = {
        "no checksum": _doc(distribution=[base | {"contentUrl": "https://spe.example.org/extract.csv"}]),
        "no contentUrl": _doc(distribution=[base | {"sha256": "0" * 64}]),
        "no checksum, isLiveDataset": _doc(isLiveDataset=True, distribution=[base | {"contentUrl": "https://spe.example.org/extract.csv"}]),
    }  # fmt: skip
    outcome = {}
    for label, doc in cases.items():
        try:
            _load(root, doc)
            outcome[label] = "ok"
        except mlc.ValidationError as e:
            outcome[label] = str(e).split("] ")[-1].splitlines()[0][:70]
    status = "workaround" if outcome["no checksum, isLiveDataset"] == "ok" else "gap"
    return status, "; ".join(f"{k}: {v}" for k, v in outcome.items()) + ". isLiveDataset misstates the dataset."


# --------------------------------------------------------------------------------------
# Identifiers and linkage
# --------------------------------------------------------------------------------------
@probe("P07", "linkage", "Identifiers with leading zeros keep their value", "critical",
       'patient id "00042" stays "00042" in CSV and JSON Lines when the field is sc:Text')  # fmt: skip
def _p07(root):
    csv = _file(root, "c", "data/p.csv", "patient_id\n00042\n", "text/csv")
    ndjson = _file(root, "j", "data/p.ndjson", '{"id": "00042"}\n', "application/jsonlines")
    doc = _doc(distribution=[csv, ndjson], recordSet=[_rs("a", _field("a", "id", file="c", column="patient_id")), _rs("b", _field("b", "id", file="j", column="id"))])
    got = {"csv": _text(_records(root, doc, "a")[0]["id"]), "jsonl": _text(_records(root, doc, "b")[0]["id"])}
    ok = all(v == "00042" for v in got.values())
    return ("supported" if ok else "gap"), f"read back as {got}: the reader infers numbers before the sc:Text cast"


@probe("P08", "linkage", "Join on a text key (foreign key between RecordSets)", "critical",
       "observations/patient_id references patients/id and brings in patients/sex")  # fmt: skip
def _p08(root):
    pats = _file(root, "p", "data/p.csv", "id,sex\nP1,female\nP2,male\n", "text/csv")
    obs = _file(root, "o", "data/o.csv", "obs,patient\no1,P1\no2,P2\n", "text/csv")
    doc = _doc(distribution=[pats, obs], recordSet=[
        _rs("patients", _field("patients", "id", file="p", column="id"), _field("patients", "sex", file="p", column="sex"), key={"@id": "patients/id"}),
        _rs("obs", _field("obs", "id", file="o", column="obs"), _field("obs", "patient_id", file="o", column="patient", references="patients/id"),
            _field("obs", "sex", from_field="patients/sex")),
    ])  # fmt: skip
    rows = _records(root, doc, "obs")
    joined = [_text(r["sex"]) for r in rows]
    if joined == ["female", "male"]:
        return "supported", f"sex={joined}"
    return "gap", f"sex={joined}: the left key is str, the right key already cast to bytes, so the merge matches nothing and returns nulls without an error"


@probe("P09", "linkage", "Join on an integer key", "critical", "OMOP-style integer person_id joins")
def _p09(root):
    person = _file(root, "p", "data/person.csv", "person_id,src\n1,P1\n2,P2\n", "text/csv")
    cond = _file(root, "c", "data/cond.csv", "id,person_id\n10,1\n11,2\n", "text/csv")
    doc = _doc(distribution=[person, cond], recordSet=[
        _rs("person", _field("person", "person_id", "sc:Integer", file="p", column="person_id"), _field("person", "src", file="p", column="src"), key={"@id": "person/person_id"}),
        _rs("cond", _field("cond", "id", "sc:Integer", file="c", column="id"), _field("cond", "person_id", "sc:Integer", file="c", column="person_id", references="person/person_id"),
            _field("cond", "src", from_field="person/src")),
    ])  # fmt: skip
    joined = [_text(r["src"]) for r in _records(root, doc, "cond")]
    return ("supported" if joined == ["P1", "P2"] else "gap"), f"src={joined}"


@probe("P10", "linkage", "Join on a key derived by a transform (FHIR Reference -> id)", "critical",
       'subject.reference "Patient/P1" is reduced to "P1" by jsonPath + regex and joined to Patient.id')  # fmt: skip
def _p10(root):
    pats = _file(root, "p", "data/Patient.ndjson", '{"id":"P1","gender":"female"}\n{"id":"P2","gender":"male"}\n', "application/jsonlines")
    obs = _file(root, "o", "data/Observation.ndjson", '{"id":"o1","subject":{"reference":"Patient/P1"}}\n{"id":"o2","subject":{"reference":"Patient/P2"}}\n', "application/jsonlines")
    ref = _field("obs", "patient_id", file="o", column="subject", transform=[{"jsonPath": "reference"}, {"regex": "^Patient/(.+)$"}])
    patients = _rs("patients", _field("patients", "id", file="p", column="id"), _field("patients", "gender", file="p", column="gender"), key={"@id": "patients/id"})
    no_join = _doc(distribution=[pats, obs], recordSet=[patients, _rs("obs", _field("obs", "id", file="o", column="id"), ref)])
    extracted = [_text(r["patient_id"]) for r in _records(root, no_join, "obs")]
    joined_doc = copy.deepcopy(no_join)
    joined_doc["recordSet"][1]["field"][1]["references"] = {"field": {"@id": "patients/id"}}
    joined_doc["recordSet"][1]["field"].append(_field("obs", "gender", from_field="patients/gender"))
    joined = [(_text(r["patient_id"]), _text(r["gender"])) for r in _records(root, joined_doc, "obs")]
    if extracted == ["P1", "P2"] and joined == [("P1", "female"), ("P2", "male")]:
        return "supported", f"{joined}"
    return "gap", f"extraction alone: {extracted}; with references + joined field: {joined}. Adding the reference also nulls the extracted key; cross-resource FHIR joins are not possible"


# --------------------------------------------------------------------------------------
# FHIR / nested JSON
# --------------------------------------------------------------------------------------
@probe("P11", "fhir", "FHIR NDJSON (Bulk Data export) with nested elements", "critical",
       "one record per resource; nested values (code.coding[0].code, valueQuantity.value) extracted")  # fmt: skip
def _p11(root):
    line = {"resourceType": "Observation", "id": "o1", "code": {"coding": [{"system": vocab.SYSTEM_LOINC, "code": "718-7"}]}, "valueQuantity": {"value": 13.2, "code": "g/dL"}}
    obs = _file(root, "o", "data/Observation.ndjson", json.dumps(line) + "\n", "application/jsonlines")
    doc = _doc(distribution=[obs], recordSet=[_rs("o",
        _field("o", "loinc", file="o", column="code", transform={"jsonPath": "coding[0].code"}),
        _field("o", "value", "sc:Float", file="o", column="valueQuantity", transform={"jsonPath": "value"}))])  # fmt: skip
    row = _records(root, doc, "o")[0]
    ok = _text(row["loinc"]) == "718-7" and row["value"] == 13.2
    return ("workaround" if ok else "gap"), f"{row}. Works with encodingFormat application/jsonlines + column + jsonPath transform; there is no FHIR encoding format (open PR #883)"


@probe("P12", "fhir", "Repeating FHIR elements (0..*): select one element or all", "convenience",
       'identifier[0].value gives the first identifier; identifier[*].value gives all of them')  # fmt: skip
def _p12(root):
    pat = _file(root, "p", "data/Patient.ndjson", '{"id":"P1","identifier":[{"value":"A"},{"value":"B"}]}\n', "application/jsonlines")
    got = {}
    for label, transform, extra in (("$[0].value", "$[0].value", {}), ("$[*].value", "$[*].value", {}), ("value + isArray", "value", {"isArray": True, "arrayShape": "-1"})):
        doc = _doc(distribution=[pat], recordSet=[_rs("p", _field("p", "ids", file="p", column="identifier", transform={"jsonPath": transform}, **extra))])
        try:
            value = _records(root, doc, "p")[0]["ids"]
            got[label] = [_text(v) for v in value] if isinstance(value, list) else _text(value)
        except Exception as e:  # noqa: BLE001
            got[label] = _error(e)
    first_ok = got["$[0].value"] == "A"
    return ("supported" if first_ok else "workaround"), f"{got}. The jsonPath transform is applied to each array element separately, so index selection on the array is impossible; only all elements can be read"


@probe("P13", "fhir", "Unnest a FHIR array into one record per element", "convenience",
       "one record per ImagingStudy.series[*].instance[*] with the study id repeated")  # fmt: skip
def _p13(root):
    study = {"id": "s1", "series": [{"uid": "1.2", "instance": [{"uid": "1.2.1"}, {"uid": "1.2.2"}]}]}
    f = _file(root, "s", "data/ImagingStudy.ndjson", json.dumps(study) + "\n", "application/jsonlines")
    doc = _doc(distribution=[f], recordSet=[_rs("i", _field("i", "study", file="s", column="id"),
        _field("i", "instance_uid", file="s", column="series", transform={"jsonPath": "instance[*].uid"}, isArray=True, arrayShape="-1"))])  # fmt: skip
    rows = _records(root, doc, "i")
    return ("gap" if len(rows) == 1 else "supported"), f"{len(rows)} record(s): {rows}. No explode/unnest operation; nested arrays stay inside one record"


# --------------------------------------------------------------------------------------
# DICOM / imaging
# --------------------------------------------------------------------------------------
def _dicom_set(root: pathlib.Path, n: int = 2) -> Json:
    from croissant_ehds import synth

    synth.generate(root / "gen", n_patients=1, slices=n, image_size=8)
    target = root / "data" / "dicom"
    target.mkdir(parents=True, exist_ok=True)
    for p in (root / "gen" / "dicom").rglob("*.dcm"):
        (target / p.name).write_bytes(p.read_bytes())
    return {"@type": "cr:FileSet", "@id": "dcm", "name": "dcm", "encodingFormat": "image/dicom", "includes": "data/dicom/*.dcm"}


@probe("P14", "imaging", "DICOM pixel data as a typed array", "critical",
       "pixels of each instance load as an int16 array with a declared shape")  # fmt: skip
def _p14(root):
    doc = _doc(distribution=[_dicom_set(root)])
    results = {}
    for label, field in {
        "sc:ImageObject": _field("r", "px", "sc:ImageObject", file_set="dcm", file_property="content"),
        "cr:Int16 + arrayShape": _field("r", "px", "cr:Int16", file_set="dcm", file_property="content", isArray=True, arrayShape="8,8"),
    }.items():
        doc["recordSet"] = [_rs("r", field)]
        try:
            px = _records(root, doc, "r")[0]["px"]
            results[label] = f"{type(px).__name__}[{len(px)}][{len(px[0])}] of {type(px[0][0]).__name__}"
        except Exception as e:  # noqa: BLE001
            results[label] = _error(e)
    ok = "int16" in results["cr:Int16 + arrayShape"]
    return ("workaround" if ok else "gap"), f"{results}. Stored values only: RescaleSlope/Intercept are not applied, and sc:ImageObject (the natural type) fails"


@probe("P15", "imaging", "DICOM header attributes as fields", "critical",
       "Modality, PatientID, SeriesInstanceUID, PixelSpacing extracted from the DICOM header")  # fmt: skip
def _p15(root):
    doc = _doc(distribution=[_dicom_set(root)], recordSet=[_rs("r", _field("r", "modality", file_set="dcm", column="Modality"))])
    try:
        rows = _records(root, doc, "r")
        return "supported", f"{rows[0]}"
    except Exception as e:  # noqa: BLE001
        return "gap", f"{_error(e)}. The DICOM reader returns only pixel content; attributes need a sidecar table or folder-path regexes"


@probe("P16", "imaging", "Instance-level imaging records linked to the patient", "critical",
       "patient id and study id derived from the file path and usable as keys")  # fmt: skip
def _p16(root):
    doc = _doc(distribution=[_dicom_set(root)], recordSet=[_rs("r",
        _field("r", "file", file_set="dcm", file_property="filename"),
        _field("r", "n", "sc:Integer", file_set="dcm", file_property="filename", transform={"regex": "^0*([0-9]+)\\.dcm$"}))])  # fmt: skip
    rows = _records(root, doc, "r")
    ok = [r["n"] for r in rows] == [1, 2]
    return ("workaround" if ok else "gap"), f"{rows}. Works through fileProperty + regex on the folder layout, not through DICOM attributes"


# --------------------------------------------------------------------------------------
# Omics
# --------------------------------------------------------------------------------------
@probe("P17", "omics", "VCF variant files", "critical", "VCF 4.x records load (CHROM, POS, REF, ALT, genotypes)")
def _p17(root):
    vcf = "##fileformat=VCFv4.2\n##reference=GRCh38\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\nchr7\t55191822\t.\tT\tG\t.\tPASS\t.\n"
    f = _file(root, "v", "data/s.vcf", vcf, "text/tab-separated-values")
    doc = _doc(distribution=[f], recordSet=[_rs("v", _field("v", "pos", "sc:Integer", file="v", column="POS"))])
    try:
        rows = _records(root, doc, "v")
        return "supported", f"{rows}"
    except Exception as e:  # noqa: BLE001
        return "gap", f"as TSV: {_error(e)}. No VCF (or BAM/CRAM, FASTQ, h5ad, mzML) reader; omics needs a tabular export"


@probe("P18", "omics", "Long-format omics matrix as a table", "critical", "gene x specimen TPM values load from TSV")
def _p18(root):
    f = _file(root, "e", "data/e.tsv", "specimen\tgene\ttpm\nS1\tEGFR\t12.5\nS1\tKRAS\t3.1\n", "text/tab-separated-values")
    doc = _doc(distribution=[f], recordSet=[_rs("e", _field("e", "gene", file="e", column="gene"), _field("e", "tpm", "sc:Float", file="e", column="tpm"))])
    rows = _records(root, doc, "e")
    return ("supported" if len(rows) == 2 else "gap"), f"{rows}"


# --------------------------------------------------------------------------------------
# Semantics and ML
# --------------------------------------------------------------------------------------
@probe("P19", "semantics", "Field-level code system, unit and FHIR mapping", "convenience",
       "inDefinedTermSet, unitCode and equivalentProperty on a Field round-trip")  # fmt: skip
def _p19(root):
    f = _file(root, "f", "data/a.csv", "v\n1\n", "text/csv")
    fld = _field("r", "v", ["sc:Float", "http://loinc.org/rdf/718-7"], file="f", column="v") | {
        "inDefinedTermSet": {"@id": vocab.SYSTEM_LOINC}, "unitCode": "ucum:g/dL", "equivalentProperty": f"{vocab.FHIR}Quantity.value"}
    out = _load(root, _doc(distribution=[f], recordSet=[_rs("r", fld)])).metadata.to_json()["recordSet"][0]["field"][0]
    kept = [k for k in ("inDefinedTermSet", "unitCode", "equivalentProperty") if k in out]
    return ("workaround" if len(kept) == 3 else "gap"), f"preserved: {kept}. Kept as schema.org properties, but no Croissant semantics: loaders ignore units and code systems"


@probe("P20", "ml", "Split RecordSet as in the spec example", "convenience",
       'the cr:Split example of the 1.1 spec (field typed only "cr:Split") validates')  # fmt: skip
def _p20(root):
    import mlcroissant as mlc

    splits = _rs("splits", {"@type": "cr:Field", "@id": "splits/name", "name": "name", "dataType": "sc:Text"},
                 {"@type": "cr:Field", "@id": "splits/url", "name": "url", "dataType": "cr:Split"}, dataType="cr:Split", key={"@id": "splits/name"},
                 data=[{"splits/name": "train", "splits/url": "cr:TrainingSplit"}])  # fmt: skip
    try:
        _load(root, _doc(recordSet=[splits]))
        return "supported", "validates"
    except mlc.ValidationError as e:
        return "workaround", f"{str(e).split('] ')[-1].splitlines()[0][:110]}; adding sc:URL to the field works"


@probe("P21", "ml", "Patient-level split constraint", "critical",
       "the metadata can state that all records of one subject belong to the same split, and a loader enforces it")  # fmt: skip
def _p21(root):
    return "gap", "Croissant assigns splits per record; there is no subject concept. croissant_ehds.profile.split_leakage checks it on the data, by convention (fields typed sc:Patient)"


@probe("P22", "integrity", "Checksums verified for local files", "critical", "a wrong sha256 stops loading")
def _p22(root):
    f = _file(root, "f", "data/a.csv", "a\n1\n", "text/csv") | {"sha256": "0" * 64}
    try:
        _records(root, _doc(distribution=[f], recordSet=[_rs("r", _field("r", "a", "sc:Integer", file="f", column="a"))]), "r")
        return "gap", "loaded despite a wrong checksum"
    except Exception as e:  # noqa: BLE001
        message = str(e.__cause__ or e)
        return ("supported", "loading stops: hash of the file is not identical with the reference") if "Hash" in message else ("gap", _error(e))


@probe("P23", "governance", "Data use conditions (DUO via ODRL in usageInfo)", "critical",
       "an ODRL offer with a DUO purpose constraint is preserved")  # fmt: skip
def _p23(root):
    policy = {"@type": "odrl:Offer", "@id": "https://example.org/probe/policy", "odrl:permission": {"@type": "odrl:Permission", "odrl:action": {"@id": "odrl:use"},
              "odrl:constraint": {"odrl:leftOperand": {"@id": "odrl:purpose"}, "odrl:operator": {"@id": "odrl:isA"}, "odrl:rightOperand": {"@id": "http://purl.obolibrary.org/obo/DUO_0000006"}}}}  # fmt: skip
    out = _load(root, _doc(usageInfo=policy)).metadata.to_json()["usageInfo"]
    ok = "DUO_0000006" in json.dumps(out)
    return ("supported" if ok else "gap"), "preserved (metadata only; mlcroissant does not evaluate policies)" if ok else f"{out}"


def run(selected: list[str] | None = None) -> list[Result]:
    """Runs the probes (all, or the given ids) and returns their results."""
    results = []
    for probe_id, area, title, priority, expected, fn in _PROBES:
        if selected and probe_id not in selected:
            continue
        with tempfile.TemporaryDirectory(prefix=f"croissant-ehds-{probe_id}-") as tmp:
            try:
                status, observed = fn(pathlib.Path(tmp))
            except Exception as e:  # noqa: BLE001
                status, observed = "error", f"probe crashed: {_error(e)} {traceback.format_exc(limit=-1).splitlines()[-2].strip()[:120]}"
        results.append(Result(probe_id, area, title, priority, status, expected, observed))
    return results


def to_markdown(results: list[Result]) -> str:
    """Results as a Markdown table."""
    lines = ["| Id | Area | Probe | Status | Priority if gap | Observed |", "|---|---|---|---|---|---|"]
    for r in results:
        observed = r.observed.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r.id} | {r.area} | {r.title} | **{r.status}** | {r.priority if r.status != 'supported' else ''} | {observed} |")
    return "\n".join(lines) + "\n"
