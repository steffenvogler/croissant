# EHDS readiness: EHDS synthetic multimodal cohort

Access level: `NON_PUBLIC`. Result: **ready**.

| Section | Pass | Warn | Fail |
|---|---|---|---|
| croissant | 2 | 0 | 0 |
| catalogue | 4 | 1 | 0 |
| governance | 6 | 0 | 0 |
| quality | 7 | 1 | 0 |
| ml | 6 | 1 | 0 |

Mandatory HealthDCAT-AP dataset properties by origin: 5 core Croissant, 2 derived from RecordSets, 8 external-vocabulary extension, 0 missing.

| | Section | Check | Detail |
|---|---|---|---|
| ok | croissant | Valid Croissant 1.1 |  |
| ok | croissant | No mlcroissant warnings |  |
| ok | catalogue | Access rights declared (public, restricted or non-public) | NON_PUBLIC |
| ok | catalogue | HealthDCAT-AP Release 8 mandatory constraints (NON_PUBLIC) | 0 violations; 23 vocabulary-membership checks need the EU code lists |
| warn | catalogue | HealthDCAT-AP recommended properties | missing: dcat:temporalResolution, dct:accrualPeriodicity, dct:isReferencedBy, dct:relation, dct:source, dqv:hasQualityAnnotation, foaf:page, geodcatap:custodian, healthdcatap:analytics, healthdcatap:hasCodeValues |
| ok | catalogue | Controlled values are in the EU code lists (snapshot) |  |
| ok | catalogue | Health data standards declared (FHIR, DICOM, OMOP, ...) | FHIR, DICOM, OMOP-CDM |
| ok | governance | Machine-readable usage policy (usageInfo, ODRL) |  |
| ok | governance | Purpose of processing (dpv:hasPurpose; EHDS Art. 53) |  |
| ok | governance | Legal basis (dpv:hasLegalBasis) |  |
| ok | governance | Personal data categories (dpv:hasPersonalData) | expected for non-public datasets |
| ok | governance | Statement on personal and sensitive information (rai:personalSensitiveInformation) |  |
| ok | governance | Retention period (healthdcatap:retentionPeriod) |  |
| ok | quality | Every field is documented (data dictionary) | 95/95 fields described |
| ok | quality | Size: records and unique individuals |  |
| ok | quality | Population coverage and age range |  |
| ok | quality | Temporal coverage |  |
| ok | quality | Geographical coverage |  |
| ok | quality | Known limitations and biases (rai:dataLimitations, rai:dataBiases) |  |
| warn | quality | Quality label or certificate (dqv:hasQualityAnnotation) |  |
| ok | quality | Provenance (dct:provenance or rai:dataCollection) |  |
| ok | ml | Every RecordSet has a subject key (field typed sc:Patient) | 16/16 record sets |
| ok | ml | Every RecordSet declares a key |  |
| ok | ml | Patient-level split assignment (sc:Patient -> cr:Split) | patient_splits |
| ok | ml | Coded fields name their code system (inDefinedTermSet) | 19 fields |
| ok | ml | Every FileObject has a checksum |  |
| warn | ml | Every distribution names the standard it follows | without: omics-expression, omics-variants, omics-variants-vcf, patient-splits |
| ok | ml | No patient appears in more than one split (checked on the data) | 12 patients; conflicting: 0; without split: 0 |
