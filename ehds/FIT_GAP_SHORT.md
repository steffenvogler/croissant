# Croissant for the EHDS: the one-minute version

Working draft for the BioCroissant sub-group, 2026-11-29. Full analysis: [FIT_GAP.md](FIT_GAP.md).

## Bottom line

**Croissant can already describe EHDS datasets, but cannot yet reliably load multimodal health data.**

## What works

- Adding 14 properties to a Croissant file produces a **HealthDCAT-AP Release 8** catalogue record that passes the Commission's official validation. Its variable dictionary comes from the same declarations that load the data, so the two cannot drift apart.
- Data-use conditions (DUO/ODRL), provenance and checksums are kept.
- Patient-level data from hospitals and insurers is personal and therefore non-public. Public and restricted data need fewer properties (8 mandatory instead of 12).

## What is missing

Of 23 behaviours tested on synthetic FHIR, DICOM, omics and OMOP data, 8 work, 7 need workarounds and 8 fail. Critical:

1. **Silent data errors.** IDs lose leading zeros; joins on FHIR references return empty values without an error.
2. **FHIR and DICOM.** No native FHIR format; DICOM header fields cannot be read.
3. **Omics.** No reader for VCF or other omics files.
4. **Access control.** Files reachable only after a data permit cannot be described honestly.
5. **Patients.** No way to keep all of a patient's records in one split.

## Value for data users and patients

Today one file lets users find, judge and reproducibly load data. Two small modules would add proof: **permit-linked lineage** (dataset → permit → extract → model) and **opt-out enforcement at load time** (EHDS Article 71).

## Next steps

1. Fix the silent data errors in `mlcroissant`, and merge FHIR support (PR #883).
2. Add DICOM header and omics readers.
3. Propose patient keys and access-controlled files for Croissant 1.2.
4. Publish an EHDS profile, with this code as reference implementation.
