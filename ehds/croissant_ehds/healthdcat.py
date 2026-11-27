"""Croissant -> HealthDCAT-AP, and validation against the official SHACL shapes.

One EHDS-flavoured Croissant file yields a HealthDCAT-AP dataset description for a
health data access body's catalogue (EHDS Article 77):

- schema.org properties are mapped to their DCAT counterparts;
- external-vocabulary properties (`dct:accessRights`, `healthdcatap:hdab`, ...) are
  copied as they are;
- every `cr:FileObject` / `cr:FileSet` becomes a `dcat:Distribution`;
- the RecordSets and Fields become the CSVW variable dictionary that HealthDCAT-AP
  Release 8 requires for structured datasets (`healthdcatap:hasVariables`).

The last point is where Croissant adds something a catalogue entry does not have by
itself: the variable dictionary is derived from the same declarations that load the
records, so it cannot drift from the data.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import pathlib
import re
from typing import Any

import rdflib
from rdflib import BNode
from rdflib import Literal
from rdflib import Namespace
from rdflib import URIRef
from rdflib.namespace import DCAT
from rdflib.namespace import DCTERMS as DCT
from rdflib.namespace import FOAF
from rdflib.namespace import RDF
from rdflib.namespace import RDFS
from rdflib.namespace import SH
from rdflib.namespace import XSD

from croissant_ehds import vocab

SDO = Namespace("https://schema.org/")
CR = Namespace("http://mlcommons.org/croissant/")
RAI = Namespace("http://mlcommons.org/croissant/RAI/")
NS = {prefix: Namespace(iri) for prefix, iri in vocab.PREFIXES.items()}
ADMS, CSVW, CV, DCATAP, DPV, DQV, HEALTH, OA, ODRL, SPDX = (
    NS[p] for p in ("adms", "csvw", "cv", "dcatap", "dpv", "dqv", "healthdcatap", "oa", "odrl", "spdx")
)  # fmt: skip
ELI = Namespace("http://data.europa.eu/eli/ontology#")

SHAPES_DIR = pathlib.Path(__file__).resolve().parent.parent / "shapes"
_ACCESS_LEVEL_FILE = {"NON_PUBLIC": "non-public", "RESTRICTED": "restricted", "PUBLIC": "public"}

# Croissant atomic data type -> CSVW built-in datatype label.
_CSVW_DATATYPE = {
    SDO.Text: "string", SDO.URL: "anyURI", SDO.Boolean: "boolean", SDO.Date: "date",
    SDO.DateTime: "dateTime", SDO.Time: "time", SDO.Integer: "integer", SDO.Float: "double",
    SDO.Number: "double", SDO.ImageObject: "base64Binary", SDO.AudioObject: "base64Binary",
    SDO.VideoObject: "base64Binary",
    **{CR[t]: "integer" for t in ("Int8", "Int16", "Int32", "Int64", "UInt8", "UInt16", "UInt32", "UInt64")},
    **{CR[t]: "double" for t in ("Float16", "Float32", "Float64")},
}  # fmt: skip

# Class of the resources a property points to. The range shapes check these; the
# official HealthDCAT-AP example declares them the same way. Concepts from the
# controlled vocabularies are deliberately not typed here: their class and labels
# come from the code lists, which a catalogue validator imports.
_RANGE_CLASS = {
    DCT.accessRights: DCT.RightsStatement, DCATAP.applicableLegislation: ELI.LegalResource,
    DCT.language: DCT.LinguisticSystem, DCT.spatial: DCT.Location, DCT.format: DCT.MediaTypeOrExtent,
    DCAT.mediaType: DCT.MediaType, DCT.conformsTo: DCT.Standard, HEALTH.hasCodingSystem: DCT.Standard,
    DPV.hasPersonalData: DPV.PersonalData, DCT.license: DCT.LicenseDocument, DCAT.landingPage: FOAF.Document,
}  # fmt: skip

# JSON numbers become xsd:integer; HealthDCAT-AP requires xsd:nonNegativeInteger here.
_NON_NEGATIVE_INTEGER = (HEALTH.numberOfRecords, HEALTH.numberOfUniqueIndividuals, HEALTH.minTypicalAge, HEALTH.maxTypicalAge)

# How each HealthDCAT-AP dataset property is obtained from a Croissant file.
# "core": a property Croissant already defines; "derived": computed by this module
# from core Croissant declarations; "extension": external-vocabulary property.
DATASET_PROPERTY_SOURCE: dict[str, tuple[str, str]] = {
    "dct:title": ("core", "name"),
    "dct:description": ("core", "description"),
    "dct:identifier": ("core", "identifier (schema.org)"),
    "dcat:keyword": ("core", "keywords"),
    "dcat:distribution": ("core", "distribution"),
    "dcat:landingPage": ("core", "url"),
    "dct:issued": ("core", "datePublished"),
    "dct:modified": ("core", "dateModified"),
    "dcat:version": ("core", "version"),
    "dct:language": ("core", "inLanguage"),
    "dct:publisher": ("core", "publisher"),
    "dct:creator": ("core", "creator"),
    "dct:temporal": ("core", "temporalCoverage (schema.org)"),
    "healthdcatap:hasStructuredData": ("derived", "presence of recordSet"),
    "healthdcatap:hasVariables": ("derived", "recordSet / field"),
    "dct:conformsTo": ("extension", "conformsTo (non-Croissant values)"),
    "dct:accessRights": ("extension", ""),
    "dcatap:applicableLegislation": ("extension", ""),
    "dcat:theme": ("extension", ""),
    "dct:type": ("extension", ""),
    "dct:provenance": ("extension", ""),
    "dcat:contactPoint": ("extension", ""),
    "healthdcatap:hdab": ("extension", ""),
    "healthdcatap:healthCategory": ("extension", ""),
}


def dataset_iri(metadata: dict[str, Any]) -> str:
    """IRI of the dataset: `identifier` if it is an IRI, else `url`."""
    for key in ("identifier", "url"):
        value = metadata.get(key)
        if isinstance(value, str) and re.match(r"^https?://\S+$", value):
            return value.rstrip("/")
    raise ValueError("The dataset needs an http(s) `identifier` or `url` to be catalogued.")


def _copy(source: rdflib.Graph, target: rdflib.Graph, node: Any, seen: set | None = None) -> None:
    """Copies the description of `node` (blank-node closure) from source to target."""
    seen = set() if seen is None else seen
    if isinstance(node, Literal) or node in seen:
        return
    seen.add(node)
    for p, o in source.predicate_objects(node):
        target.add((node, p, o))
        if isinstance(o, BNode) or (isinstance(o, URIRef) and (o, None, None) in source):
            _copy(source, target, o, seen)


def _date(value: Any) -> Literal:
    text = str(value)
    return Literal(text, datatype=XSD.dateTime if "T" in text else XSD.date)


def _agent(source: rdflib.Graph, target: rdflib.Graph, node: Any) -> Any:
    """schema.org Organization/Person -> foaf:Agent with a Core Vocabulary contact point."""
    agent = BNode()
    target.add((agent, RDF.type, FOAF.Agent))
    if isinstance(node, Literal):
        target.add((agent, FOAF.name, node))
        return agent
    for name in source.objects(node, SDO.name):
        target.add((agent, FOAF.name, name))
    url, email = source.value(node, SDO.url), source.value(node, SDO.email)
    if url is not None or email is not None:
        contact = BNode()
        target.add((agent, CV.contactPoint, contact))
        target.add((contact, RDF.type, CV.ContactPoint))
        if url is not None:
            target.add((contact, CV.contactPage, URIRef(str(url))))
        if email is not None:
            target.add((contact, CV.email, Literal(str(email))))
    return agent


def _byte_size(value: Any) -> int | None:
    match = re.match(r"^\s*(\d+)\s*(B|bytes?)?\s*$", str(value))
    return int(match.group(1)) if match else None


def to_healthdcat(metadata: dict[str, Any] | str | pathlib.Path) -> rdflib.Graph:
    """Converts Croissant JSON-LD to a HealthDCAT-AP (Release 8) RDF graph."""
    if not isinstance(metadata, dict):
        metadata = json.loads(pathlib.Path(metadata).read_text(encoding="utf-8"))
    iri = dataset_iri(metadata)
    src = rdflib.Graph()
    # Relative @ids (file objects, record sets, fields) resolve below the dataset IRI.
    # A dict that went through mlcroissant carries mlcroissant's own `@base`; drop it.
    context = {k: v for k, v in metadata.get("@context", {}).items() if k != "@base"}
    src.parse(data=json.dumps({**metadata, "@context": context}), format="json-ld", base=f"{iri}/")
    node = next(src.subjects(RDF.type, SDO.Dataset))
    d = URIRef(iri)
    g = rdflib.Graph()
    for prefix, namespace in {**NS, "dct": DCT, "eli": ELI}.items():
        g.bind(prefix, namespace)
    g.add((d, RDF.type, DCAT.Dataset))

    # 1. schema.org -> DCAT.
    for sdo, dcat in ((SDO.name, DCT.title), (SDO.description, DCT.description), (SDO.keywords, DCAT.keyword)):
        for value in src.objects(node, sdo):
            g.add((d, dcat, value if value.language else Literal(str(value), lang="en")))
    for value in src.objects(node, SDO.identifier):
        g.add((d, DCT.identifier, Literal(str(value))))
    for value in src.objects(node, SDO.url):
        g.add((d, DCAT.landingPage, URIRef(str(value))))
    for sdo, dcat in ((SDO.datePublished, DCT.issued), (SDO.dateModified, DCT.modified)):
        for value in src.objects(node, sdo):
            g.add((d, dcat, _date(value)))
    for value in src.objects(node, SDO.version):
        g.add((d, DCAT.version, Literal(str(value))))
    for value in src.objects(node, SDO.inLanguage):
        if code := vocab.LANGUAGES.get(str(value).lower()[:2]):
            g.add((d, DCT.language, URIRef(f"{vocab.EU_NAL}language/{code}")))
    for value in src.objects(node, SDO.publisher):
        g.add((d, DCT.publisher, _agent(src, g, value)))
    for value in src.objects(node, SDO.creator):
        g.add((d, DCT.creator, _agent(src, g, value)))
    for value in src.objects(node, SDO.temporalCoverage):
        if match := re.match(r"^(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})$", str(value)):
            period = BNode()
            g.add((d, DCT.temporal, period))
            g.add((period, RDF.type, DCT.PeriodOfTime))
            g.add((period, DCAT.startDate, Literal(match.group(1), datatype=XSD.date)))
            g.add((period, DCAT.endDate, Literal(match.group(2), datatype=XSD.date)))
    for value in src.objects(node, DCT.conformsTo):
        # The Croissant version describes the metadata record, not the health data, and
        # is not part of the Standard NAL; it stays out of the dataset's dct:conformsTo.
        if not str(value).startswith(str(CR)):
            g.add((d, DCT.conformsTo, URIRef(str(value))))

    # 2. External-vocabulary properties are copied unchanged.
    policies = list(src.objects(node, SDO.usageInfo))
    for p, o in src.predicate_objects(node):
        if str(p).startswith((str(SDO), str(CR), str(RAI))) or p in (RDF.type, DCT.conformsTo):
            continue
        g.add((d, p, o))
        _copy(src, g, o)
    if (d, DCT.provenance, None) not in g:
        for value in src.objects(node, RAI.dataCollection):
            statement = BNode()
            g.add((d, DCT.provenance, statement))
            g.add((statement, RDF.type, DCT.ProvenanceStatement))
            g.add((statement, RDFS.label, Literal(str(value), lang="en")))
    for certificate in g.objects(d, DQV.hasQualityAnnotation):
        if (certificate, OA.hasTarget, None) not in g:
            g.add((certificate, OA.hasTarget, d))
    # mlcroissant keeps the value of a typed literal but not its datatype, so the
    # datatypes HealthDCAT-AP expects are restored here.
    for s, p, o in list(g.triples((None, None, None))):
        if p in (DCAT.startDate, DCAT.endDate) and isinstance(o, Literal) and o.datatype is None:
            g.remove((s, p, o))
            g.add((s, p, _date(o)))
    for p in _NON_NEGATIVE_INTEGER:
        for value in list(g.objects(d, p)):
            g.remove((d, p, value))
            g.add((d, p, Literal(int(value), datatype=XSD.nonNegativeInteger)))
    for policy in policies:
        _copy(src, g, policy)
        g.add((policy, RDF.type, ODRL.Policy))  # odrl:Offer is a Policy; shapes do not infer it.
        for permission in g.objects(policy, ODRL.permission):
            g.add((permission, ODRL.target, d))

    # 3. Resources -> distributions.
    legislation = list(g.objects(d, DCATAP.applicableLegislation))
    for dist in src.objects(node, SDO.distribution):
        g.add((d, DCAT.distribution, dist))
        g.add((dist, RDF.type, DCAT.Distribution))
        for sdo, dcat in ((SDO.name, DCT.title), (SDO.description, DCT.description)):
            for value in src.objects(dist, sdo):
                g.add((dist, dcat, value if value.language else Literal(str(value), lang="en")))
        for p, o in src.predicate_objects(dist):
            if not str(p).startswith((str(SDO), str(CR))) and p != RDF.type:
                g.add((dist, p, o))
                _copy(src, g, o)
        content_url = str(src.value(dist, SDO.contentUrl) or "")
        if content_url.startswith(("http://", "https://")):
            g.add((dist, DCAT.downloadURL, URIRef(content_url)))
        if (dist, DCAT.accessURL, None) not in g:
            g.add((dist, DCAT.accessURL, URIRef(content_url) if content_url.startswith("http") else URIRef(iri)))
        for encoding in src.objects(dist, SDO.encodingFormat):
            iana, file_type = vocab.MEDIA_TYPES.get(str(encoding), (str(encoding), None))
            g.set((dist, DCAT.mediaType, URIRef(vocab.IANA_MEDIA_TYPES + iana)))
            if file_type:
                g.set((dist, DCT["format"], URIRef(f"{vocab.EU_NAL}file-type/{file_type}")))
            break
        if (size := _byte_size(src.value(dist, SDO.contentSize))) is not None:
            g.add((dist, DCAT.byteSize, Literal(size, datatype=XSD.nonNegativeInteger)))
        if (digest := src.value(dist, SDO.sha256)) is not None:
            checksum = BNode()
            g.add((dist, SPDX.checksum, checksum))
            g.add((checksum, RDF.type, SPDX.Checksum))
            g.add((checksum, SPDX.algorithm, SPDX.checksumAlgorithm_sha256))
            g.add((checksum, SPDX.checksumValue, Literal(str(digest), datatype=XSD.hexBinary)))
        for value in legislation:
            g.add((dist, DCATAP.applicableLegislation, value))
        for value in src.objects(node, SDO.license):
            g.add((dist, DCT.license, URIRef(str(value))))
        for policy in policies[:1]:
            g.add((dist, ODRL.hasPolicy, policy))

    # 4. RecordSets and Fields -> CSVW variable dictionary.
    record_sets = list(src.objects(node, CR.recordSet))
    g.add((d, HEALTH.hasStructuredData, Literal(bool(record_sets))))
    if record_sets:
        group = URIRef(f"{iri}/variables")
        g.add((d, HEALTH.hasVariables, group))
        g.add((group, RDF.type, CSVW.TableGroup))
        title = src.value(node, SDO.name)
        g.add((group, DCT.title, Literal(f"Variables of {title}", lang="en")))
        for rs in sorted(record_sets, key=str):
            g.add((group, CSVW.table, rs))
            g.add((rs, RDF.type, CSVW.Table))
            rs_name = src.value(rs, SDO.name) or Literal(str(rs).rsplit("/", 1)[-1])
            g.add((rs, DCT.title, Literal(str(rs_name), lang="en")))
            for value in src.objects(rs, SDO.description):
                g.add((rs, DCT.description, value if value.language else Literal(str(value), lang="en")))
            for f in src.objects(rs, CR.field):
                g.add((rs, CSVW.column, f))
                g.add((f, RDF.type, CSVW.Column))
                name = str(src.value(f, SDO.name) or str(f).rsplit("/", 1)[-1])
                g.add((f, CSVW.name, Literal(name)))
                g.add((f, CSVW.title, Literal(name.replace("_", " "), lang="en")))
                types = list(src.objects(f, CR.dataType))
                atomic = next((_CSVW_DATATYPE[t] for t in types if t in _CSVW_DATATYPE), "string")
                is_array = str(src.value(f, CR.isArray) or "").lower() == "true"
                g.add((f, CSVW.datatype, Literal("json" if is_array else atomic)))
                for value in src.objects(f, SDO.description):
                    g.add((f, DCT.description, value if value.language else Literal(str(value), lang="en")))
                semantic = [*src.objects(f, CR.equivalentProperty), *(t for t in types if t not in _CSVW_DATATYPE)]
                if semantic:
                    g.add((f, CSVW.propertyUrl, URIRef(str(semantic[0]))))

    # 5. Declare the class of referenced resources, as the range shapes expect.
    for s, p, o in list(g):
        if p in _RANGE_CLASS and isinstance(o, URIRef):
            g.add((o, RDF.type, _RANGE_CLASS[p]))
    return g


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Finding:
    """One SHACL validation result."""

    severity: str
    path: str
    message: str
    focus: str


@dataclasses.dataclass(frozen=True)
class Report:
    """Result of validating a HealthDCAT-AP graph."""

    access_level: str
    violations: tuple[Finding, ...]
    warnings: tuple[Finding, ...]
    skipped_vocabulary_checks: int

    @property
    def conforms(self) -> bool:
        """True if no shape of severity Violation failed."""
        return not self.violations

    def missing_recommended(self) -> list[str]:
        """Recommended properties that are absent."""
        return sorted({w.path for w in self.warnings})


@functools.cache
def _shapes(access_level: str) -> rdflib.Graph:
    level = _ACCESS_LEVEL_FILE[access_level]
    release = SHAPES_DIR / "healthdcat-ap-release-8"
    shapes = rdflib.Graph()
    for path in (
        release / f"{level}-shapes.ttl",
        release / f"{level}-shapes_recommended.ttl",
        release / "range.ttl",
        SHAPES_DIR / "dcat-ap-3.0.1" / "dcat-ap-SHACL.ttl",
    ):
        shapes.parse(path, format="turtle")
    # Release 8 attaches an `sh:or` constraint through `sh:property` without an
    # `sh:path`, which is not a well-formed property shape and is rejected by strict
    # validators. Attaching the same node through `sh:node` keeps its meaning.
    for shape, prop in list(shapes.subject_objects(SH.property)):
        if shapes.value(prop, SH.path) is None:
            shapes.remove((shape, SH.property, prop))
            if (prop, None, None) in shapes:
                shapes.add((shape, SH.node, prop))
    return shapes


def validate(graph: rdflib.Graph, access_level: str | None = None) -> Report:
    """Validates a graph against HealthDCAT-AP Release 8 and DCAT-AP 3.0.1 shapes.

    Checked: existence, cardinality, node kind, datatype and range of every property,
    for the access level of the dataset (public, restricted or non-public), plus the
    presence of recommended properties (reported as warnings).

    Not checked: membership of values in the EU controlled vocabularies. Those shapes
    need the full code lists; class-membership results on such external concepts are
    counted in `skipped_vocabulary_checks`. `profile.check` compares the DG SANTE
    values against a snapshot of the lists instead.
    """
    import pyshacl

    if access_level is None:
        rights = [str(o).rsplit("/", 1)[-1] for o in graph.objects(None, DCT.accessRights)]
        access_level = rights[0] if rights and rights[0] in _ACCESS_LEVEL_FILE else "NON_PUBLIC"
    _, results, _ = pyshacl.validate(graph, shacl_graph=_shapes(access_level), inference="none", advanced=True)
    violations, warnings, skipped = [], [], 0
    for result in results.subjects(RDF.type, SH.ValidationResult):
        value = results.value(result, SH.value)
        component = results.value(result, SH.sourceConstraintComponent)
        if component == SH.ClassConstraintComponent and isinstance(value, URIRef) and (value, None, None) not in graph:
            skipped += 1
            continue
        path = results.value(result, SH.resultPath)
        finding = Finding(
            severity=str(results.value(result, SH.resultSeverity)).rsplit("#", 1)[-1],
            path=graph.namespace_manager.normalizeUri(path) if isinstance(path, URIRef) else "-",
            message=str(results.value(result, SH.resultMessage) or ""),
            focus=str(results.value(result, SH.focusNode)),
        )
        (violations if finding.severity == "Violation" else warnings).append(finding)
    order = lambda f: (f.path, f.focus, f.message)  # noqa: E731
    return Report(access_level, tuple(sorted(violations, key=order)), tuple(sorted(warnings, key=order)), skipped)
