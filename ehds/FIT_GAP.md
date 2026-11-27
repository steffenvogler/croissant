# Croissant for the European Health Data Space: fit-gap analysis

Status: working draft for the BioCroissant sub-group, 2026-11-27.
Evidence: the code in this folder. Every claim marked `Pnn` is a probe in
[`croissant_ehds/probes.py`](croissant_ehds/probes.py); results are in
[`results/probes.md`](results/probes.md).

## Summary

Croissant 1.1 can already **describe** an EHDS dataset. A Croissant file with
14 added properties (8 of them mandatory) produces a HealthDCAT-AP Release 8 record that passes
the Commission's own SHACL shapes for non-public data. Croissant also supplies
something a catalogue record does not have on its own: the variable dictionary
(`healthdcatap:hasVariables`) is derived from the same declarations that load the
data, so the catalogue cannot drift from the data.

Croissant cannot yet reliably **load** multimodal health data. We tested
23 behaviours against upstream `mlcroissant` (main, 5be1998). 8 work, 7 work only
through a workaround and 8 do not work. Five of the eight gaps are critical:

1. identifiers lose leading zeros;
2. joins on FHIR references return nulls without an error;
3. DICOM header attributes cannot be read;
4. there is no reader for omics files such as VCF;
5. there is no way to say that all records of one patient belong to the same split.

None of these needs a new data model. They are reader fixes, two or three small
spec additions, and a written profile.

## What was built and tested

| Piece | What it does |
|---|---|
| `synth.py` | Deterministic synthetic cohort: HL7 FHIR R4 NDJSON (8 resource types, validated against the R4B models), CT-like DICOM files consistent with the FHIR `ImagingStudy`, gene expression and somatic variants (TSV and VCF), the same cohort in OMOP CDM v5.4, and patient-level splits. FHIR resources carry the `HTEST` security label; DICOM sets `PatientIdentityRemoved`. |
| `build.py` | Writes EHDS-flavoured Croissant files (minimal and multimodal) and canonicalises them with `mlcroissant`. |
| `healthdcat.py` | Croissant → HealthDCAT-AP Release 8 (Turtle), including the CSVW variable dictionary. Validates against the vendored official shapes for the three access levels, plus DCAT-AP 3.0.1. |
| `profile.py` | EHDS readiness scorecard: Croissant validity, catalogue (Article 77), governance, quality (Article 78 elements), and ML checks, including a data-level check for patient leakage across splits. |
| `probes.py` | 23 executable fit-gap probes. |
| `bench.py` | Metadata, export and loading cost for 12 to 600 patients. |
| `examples/` | `minimal/` (one table, every mandatory property) and `cohort/` (18 RecordSets over FHIR, DICOM, omics and OMOP), each with its HealthDCAT-AP export and scorecard. |

Sources, checked on 2026-11-27:

- HealthDCAT-AP Release 8, European Commission draft specification of 2026-05:
  <https://data.health.europa.eu/healthdcat-ap/releases/release-8/>.
  The older `healthdcat-ap.github.io` site has been decommissioned.
- The DG SANTE controlled vocabularies (health categories under EHDS Article 51,
  standards, coding systems, health themes, health activities), resolved from
  `hdeu-dcat.data.health.europa.eu`.
