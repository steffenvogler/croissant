"""Namespaces and controlled vocabularies used by the EHDS profile of Croissant.

Everything in this module was checked against the published sources on 2026-11-27:

- HealthDCAT-AP Release 8 (European Commission draft specification, 2026-05):
  https://data.health.europa.eu/healthdcat-ap/releases/release-8/
- DG SANTE named authority lists (NALs) under
  https://hdeu-dcat.data.health.europa.eu/resource/authority/
- EU Publications Office NALs under http://publications.europa.eu/resource/authority/

The code lists below are snapshots. `profile.py` uses them to flag values that are
not (or no longer) part of the corresponding list.
"""

from __future__ import annotations

CROISSANT_1_1 = "http://mlcommons.org/croissant/1.1"

# Regulation (EU) 2025/327 on the European Health Data Space.
EHDS_ELI = "http://data.europa.eu/eli/reg/2025/327/oj"

# Prefixes added to the standard Croissant @context. All IRIs end in "/" or "#", so
# they are valid JSON-LD 1.1 prefixes (an IRI ending in "_" such as OBO's `DUO_` is
# not, which is why DUO terms are written as full IRIs in this package).
PREFIXES: dict[str, str] = {
    "adms": "http://www.w3.org/ns/adms#",
    "csvw": "http://www.w3.org/ns/csvw#",
    "cv": "http://data.europa.eu/m8g/",
    "dcat": "http://www.w3.org/ns/dcat#",
    "dcatap": "http://data.europa.eu/r5r/",
    "dpv": "https://w3id.org/dpv#",
    "dpvpd": "https://w3id.org/dpv/dpv-pd#",
    "dqv": "http://www.w3.org/ns/dqv#",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "geodcatap": "http://data.europa.eu/930/",
    "healthdcatap": "http://healthdataportal.eu/ns/health#",
    "oa": "http://www.w3.org/ns/oa#",
    "odrl": "http://www.w3.org/ns/odrl/2/",
    "prov": "http://www.w3.org/ns/prov#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "spdx": "http://spdx.org/rdf/terms#",
    "vcard": "http://www.w3.org/2006/vcard/ns#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
}

EU_NAL = "http://publications.europa.eu/resource/authority/"
SANTE_NAL = "https://hdeu-dcat.data.health.europa.eu/resource/authority/"
IANA_MEDIA_TYPES = "https://www.iana.org/assignments/media-types/"

ACCESS_RIGHTS = ("PUBLIC", "RESTRICTED", "NON_PUBLIC")


def access_right(level: str) -> str:
    """IRI of an EU access-right concept (PUBLIC, RESTRICTED or NON_PUBLIC)."""
    if level not in ACCESS_RIGHTS:
        raise ValueError(f"access level must be one of {ACCESS_RIGHTS}, got {level!r}")
    return f"{EU_NAL}access-right/{level}"


# EHDS Article 51(1) categories of electronic health data for secondary use, as
# published in the Health Categories NAL (17 concepts).
HEALTH_CATEGORIES: dict[str, str] = {
    "EHRS": "Electronic health data from EHRs",
    "DIOH": "Data on factors impacting on health (socio-economic, environmental, behavioural)",
    "NRPE": "Aggregated data on healthcare needs, resources, provision, expenditure and financing",
    "RPDG": "Data on pathogens that impact human health",
    "HRAD": "Healthcare-related administrative data (dispensations, claims, reimbursements)",
    "HGPD": "Human genetic, epigenomic and genomic data",
    "HPML": "Other human molecular data (proteomic, transcriptomic, metabolomic, lipidomic, other omic)",
    "PGEH": "Personal electronic health data automatically generated through medical devices",
    "WELA": "Data from wellness applications",
    "IDHP": "Data on professional status, specialisation and institution of health professionals",
    "PHDR": "Data from population-based health data registries",
    "MRMR": "Data from medical registries and mortality registries",
    "EHCT": "Data from clinical trials, clinical studies, clinical investigations and performance studies",
    "EMRD": "Other health data from medical devices",
    "RMMD": "Data from registries for medicinal products and medical devices",
    "RQSH": "Data from research cohorts, questionnaires and surveys related to health",
    "EINS": "Health data from biobanks and associated databases",
}

# Technical Standard NAL (values for dct:conformsTo).
STANDARDS = frozenset(
    "API BEACON CDA CDISC-SDTM DICOM DOCUMENT-FORMAT ECRIN-CRMDR FAIRSHARING FHIR HL7"
    " HL7-CCOW IDMP IEEE-11073-20702 IHE-XDS.b INFORMATION-MODEL INSPIRE ISO-13606-1"
    " ISO-13940 MEDDRA MESSAGING-STANDARD MIABIS OMOP-CDM OPENEHR PHIRI"
    " TERMINOLOGY-ONTOLOGY-STANDARD".split()
)

