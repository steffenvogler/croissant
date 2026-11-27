# EHDS readiness: EHDS minimal example

Access level: `NON_PUBLIC`. Result: **ready**.

| Section | Pass | Warn | Fail |
|---|---|---|---|
| croissant | 2 | 0 | 0 |
| catalogue | 3 | 2 | 0 |
| governance | 4 | 2 | 0 |
| quality | 2 | 6 | 0 |
| ml | 4 | 2 | 0 |

Mandatory HealthDCAT-AP dataset properties by origin: 5 core Croissant, 2 derived from RecordSets, 8 external-vocabulary extension, 0 missing.

| | Section | Check | Detail |
|---|---|---|---|
| ok | croissant | Valid Croissant 1.1 |  |
| ok | croissant | No mlcroissant warnings |  |
| ok | catalogue | Access rights declared (public, restricted or non-public) | NON_PUBLIC |
| ok | catalogue | HealthDCAT-AP Release 8 mandatory constraints (NON_PUBLIC) | 0 violations; 4 vocabulary-membership checks need the EU code lists |
| warn | catalogue | HealthDCAT-AP recommended properties | missing: dcat:temporalResolution, dct:accrualPeriodicity, dct:conformsTo, dct:isReferencedBy, dct:relation, dct:source, dct:temporal, dpv:hasPersonalData, dqv:hasQualityAnnotation, foaf:page, geodcatap:custodian, healthdcatap:analytics, healthdcatap:hasCodeValues, healthdcatap:hasCodingSystem, healthdcatap:healthTheme, healthdcatap:maxTypicalAge, healthdcatap:minTypicalAge, healthdcatap:numberOfRecords, healthdcatap:numberOfUniqueIndividuals, healthdcatap:populationCoverage, healthdcatap:retentionPeriod |
| ok | catalogue | Controlled values are in the EU code lists (snapshot) |  |
| warn | catalogue | Health data standards declared (FHIR, DICOM, OMOP, ...) |  |
| ok | governance | Machine-readable usage policy (usageInfo, ODRL) |  |
| ok | governance | Purpose of processing (dpv:hasPurpose; EHDS Art. 53) |  |
| ok | governance | Legal basis (dpv:hasLegalBasis) |  |
| warn | governance | Personal data categories (dpv:hasPersonalData) | expected for non-public datasets |
| ok | governance | Statement on personal and sensitive information (rai:personalSensitiveInformation) |  |
| warn | governance | Retention period (healthdcatap:retentionPeriod) |  |
| ok | quality | Every field is documented (data dictionary) | 4/4 fields described |
| warn | quality | Size: records and unique individuals |  |
| warn | quality | Population coverage and age range |  |
| warn | quality | Temporal coverage |  |
| warn | quality | Geographical coverage |  |
| warn | quality | Known limitations and biases (rai:dataLimitations, rai:dataBiases) |  |
| warn | quality | Quality label or certificate (dqv:hasQualityAnnotation) |  |
| ok | quality | Provenance (dct:provenance or rai:dataCollection) |  |
| ok | ml | Every RecordSet has a subject key (field typed sc:Patient) | 1/1 record sets |
| ok | ml | Every RecordSet declares a key |  |
| warn | ml | Patient-level split assignment (sc:Patient -> cr:Split) | no RecordSet maps patients to a cr:Split |
| ok | ml | Coded fields name their code system (inDefinedTermSet) | 1 fields |
| ok | ml | Every FileObject has a checksum |  |
| warn | ml | Every distribution names the standard it follows | without: patients-sample |