- The Croissant 1.1 specification and the [BioCroissant repository](https://github.com/mlcommons/BioCroissant).
  BioCroissant is a structural skeleton so far; the OMOP converter is planned.

## Fit: what already works

**The catalogue record.** For a non-public dataset, HealthDCAT-AP Release 8
requires 15 dataset properties. They come from the Croissant file as follows:

| Origin | Count | Properties |
|---|---|---|
| Core Croissant / schema.org | 5 | title, description, identifier, keyword, distribution |
| Derived from RecordSets | 2 | `hasStructuredData`, `hasVariables` (CSVW tables and columns) |
| Added as external-vocabulary properties | 8 | `dct:accessRights`, `dcatap:applicableLegislation`, `dcat:theme`, `dct:type`, `dct:provenance`, `dcat:contactPoint`, `healthdcatap:hdab`, `healthdcatap:healthCategory` |

Croissant 1.1 explicitly allows external vocabularies, and `mlcroissant` keeps
them on the dataset, file, RecordSet and field levels (P01). The validator is
known to detect problems: the Commission's example passes it, and removing any
single mandatory property from our export produces a violation on that property
(tested).

**Governance metadata.** DUO data-use conditions inside an ODRL offer in
`usageInfo` (P23), DPV purpose, legal basis and personal-data categories, PROV
provenance, and RAI fields all round-trip. `mlcroissant` stores them; it does not
evaluate them.

**Integrity and scale of the metadata.** Checksums of local files are verified,
and a mismatch stops loading (P22). The Croissant file is 77 kB for 12 patients
and for 600 patients alike, because it describes structure, not records. Building
and validating it takes 0.1 s, the HealthDCAT-AP export 0.03 s and SHACL
validation 0.1 s.

**Tabular and semi-structured data.** OMOP CSV, omics in long format (P18),
integer-key joins (P09), multilingual descriptions (P04), and describing a
dataset before any file is shared (P05) all work.

## Gaps

Priorities: **critical** blocks a typical EHDS use or silently corrupts data;
**convenience** has a workaround that costs effort or invites mistakes;
**nice-to-have** extends reach. Each gap names where the fix belongs: the
specification, `mlcroissant`, or the EHDS profile as a convention.

### Critical

| # | Gap | Evidence | Fix belongs in | Proposal |
|---|---|---|---|---|
| C1 | **Identifiers with leading zeros are corrupted.** `"00042"` is read back as `"42"` from CSV and from JSON Lines, even when the field is `sc:Text`. Pseudonymous patient numbers become unlinkable or collide, without an error. | P07 | mlcroissant | Read columns that feed `sc:Text` fields as strings (`dtype=str`), and don't cast them afterwards. Add a regression dataset. |
| C2 | **Joins on derived keys return nulls.** Reducing a FHIR `subject.reference` (`"Patient/P1"`) to `P1` with jsonPath and regex works. Once `references` is added, both the key and the joined fields come back null. A pipeline then trains on missing values without noticing. | P10 (P08, text keys, is fixed upstream) | mlcroissant | Apply transforms to the key in the same way on both sides of the join. Raise an error, or at least warn, when a join matches nothing. |
| C3 | **No FHIR encoding format.** FHIR NDJSON loads only as generic `application/jsonlines` with jsonPath transforms per field. `$[0]` index selection on repeating elements fails (P12). One record per nested element, such as one per `ImagingStudy.series.instance`, is not possible (P13). | P11–P13 | spec + mlcroissant | Merge `application/fhir+ndjson` (open PR #883, about 99% done according to its thread). Document that jsonPath transforms run per array element. Add an unnest or explode operation for repeated fields. |
| C4 | **DICOM header attributes are unreadable.** The DICOM reader returns only pixel data. `Modality`, `PatientID`, `SeriesInstanceUID`, spacing and rescale cannot be fields, so the link from image to patient has to come from folder names or a sidecar table. `sc:ImageObject`, the natural type, fails (P14). Stored values are returned without RescaleSlope/Intercept. | P14–P16 | mlcroissant + spec | Expose DICOM keywords as columns (`extract: {column: "Modality"}`). Accept `sc:ImageObject`. Add an option to return rescaled values. In the spec, define how a series or volume is assembled from instances. |
| C5 | **No omics file formats.** VCF fails as TSV because of its `##` header lines; BAM/CRAM, FASTQ, AnnData (`.h5ad`) and mzML have no reader at all. Omics is part of EHDS Article 51 (categories HGPD and HPML). | P17 | mlcroissant (plugin) | A reader plugin mechanism keyed by `encodingFormat` (as with bioio for microscopy images), starting with VCF via `pysam` or `cyvcf2`. Until then, the profile requires a tabular export next to the native file. |
| C6 | **Files that are only reachable after a data permit.** A `FileObject` needs a public `contentUrl` and a checksum. For a file inside a secure processing environment, the only way to validate is `isLiveDataset: true`, which states something false about the dataset. | P06 | spec | A distribution type (or property) for access-controlled resources: no `contentUrl` and no checksum required, `dcat:accessURL` / `accessService` mandatory. Also a link from a synthetic sample to the real distribution it stands for (HealthDCAT-AP uses `adms:sample`). |
| C7 | **No subject concept.** Splits are assigned per record. Nothing in the metadata says that records belong to a patient, or that all records of a patient must be in the same split. Leakage across splits is the most common error in clinical ML. | P21 | spec | `cr:subjectKey` (or the convention used here: a field typed `sc:Patient`) and a split level (`cr:splitLevel: subject`) that loaders can enforce. The profile's `split_leakage` shows the check is cheap. |

### Convenience

| # | Gap | Evidence | Proposal |
|---|---|---|---|
| V1 | Units and code systems have no Croissant semantics. `unitCode`, `inDefinedTermSet` and `equivalentProperty` round-trip as schema.org properties, but loaders ignore them. | P19 | Specify these three for fields (UCUM, code system URI, FHIR or OMOP element). Today they are profile conventions. |
| V2 | Typed literals in extension properties lose their datatype (`xsd:date` becomes a plain string). | P02 | Keep the `@type` of value objects when writing JSON-LD back. |
| V3 | A property referring back to the dataset node (e.g. `odrl:target`) crashes JSON-LD expansion with a `KeyError`. Two nodes with the same `@id` (a FileObject and a RecordSet) also crash with a `KeyError` instead of a validation error. | P03 | Handle cycles; report duplicate `@id`s. |
| V4 | The `cr:Split` example in the 1.1 spec does not validate; the field needs an atomic type as well. | P20 | Fix the spec example or relax the check. |
| V5 | Streaming throughput. FHIR extraction runs at about 11,500 records/s, 9.4× slower than the same extraction in pandas. DICOM runs at about 540 instances/s for 32×32 images: the typed-array cast to nested Python lists halves throughput (493 vs 997 per s as `ndarray`), and even the `ndarray` path is 3.7× slower than pydicom alone. | `bench.py`, `results/bench.md` | Vectorise field extraction. Return numpy arrays for `isArray` fields. Matters for millions of FHIR resources or whole PACS archives. |
| V6 | Distributions have no standard property. `dct:conformsTo` on a FileObject works only as an extension. | profile check M6 | Allow `conformsTo` on FileObject and FileSet (FHIR, DICOM, OMOP CDM). |

### Nice-to-have

- **Quality and utility label (EHDS Article 78).** The scorecard checks the elements
  that can be expressed today (documentation, coverage, provenance, limitations,
  size). The label itself awaits the implementing act; once it exists, map it to
  DQV (`dqv:hasQualityAnnotation`).
- **Disclosure control.** Record k-anonymity, minimum cell counts and
  synthetic-data fidelity next to `rai:personalSensitiveInformation`.
- **Profiles and implementation guides.** Name the FHIR profiles a distribution
  follows (HL7 Europe, EEHRxF) and validate against them. This package validates
  against the base R4B specification only.
- **Tooling.** HealthDCAT-AP export in the Croissant editor, and Croissant import
  in the HealthData@EU Dataset Descriptions Assistant.
- **Consent.** Per-record consent or opt-out (EHDS Article 71) as a filterable
  field, using DPV terms.

## Proposal: an EHDS profile of Croissant

A profile is a set of conventions plus a checker, not a spec change. It can be
adopted now, and it collects the requirements for the next spec version. It has
three layers, all implemented in this folder:

1. **Dataset level.** Use the HealthDCAT-AP properties that schema.org cannot
   express, under their own namespaces. Mandatory for non-public data:
   `dct:accessRights`, `dcatap:applicableLegislation` (the EHDS regulation,
   `eli/reg/2025/327`), `dcat:theme`, `dct:type`, `dct:provenance`,
   `dcat:contactPoint`, `healthdcatap:hdab` and `healthdcatap:healthCategory`
   (Article 51 categories).
2. **Field level.**
   - Every RecordSet has a subject key, a field typed `sc:Patient`.
   - Coded fields name their code system (`inDefinedTermSet`).
   - Quantities carry a UCUM unit.
   - FHIR-derived fields point to their element (`equivalentProperty`).
3. **Distribution level.**
   - Every resource names its standard (`dct:conformsTo` with the DG SANTE
     Standard vocabulary).
   - Synthetic samples are declared as such (`adms:sample`).

`python -m croissant_ehds check metadata.json` tests all three layers. The
existing DICOM example in this repository (`datasets/1.1/zenodo-head-mri`) is
valid Croissant but fails the profile on 3 required checks: access rights,
the mandatory HealthDCAT-AP properties, and provenance. That is the intended outcome: the profile asks for things a health data access body needs.

## Positioning: Croissant as the input layer for multimodal medical models

A model conditioned on many patient-level modalities (EHR, imaging, omics,
wearables) needs one contract that says, for every training example, what it is
about, when it happened, what it means and whether it may be used. Croissant is
well placed to be that contract, because it already joins three things that are
usually separate:

| Need of a multimodal model | Croissant today | Missing |
|---|---|---|
| Align modalities on the same subject | Joins, keys (integer keys work; P09) | Subject concept (C7), reliable joins (C1, C2) |
| Align on time | `sc:Date`, `sc:DateTime`, timezone-aware values | An event-time role per RecordSet, so loaders can build patient timelines |
| Tensor contracts per modality | `isArray`, `arrayShape`, typed numeric arrays | DICOM attributes, spacing and units (C4, V1); volumes from series; omics readers (C5) |
| Meaning of conditioning variables | `equivalentProperty`, external `dataType`s | Specified code-system and unit semantics (V1) |
| Governance that travels with the data | `usageInfo` with DUO/ODRL, DPV, RAI fields, checksums | Access-controlled distributions (C6); policy per RecordSet |
| Discoverability in the EHDS | Lossless export to HealthDCAT-AP (this work) | Adoption in HealthData@EU tooling |
| Scale | Streaming, Beam, metadata independent of data size | Vectorised extraction (V5) |

Suggested order of work for the BioCroissant group:

1. **Reader fixes.** C1 and C2: small changes to `mlcroissant`, high impact.
2. **Merge FHIR support.** PR #883, plus unnesting (C3).
3. **DICOM attributes and omics plugins.** C4 and C5, building on the existing
   DICOM and bioio readers.
4. **Spec proposals for Croissant 1.2.** Subject key and split level (C7),
   access-controlled distributions (C6), field units and code systems (V1).
5. **The EHDS profile.** Publish it as a BioCroissant document, with this checker
   and the HealthDCAT-AP export as reference implementation.

## Limitations of this analysis

- **Synthetic data.** The data is clinically shallow by design; it tests metadata
  and loaders, not models.
- **FHIR validation.** FHIR resources are validated against the base R4B models,
  not against HL7 Europe or EEHRxF profiles.
- **Controlled vocabularies.** HealthDCAT-AP validation covers existence,
  cardinality, datatype and range. Membership of values in the EU code lists is
  checked against a snapshot of the DG SANTE lists, not by the official
  vocabulary shapes, which need the full lists loaded.
- **Benchmarks.** Single machine (Apple silicon, Python 3.12), small images;
  read them as relative numbers.
- **Data-generation activity.** The cohort's activity is declared as
  `MODELS_SIMULATIONS` from the Health Activity vocabulary. Whether a fully
  synthetic dataset should be catalogued at all is a policy question for HDABs.

## Reproduce

```bash
cd ehds
pip install -e ".[dev]"          # or: PYTHONPATH=. with mlcroissant, pyshacl, pydicom installed
pytest                            # 41 tests
python -m croissant_ehds examples examples
python -m croissant_ehds check examples/cohort/metadata.json
python -m croissant_ehds export examples/cohort/metadata.json -o cohort.ttl
python -m croissant_ehds probes
python -m croissant_ehds bench --sizes 12 120 600
```
