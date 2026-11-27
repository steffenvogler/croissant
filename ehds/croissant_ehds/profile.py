"""EHDS readiness scorecard for a Croissant file.

`check()` answers, for any Croissant JSON-LD: could a health data holder hand this
file to a health data access body, and could an ML engineer build on it?

Sections:
    croissant    the file is valid Croissant
    catalogue    the derived HealthDCAT-AP record passes the official shapes
                 (EHDS Article 77), controlled values are known
    governance   access conditions, purpose, legal basis, personal data categories
    quality      documentation and coverage elements of the data quality and utility
                 label (EHDS Article 78)
    ml           conventions that make multimodal patient data safe to train on:
                 subject keys, patient-level splits, code systems, checksums

Statuses: "pass", "warn" (recommended, missing) and "fail" (required, missing).
"""

from __future__ import annotations

import copy
import dataclasses
import json
import logging
import pathlib
from typing import Any

from croissant_ehds import healthdcat
from croissant_ehds import vocab

Json = dict[str, Any]
SECTIONS = ("croissant", "catalogue", "governance", "quality", "ml")


@dataclasses.dataclass(frozen=True)
class Check:
    """One line of the scorecard."""

    section: str
    id: str
    title: str
    status: str
    detail: str = ""


@dataclasses.dataclass(frozen=True)
class Scorecard:
    """All checks for one Croissant file."""

    name: str
    access_level: str
    checks: tuple[Check, ...]
    property_sources: dict[str, int]

    def counts(self, section: str | None = None) -> dict[str, int]:
        """Number of checks per status, optionally for one section."""
        selected = [c for c in self.checks if section in (None, c.section)]
        return {status: sum(c.status == status for c in selected) for status in ("pass", "warn", "fail")}

    @property
    def ok(self) -> bool:
        """True if no required element is missing."""
        return self.counts()["fail"] == 0

    def to_json(self) -> Json:
        """JSON-serialisable form."""
        return {
            "name": self.name, "access_level": self.access_level, "ok": self.ok,
            "summary": {section: self.counts(section) for section in SECTIONS},
            "healthdcat_mandatory_property_sources": self.property_sources,
            "checks": [dataclasses.asdict(c) for c in self.checks],
        }  # fmt: skip

    def to_markdown(self) -> str:
        """Human-readable report."""
        lines = [f"# EHDS readiness: {self.name}", "", f"Access level: `{self.access_level}`. Result: **{'ready' if self.ok else 'not ready'}**.", ""]
        lines += ["| Section | Pass | Warn | Fail |", "|---|---|---|---|"]
        lines += [f"| {s} | {c['pass']} | {c['warn']} | {c['fail']} |" for s in SECTIONS for c in [self.counts(s)]]
        sources = self.property_sources
        lines += ["", f"Mandatory HealthDCAT-AP dataset properties by origin: {sources.get('core', 0)} core Croissant, "
                  f"{sources.get('derived', 0)} derived from RecordSets, {sources.get('extension', 0)} external-vocabulary extension, "
                  f"{sources.get('missing', 0)} missing.", ""]  # fmt: skip
        lines += ["| | Section | Check | Detail |", "|---|---|---|---|"]
        mark = {"pass": "ok", "warn": "warn", "fail": "FAIL"}
        lines += [f"| {mark[c.status]} | {c.section} | {c.title} | {c.detail} |" for c in self.checks]
        return "\n".join(lines) + "\n"


def _as_list(value: Any) -> list:
    return [] if value is None else value if isinstance(value, list) else [value]


def _has_type(field: Json, data_type: str) -> bool:
    return data_type in [str(t) for t in _as_list(field.get("dataType"))]


def _is_split(record_set: Json) -> bool:
    return any(str(t).endswith("Split") for t in _as_list(record_set.get("dataType")))


