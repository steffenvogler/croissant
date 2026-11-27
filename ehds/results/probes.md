Probes run against mlcroissant from upstream `mlcommons/croissant` main at 5be1998 (2026-11-16).
On mlcroissant 1.1.0 as of 010a6f4 (2026-06-01), P08 is a **gap** as well: text-key joins return nulls; fixed upstream since.

| Id | Area | Probe | Status | Priority if gap | Observed |
|---|---|---|---|---|---|
| P01 | catalogue | External-vocabulary properties survive load and to_json() | **supported** |  | 6/6 properties preserved |
| P02 | catalogue | Typed literals in extension properties keep their datatype | **gap** | convenience | written back as '2026-01-01': datatype dropped; the HealthDCAT-AP export has to restore xsd:date |
| P03 | catalogue | Extension properties may reference the dataset node | **gap** | convenience | KeyError: 'https://schema.org/version' (reference cycle in JSON-LD expansion); target omitted, export adds it |
| P04 | catalogue | Multilingual name and description | **supported** |  | description={'de': 'Synthetische Kohorte', 'en': 'Synthetic cohort', 'fr': 'Cohorte synthétique'} |
| P05 | catalogue | Catalogue-only description (no distribution) | **supported** |  | errors=0, warnings=0 |
| P06 | access | FileObject for a file inside a secure processing environment | **workaround** | critical | no checksum: At least one of these properties should be defined: ['md5', 'sha256'].; no contentUrl: Property "https://schema.org/contentUrl" is mandatory, but does not ex; no checksum, isLiveDataset: ok. isLiveDataset misstates the dataset. |
| P07 | linkage | Identifiers with leading zeros keep their value | **gap** | critical | read back as {'csv': '42', 'jsonl': '42'}: the reader infers numbers before the sc:Text cast |
| P08 | linkage | Join on a text key (foreign key between RecordSets) | **supported** |  | sex=['female', 'male'] |
| P09 | linkage | Join on an integer key | **supported** |  | src=['P1', 'P2'] |
| P10 | linkage | Join on a key derived by a transform (FHIR Reference -> id) | **gap** | critical | extraction alone: ['P1', 'P2']; with references + joined field: [(None, 'female'), (None, 'male')]. Adding the reference also nulls the extracted key; cross-resource FHIR joins are not possible |
| P11 | fhir | FHIR NDJSON (Bulk Data export) with nested elements | **workaround** | critical | {'loinc': b'718-7', 'value': 13.2}. Works with encodingFormat application/jsonlines + column + jsonPath transform; there is no FHIR encoding format (open PR #883) |
| P12 | fhir | Repeating FHIR elements (0..*): select one element or all | **workaround** | convenience | {'$[0].value': 'GenerationError: An error occurred during the streaming generation of the dataset, more specifically during the operation ReadFields(p)', '$[*].value': ['A', 'B'], 'value + isArray': ['A', 'B']}. The jsonPath transform is applied to each array element separately, so index selection on the array is impossible; only all elements can be read |
| P13 | fhir | Unnest a FHIR array into one record per element | **gap** | convenience | 1 record(s): [{'study': b's1', 'instance_uid': [b'1.2.1']}]. No explode/unnest operation; nested arrays stay inside one record |
| P14 | imaging | DICOM pixel data as a typed array | **workaround** | critical | {'sc:ImageObject': 'GenerationError: An error occurred during the streaming generation of the dataset, more specifically during the operation ReadFields(r)', 'cr:Int16 + arrayShape': 'list[8][8] of int16'}. Stored values only: RescaleSlope/Intercept are not applied, and sc:ImageObject (the natural type) fails |
| P15 | imaging | DICOM header attributes as fields | **gap** | critical | GenerationError: An error occurred during the streaming generation of the dataset, more specifically during the operation ReadFields(r). The DICOM reader returns only pixel content; attributes need a sidecar table or folder-path regexes |
| P16 | imaging | Instance-level imaging records linked to the patient | **workaround** | critical | [{'file': b'0001.dcm', 'n': 1}, {'file': b'0002.dcm', 'n': 2}]. Works through fileProperty + regex on the folder layout, not through DICOM attributes |
| P17 | omics | VCF variant files | **gap** | critical | as TSV: ParserError: Error tokenizing data. C error: Expected 1 fields in line 3, saw 8. No VCF (or BAM/CRAM, FASTQ, h5ad, mzML) reader; omics needs a tabular export |
| P18 | omics | Long-format omics matrix as a table | **supported** |  | [{'gene': b'EGFR', 'tpm': 12.5}, {'gene': b'KRAS', 'tpm': 3.1}] |
| P19 | semantics | Field-level code system, unit and FHIR mapping | **workaround** | convenience | preserved: ['inDefinedTermSet', 'unitCode', 'equivalentProperty']. Kept as schema.org properties, but no Croissant semantics: loaders ignore units and code systems |
| P20 | ml | Split RecordSet as in the spec example | **workaround** | convenience | The field does not specify a valid http://mlcommons.org/croissant/dataType, neither does any of its predecesso; adding sc:URL to the field works |
| P21 | ml | Patient-level split constraint | **gap** | critical | Croissant assigns splits per record; there is no subject concept. croissant_ehds.profile.split_leakage checks it on the data, by convention (fields typed sc:Patient) |
| P22 | integrity | Checksums verified for local files | **supported** |  | loading stops: hash of the file is not identical with the reference |
| P23 | governance | Data use conditions (DUO via ODRL in usageInfo) | **supported** |  | preserved (metadata only; mlcroissant does not evaluate policies) |

