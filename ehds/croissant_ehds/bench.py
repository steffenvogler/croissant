"""Benchmarks: cost of the EHDS profile and of loading multimodal records.

For growing cohort sizes this measures, on the local machine:

- metadata: build + mlcroissant validation of the Croissant file, its size;
- catalogue: Croissant -> HealthDCAT-AP conversion and SHACL validation;
- loading: records per second for one record set per modality (FHIR NDJSON with
  nested extraction, tabular OMOP, omics TSV, DICOM pixels), streamed through
  `mlcroissant.Dataset.records`;
- baseline: the same FHIR extraction done directly with pandas, to separate the
  cost of Croissant's generic operation graph from the cost of parsing.

Timings are wall-clock, best of `repeat` runs. They depend on the machine and are
meant for relative comparison, not as absolute figures.
"""

from __future__ import annotations

import json
import logging
import pathlib
import platform
import statistics
import tempfile
import time
from typing import Any, Callable

from croissant_ehds import build
from croissant_ehds import healthdcat
from croissant_ehds import synth

RECORD_SETS = {
    "fhir_observations": "FHIR NDJSON, nested jsonPath",
    "fhir_conditions": "FHIR NDJSON, nested jsonPath",
    "omop_measurement": "OMOP CSV",
    "omics_expression": "omics TSV",
    "dicom_instances": "DICOM pixels (int16)",
}


def _best(fn: Callable[[], Any], repeat: int) -> tuple[float, Any]:
    times, result = [], None
    for _ in range(repeat):
        start = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - start)
    return min(times), result


def _pandas_observations(path: pathlib.Path) -> int:
    """Same fields as the `fhir_observations` record set, extracted with pandas."""
    import pandas as pd

    df = pd.read_json(path, lines=True, dtype=False)
    out = pd.DataFrame({
        "id": df["id"],
        "patient_id": df["subject"].map(lambda s: s["reference"].split("/", 1)[1]),
        "loinc_code": df["code"].map(lambda c: c["coding"][0]["code"]),
        "value": df["valueQuantity"].map(lambda q: q["value"]),
        "unit": df["valueQuantity"].map(lambda q: q["code"]),
        "effective": pd.to_datetime(df["effectiveDateTime"], utc=True),
    })  # fmt: skip
    return len(out)


def run(sizes: tuple[int, ...] = (12, 120, 600), repeat: int = 3, image_size: int = 32) -> dict:
    """Runs the benchmark and returns the measurements."""
    import mlcroissant as mlc

    previous = logging.root.manager.disable
    logging.disable(logging.WARNING)
    rows = []
    try:
        for n in sizes:
            with tempfile.TemporaryDirectory(prefix="croissant-ehds-bench-") as tmp:
                root = pathlib.Path(tmp)
                t_gen, stats = _best(lambda: synth.generate(root / "data", n_patients=n, image_size=image_size), 1)
                t_build, meta = _best(lambda: build.cohort(root, stats), repeat)
                build.write(meta, root / "metadata.json")
                t_validate, _ = _best(lambda: mlc.Dataset(jsonld=str(root / "metadata.json")), repeat)
                t_export, graph = _best(lambda: healthdcat.to_healthdcat(meta), repeat)
                t_shacl, report = _best(lambda: healthdcat.validate(graph), repeat)
                row = {
                    "patients": n, "records_total": stats["n_records"],
                    "data_bytes": sum(p.stat().st_size for p in (root / "data").rglob("*") if p.is_file()),
                    "metadata_bytes": (root / "metadata.json").stat().st_size,
                    "healthdcat_triples": len(graph), "healthdcat_conforms": report.conforms,
                    "seconds": {"generate": t_gen, "build": t_build, "validate": t_validate, "export": t_export, "shacl": t_shacl},
                    "load": {},
                }  # fmt: skip
                for rs in RECORD_SETS:
                    dataset = mlc.Dataset(jsonld=str(root / "metadata.json"))
                    t, count = _best(lambda: sum(1 for _ in dataset.records(record_set=rs)), repeat)
                    row["load"][rs] = {"records": count, "seconds": t, "records_per_second": count / t if t else None}
                t, count = _best(lambda: _pandas_observations(root / "data" / "fhir" / "Observation.ndjson"), repeat)
                row["load"]["pandas_observations_baseline"] = {"records": count, "seconds": t, "records_per_second": count / t if t else None}
                rows.append(row)
    finally:
        logging.disable(previous)
    return {
        "machine": {"python": platform.python_version(), "platform": platform.platform(), "processor": platform.machine()},
        "mlcroissant": _version("mlcroissant"), "repeat": repeat, "image_size": image_size, "results": rows,
    }  # fmt: skip


def _version(package: str) -> str:
    from importlib import metadata

    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return "unknown"


def to_markdown(result: dict) -> str:
    """Benchmark results as Markdown tables."""
    rows = result["results"]
    m = result["machine"]
    lines = [f"Machine: {m['platform']}, Python {m['python']}; mlcroissant {result['mlcroissant']}; best of {result['repeat']} runs.", ""]
    lines += ["| Patients | Records | Data | Croissant file | Build + validate | mlcroissant load of file | HealthDCAT-AP export | SHACL | Triples |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        s = r["seconds"]
        lines.append(f"| {r['patients']} | {r['records_total']} | {r['data_bytes'] / 1e6:.2f} MB | {r['metadata_bytes'] / 1e3:.0f} kB | {s['build']:.2f} s | {s['validate']:.2f} s | {s['export']:.2f} s | {s['shacl']:.2f} s | {r['healthdcat_triples']} |")
    lines += ["", "Records per second, streamed with `Dataset.records()`:", ""]
    header = list(RECORD_SETS) + ["pandas_observations_baseline"]
    lines += ["| Patients | " + " | ".join(header) + " |", "|---|" + "---|" * len(header)]
    for r in rows:
        cells = [f"{r['load'][k]['records_per_second']:,.0f} ({r['load'][k]['records']})" for k in header]
        lines.append(f"| {r['patients']} | " + " | ".join(cells) + " |")
    lines += ["", "Record set contents: " + "; ".join(f"`{k}` = {v}" for k, v in RECORD_SETS.items()) + "; baseline = the `fhir_observations` fields extracted directly with pandas."]
    return "\n".join(lines) + "\n"


def summary(result: dict) -> dict:
    """Median slowdown of Croissant streaming against the pandas baseline."""
    ratios = [r["load"]["pandas_observations_baseline"]["records_per_second"] / r["load"]["fhir_observations"]["records_per_second"] for r in result["results"]]
    return {"median_slowdown_vs_pandas": statistics.median(ratios)}


if __name__ == "__main__":  # pragma: no cover
    print(json.dumps(run(sizes=(12,), repeat=1), indent=2))
