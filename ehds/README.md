# croissant-ehds: Croissant for the European Health Data Space

This is an experimental EHDS profile of [Croissant](../docs/croissant-spec-1.1.md), written as input for the
[BioCroissant](https://github.com/mlcommons/BioCroissant) sub-group. The folder contains:

- synthetic multimodal health data: HL7 FHIR R4, DICOM, omics and OMOP CDM, all linked by a patient key;
- EHDS-flavoured Croissant files: a minimal one and a multimodal cohort;
- an export to HealthDCAT-AP Release 8, validated against the official SHACL shapes;
- a readiness scorecard, executable fit-gap probes and benchmarks.

**Start with [FIT_GAP.md](FIT_GAP.md).** It lists what works, what is missing (critical, convenience,
nice-to-have), and how Croissant could serve as the input layer for multimodal medical models.

## Quick start

```bash
cd ehds
pip install -e ".[dev]"
pytest
python -m croissant_ehds examples examples                 # regenerate data, metadata, exports
python -m croissant_ehds check examples/cohort/metadata.json
python -m croissant_ehds export examples/cohort/metadata.json -o cohort.ttl
python -m croissant_ehds probes                             # fit-gap evidence
python -m croissant_ehds bench
```

Load the cohort like any Croissant dataset:

```python
import mlcroissant as mlc

ds = mlc.Dataset("examples/cohort/metadata.json")
for record in ds.records("fhir_observations"):
    print(record["fhir_observations/loinc_code"], record["fhir_observations/value"])
```

## Layout

| Path | Contents |
|---|---|
| `croissant_ehds/vocab.py` | Namespaces and EHDS controlled vocabularies (snapshot of 2026-11-27) |
| `croissant_ehds/synth.py` | Deterministic synthetic cohort generator, FHIR R4B validation |
| `croissant_ehds/build.py` | Builders for the EHDS-flavoured Croissant files |
| `croissant_ehds/healthdcat.py` | Croissant → HealthDCAT-AP export and SHACL validation |
| `croissant_ehds/profile.py` | Readiness scorecard and patient-level split leakage check |
| `croissant_ehds/probes.py` | Fit-gap probes (P01–P23) |
| `croissant_ehds/bench.py` | Benchmarks |
| `examples/minimal/`, `examples/cohort/` | Generated Croissant files, HealthDCAT-AP exports, scorecards, data |
| `shapes/` | Vendored SHACL shapes: HealthDCAT-AP Release 8 (CC BY 4.0, European Union) and DCAT-AP 3.0.1 |
| `results/` | Probe and benchmark results |

## Synthetic data notice

All data in `examples/` is synthetic: it is generated from seeded random numbers, and no real person, record or
image was used. The data is not clinically realistic. Organisations named in the metadata are fictional and use
`example.org`.