# Coding System NAL (values for healthdcatap:hasCodingSystem).
CODING_SYSTEMS = frozenset(
    "ATC DICOM-CT EDQM EMA-SPOR EMDN GMDN HGNC HPO ICD-10 ICD-10-NAT ICD-11 ICD-9-CM"
    " ICD-O ICF ICHI ICPC-2 ICPC-3 LOINC MEDDRA MESH NCIT NPU OHDSI-VOCAB OPS ORDO"
    " ORPHACODE PROC-CODES-NAT RXNORM SNOMED-CT UCUM UMLS WHODRUG".split()
)

HEALTH_THEMES = frozenset(
    "ANTIMICROBIAL_CONTROL BLOOD_INFECTIONS CANCER_DISEASE CLIMATE_HEALTH"
    " EMERGENCY_SETTINGS ENTERIC_INFECTIONS ENVIRONMENTAL_HEALTH HEALTH_PRODUCTS"
    " HEALTH_SYSTEMS IMMUNIZATION_DISEASES INJURY_PREVENTION LIFECOURSE_HEALTH"
    " MENTAL_HEALTH NONCOMMUNICABLE_DISEASES NUTRITION_SECURITY REPRODUCTIVE_HEALTH"
    " RESPIRATORY_DISEASES SENSORY_HEALTH TROPICAL_DISEASES VECTOR_DISEASES".split()
)

# Controlled values, keyed by (property CURIE, NAL path) -> allowed local names.
CONTROLLED: dict[str, tuple[str, frozenset[str]]] = {
    "healthdcatap:healthCategory": (f"{SANTE_NAL}healthcategories/", frozenset(HEALTH_CATEGORIES)),
    "healthdcatap:healthTheme": (f"{SANTE_NAL}health-theme/", HEALTH_THEMES),
    "healthdcatap:hasCodingSystem": (f"{SANTE_NAL}coding-system/", CODING_SYSTEMS),
    "dct:accessRights": (f"{EU_NAL}access-right/", frozenset(ACCESS_RIGHTS)),
}


def sante(nal: str, code: str) -> dict[str, str]:
    """JSON-LD reference to a DG SANTE NAL concept, e.g. sante("standard", "FHIR")."""
    return {"@id": f"{SANTE_NAL}{nal}/{code}"}


def eu(nal: str, code: str) -> dict[str, str]:
    """JSON-LD reference to an EU Publications Office NAL concept."""
    return {"@id": f"{EU_NAL}{nal}/{code}"}


# Code system URIs as used in FHIR `Coding.system`.
SYSTEM_ICD10 = "http://hl7.org/fhir/sid/icd-10"
SYSTEM_SNOMED = "http://snomed.info/sct"
SYSTEM_LOINC = "http://loinc.org"
SYSTEM_UCUM = "http://unitsofmeasure.org"
SYSTEM_ATC = "http://www.whocc.no/atc"
SYSTEM_DCM = "http://dicom.nema.org/resources/ontology/DCM"
SYSTEM_HGNC = "http://www.genenames.org"

# R4 RDF predicates are `fhir:<Resource>.<element>`; used as `equivalentProperty`.
FHIR = "http://hl7.org/fhir/"

# Croissant media type -> (IANA media type, EU file-type code or None).
MEDIA_TYPES: dict[str, tuple[str, str | None]] = {
    "text/csv": ("text/csv", "CSV"),
    "text/tab-separated-values": ("text/tab-separated-values", "TSV"),
    "application/json": ("application/json", "JSON"),
    "application/jsonlines": ("application/json", "JSON"),
    "application/x-parquet": ("application/vnd.apache.parquet", "PARQUET"),
    "application/zip": ("application/zip", "ZIP"),
    # Croissant uses "image/dicom"; the IANA-registered type is "application/dicom".
    "image/dicom": ("application/dicom", None),
    "text/x-vcf": ("text/plain", "VCF"),
}

# ISO 639-1 -> EU language NAL code (ISO 639-3 based), for the languages most likely
# to appear in EHDS catalogues.
LANGUAGES: dict[str, str] = {
    "bg": "BUL", "cs": "CES", "da": "DAN", "de": "DEU", "el": "ELL", "en": "ENG",
    "es": "SPA", "et": "EST", "fi": "FIN", "fr": "FRA", "ga": "GLE", "hr": "HRV",
    "hu": "HUN", "it": "ITA", "lt": "LIT", "lv": "LAV", "mt": "MLT", "nl": "NLD",
    "pl": "POL", "pt": "POR", "ro": "RON", "sk": "SLK", "sl": "SLV", "sv": "SWE",
}  # fmt: skip
