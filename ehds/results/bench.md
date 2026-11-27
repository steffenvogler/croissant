Machine: macOS-14.7.2-arm64-arm-64bit, Python 3.12.8; mlcroissant 1.1.0; best of 3 runs.

| Patients | Records | Data | Croissant file | Build + validate | mlcroissant load of file | HealthDCAT-AP export | SHACL | Triples |
|---|---|---|---|---|---|---|---|---|
| 12 | 417 | 0.22 MB | 77 kB | 0.11 s | 0.09 s | 0.03 s | 0.10 s | 1233 |
| 120 | 4208 | 2.21 MB | 77 kB | 0.11 s | 0.09 s | 0.03 s | 0.10 s | 1233 |
| 600 | 21299 | 11.18 MB | 77 kB | 0.11 s | 0.09 s | 0.03 s | 0.10 s | 1233 |

Records per second, streamed with `Dataset.records()`:

| Patients | fhir_observations | fhir_conditions | omop_measurement | omics_expression | dicom_instances | pandas_observations_baseline |
|---|---|---|---|---|---|---|
| 12 | 8,840 (100) | 5,223 (24) | 18,732 (100) | 17,243 (60) | 527 (24) | 40,540 (100) |
| 120 | 11,367 (1030) | 11,867 (229) | 25,093 (1030) | 30,250 (600) | 533 (240) | 107,839 (1030) |
| 600 | 11,510 (5190) | 12,882 (1194) | 26,403 (5190) | 33,075 (3000) | 537 (1200) | 107,734 (5190) |

Record set contents: `fhir_observations` = FHIR NDJSON, nested jsonPath; `fhir_conditions` = FHIR NDJSON, nested jsonPath; `omop_measurement` = OMOP CSV; `omics_expression` = omics TSV; `dicom_instances` = DICOM pixels (int16); baseline = the `fhir_observations` fields extracted directly with pandas.

Median slowdown of Croissant streaming vs. pandas (FHIR Observations): 9.4x