def check(metadata: Json | str | pathlib.Path) -> Scorecard:
    """Builds the scorecard for a Croissant file (path or parsed JSON-LD)."""
    path = None
    if not isinstance(metadata, dict):
        path = pathlib.Path(metadata)
        metadata = json.loads(path.read_text(encoding="utf-8"))
    checks: list[Check] = []

    def add(section: str, check_id: str, title: str, ok: bool | None, detail: str = "", required: bool = True) -> None:
        status = "pass" if ok else ("fail" if required else "warn")
        checks.append(Check(section, check_id, title, status, detail))

    # ---- croissant ------------------------------------------------------------------
    import mlcroissant as mlc

    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        # A copy: mlcroissant adds `@base` to the @context of the dict it is given.
        issues = mlc.Dataset(jsonld=copy.deepcopy(metadata)).metadata.ctx.issues
        errors, warns = sorted(issues.errors), sorted(issues.warnings)
    except mlc.ValidationError as e:
        errors, warns = [str(e)], []
    finally:
        logging.disable(previous)
    add("croissant", "C1", "Valid Croissant 1.1", not errors, "; ".join(errors)[:300])
    add("croissant", "C2", "No mlcroissant warnings", not warns, "; ".join(w.split("] ")[-1] for w in warns)[:300], required=False)

    # ---- catalogue (Article 77, HealthDCAT-AP) -------------------------------------
    rights = str((metadata.get("dct:accessRights") or {}).get("@id", "")).rsplit("/", 1)[-1]
    access_level = rights if rights in vocab.ACCESS_RIGHTS else "NON_PUBLIC"
    add("catalogue", "K1", "Access rights declared (public, restricted or non-public)", rights in vocab.ACCESS_RIGHTS, rights or "dct:accessRights missing")
    sources: dict[str, int] = {}
    try:
        graph = healthdcat.to_healthdcat(metadata)
        report = healthdcat.validate(graph, access_level)
        paths = sorted({v.path for v in report.violations})
        add("catalogue", "K2", f"HealthDCAT-AP Release 8 mandatory constraints ({access_level})", report.conforms,
            ", ".join(paths) if paths else f"0 violations; {report.skipped_vocabulary_checks} vocabulary-membership checks need the EU code lists")  # fmt: skip
        missing = report.missing_recommended()
        add("catalogue", "K3", "HealthDCAT-AP recommended properties", not missing, f"missing: {', '.join(missing)}" if missing else "all present", required=False)
        violated = set(paths)
        for prop, (origin, _) in healthdcat.DATASET_PROPERTY_SOURCE.items():
            predicate = graph.namespace_manager.expand_curie(prop)
            present = (None, predicate, None) in graph and prop not in violated
            if _is_mandatory(prop, access_level):
                key = origin if present else "missing"
                sources[key] = sources.get(key, 0) + 1
    except ValueError as e:
        add("catalogue", "K2", "HealthDCAT-AP Release 8 mandatory constraints", False, str(e))
    unknown = []
    for prop, (prefix, allowed) in vocab.CONTROLLED.items():
        for value in _as_list(metadata.get(prop)):
            iri = value.get("@id", "") if isinstance(value, dict) else str(value)
            if not iri.startswith(prefix) or iri[len(prefix):] not in allowed:
                unknown.append(f"{prop}={iri}")
    standards = [c for c in _as_list(metadata.get("conformsTo")) if str(c).startswith(vocab.SANTE_NAL)]
    unknown += [f"conformsTo={c}" for c in standards if str(c).rsplit("/", 1)[-1] not in vocab.STANDARDS]
    add("catalogue", "K4", "Controlled values are in the EU code lists (snapshot)", not unknown, "; ".join(unknown))
    add("catalogue", "K5", "Health data standards declared (FHIR, DICOM, OMOP, ...)", bool(standards), ", ".join(str(c).rsplit("/", 1)[-1] for c in standards), required=False)

    # ---- governance -----------------------------------------------------------------
    personal = access_level == "NON_PUBLIC"
    add("governance", "G1", "Machine-readable usage policy (usageInfo, ODRL)", "odrl:permission" in json.dumps(metadata.get("usageInfo", "")), required=False)
    add("governance", "G2", "Purpose of processing (dpv:hasPurpose; EHDS Art. 53)", "dpv:hasPurpose" in metadata, required=False)
    add("governance", "G3", "Legal basis (dpv:hasLegalBasis)", "dpv:hasLegalBasis" in metadata, required=False)
    add("governance", "G4", "Personal data categories (dpv:hasPersonalData)", "dpv:hasPersonalData" in metadata, "expected for non-public datasets" if personal else "", required=False)
    add("governance", "G5", "Statement on personal and sensitive information (rai:personalSensitiveInformation)", "rai:personalSensitiveInformation" in metadata, required=False)
    add("governance", "G6", "Retention period (healthdcatap:retentionPeriod)", "healthdcatap:retentionPeriod" in metadata, required=False)

    # ---- quality (Article 78) -------------------------------------------------------
    record_sets = _as_list(metadata.get("recordSet"))
    fields = [(rs, f) for rs in record_sets for f in _as_list(rs.get("field"))]
    undocumented = [f.get("@id", "?") for _, f in fields if not f.get("description")]
    add("quality", "Q1", "Every field is documented (data dictionary)", not undocumented, f"{len(fields) - len(undocumented)}/{len(fields)} fields described" + (f"; missing: {', '.join(undocumented[:5])}" if undocumented else ""))
    add("quality", "Q2", "Size: records and unique individuals", {"healthdcatap:numberOfRecords", "healthdcatap:numberOfUniqueIndividuals"} <= metadata.keys(), required=False)
    add("quality", "Q3", "Population coverage and age range", {"healthdcatap:populationCoverage", "healthdcatap:minTypicalAge", "healthdcatap:maxTypicalAge"} <= metadata.keys(), required=False)
    add("quality", "Q4", "Temporal coverage", "temporalCoverage" in metadata or "dct:temporal" in metadata, required=False)
    add("quality", "Q5", "Geographical coverage", "spatialCoverage" in metadata or "dct:spatial" in metadata, required=False)
    add("quality", "Q6", "Known limitations and biases (rai:dataLimitations, rai:dataBiases)", {"rai:dataLimitations", "rai:dataBiases"} <= metadata.keys(), required=False)
    add("quality", "Q7", "Quality label or certificate (dqv:hasQualityAnnotation)", "dqv:hasQualityAnnotation" in metadata, required=False)
    add("quality", "Q8", "Provenance (dct:provenance or rai:dataCollection)", "dct:provenance" in metadata or "rai:dataCollection" in metadata)

    # ---- ml -------------------------------------------------------------------------
    data_sets = [rs for rs in record_sets if not _is_split(rs)]
    without_subject = [rs["@id"] for rs in data_sets if not any(_has_type(f, "sc:Patient") for f in _as_list(rs.get("field")))]
    add("ml", "M1", "Every RecordSet has a subject key (field typed sc:Patient)", not without_subject and bool(data_sets),
        f"{len(data_sets) - len(without_subject)}/{len(data_sets)} record sets" + (f"; without: {', '.join(without_subject)}" if without_subject else ""), required=False)  # fmt: skip
    keyless = [rs["@id"] for rs in data_sets if not rs.get("key")]
    add("ml", "M2", "Every RecordSet declares a key", not keyless and bool(data_sets), f"without key: {', '.join(keyless)}" if keyless else "", required=False)
    split_sets = {rs["@id"] for rs in record_sets if _is_split(rs)}
    assignment = _patient_split_fields(record_sets, split_sets)
    add("ml", "M3", "Patient-level split assignment (sc:Patient -> cr:Split)", bool(assignment), assignment[0][0] if assignment else "no RecordSet maps patients to a cr:Split", required=False)
    coded = sum("inDefinedTermSet" in f for _, f in fields)
    add("ml", "M4", "Coded fields name their code system (inDefinedTermSet)", coded > 0 or "healthdcatap:hasCodingSystem" not in metadata, f"{coded} fields", required=False)
    files = [r for r in _as_list(metadata.get("distribution")) if r.get("@type") == "cr:FileObject"]
    unhashed = [r["@id"] for r in files if not (r.get("sha256") or r.get("md5") or r.get("containedIn"))]
    add("ml", "M5", "Every FileObject has a checksum", not unhashed, ", ".join(unhashed), required=False)
    unstandardised = [r["@id"] for r in _as_list(metadata.get("distribution")) if "conformsTo" not in r and "dct:conformsTo" not in r]
    add("ml", "M6", "Every distribution names the standard it follows", not unstandardised, f"without: {', '.join(unstandardised)}" if unstandardised else "", required=False)
    if assignment and path is not None:  # needs the data, so only when given a file.
        leaks = split_leakage(path)
        add("ml", "M7", "No patient appears in more than one split (checked on the data)", not leaks["conflicting"] and not leaks["unassigned"],
            f"{leaks['patients']} patients; conflicting: {len(leaks['conflicting'])}; without split: {len(leaks['unassigned'])}")  # fmt: skip

    return Scorecard(str(metadata.get("name", "")), access_level, tuple(checks), sources)


def _is_mandatory(prop: str, access_level: str) -> bool:
    """Mandatory HealthDCAT-AP dataset properties per access level (Release 8 shapes)."""
    always = {
        "dct:title", "dct:description", "dct:identifier", "dcat:distribution", "dct:accessRights",
        "dcatap:applicableLegislation", "dcat:theme", "healthdcatap:hasStructuredData",
        "healthdcatap:hasVariables", "healthdcatap:hdab", "healthdcatap:healthCategory",
    }  # fmt: skip
    non_public = {"dcat:keyword", "dct:type", "dct:provenance", "dcat:contactPoint"}
    return prop in always or (access_level == "NON_PUBLIC" and prop in non_public)


def _patient_split_fields(record_sets: list[Json], split_sets: set[str]) -> list[tuple[str, str, str]]:
    """(record set, patient field, split field) triples that assign patients to splits."""
    found = []
    for rs in record_sets:
        patient = next((f["@id"] for f in _as_list(rs.get("field")) if _has_type(f, "sc:Patient")), None)
        split = next((f["@id"] for f in _as_list(rs.get("field"))
                      if str(((f.get("references") or {}).get("field") or {}).get("@id", "")).split("/")[0] in split_sets), None)  # fmt: skip
        if patient and split:
            found.append((rs["@id"], patient, split))
    return found


def split_leakage(metadata: Json | str | pathlib.Path) -> Json:
    """Loads the data and checks that splits are disjoint at patient level.

    Croissant assigns splits per record. For patient data that is not enough: two
    records of one patient in different splits leak information from training into
    evaluation. This check reads the patient -> split assignment and every field
    typed `sc:Patient`, and reports patients with more than one split and patients
    that occur in the data without a split.
    """
    import mlcroissant as mlc

    document = metadata if isinstance(metadata, dict) else json.loads(pathlib.Path(metadata).read_text(encoding="utf-8"))
    record_sets = _as_list(document.get("recordSet"))
    split_sets = {rs["@id"] for rs in record_sets if _is_split(rs)}
    assignment = _patient_split_fields(record_sets, split_sets)
    if not assignment:
        raise ValueError("No RecordSet maps a field typed sc:Patient to a cr:Split.")
    text = lambda v: v.decode() if isinstance(v, bytes) else str(v)  # noqa: E731
    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        dataset = mlc.Dataset(jsonld=copy.deepcopy(metadata) if isinstance(metadata, dict) else str(metadata))
        splits: dict[str, set[str]] = {}
        rs_id, patient_field, split_field = assignment[0]
        for record in dataset.records(record_set=rs_id):
            splits.setdefault(text(record[patient_field]), set()).add(text(record[split_field]))
        seen: set[str] = set()
        for rs in record_sets:
            patient = next((f["@id"] for f in _as_list(rs.get("field")) if _has_type(f, "sc:Patient") and _has_type(f, "sc:Text")), None)
            if patient and rs["@id"] != rs_id:
                seen.update(text(record[patient]) for record in dataset.records(record_set=rs["@id"]))
    finally:
        logging.disable(previous)
    return {
        "patients": len(splits),
        "conflicting": sorted(p for p, s in splits.items() if len(s) > 1),
        "unassigned": sorted(seen - splits.keys()),
    }
