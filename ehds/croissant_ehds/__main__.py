"""Command line: python -m croissant_ehds <command> [options].

    examples OUT     generate the synthetic data and both example Croissant files
    check FILE       EHDS readiness scorecard of a Croissant file
    export FILE      HealthDCAT-AP (Turtle) for a Croissant file, validated
    probes           run the fit-gap probes
    bench            run the benchmark
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import warnings


def _examples(out: pathlib.Path, n_patients: int) -> None:
    from croissant_ehds import build
    from croissant_ehds import healthdcat
    from croissant_ehds import profile
    from croissant_ehds import synth

    minimal = out / "minimal"
    minimal.mkdir(parents=True, exist_ok=True)
    build.write(build.minimal(minimal), minimal / "metadata.json")
    cohort = out / "cohort"
    stats = synth.generate(cohort / "data", n_patients=n_patients)
    build.write(build.cohort(cohort, stats), cohort / "metadata.json")
    for folder in (minimal, cohort):
        graph = healthdcat.to_healthdcat(folder / "metadata.json")
        graph.serialize(folder / "healthdcat-ap.ttl", format="turtle")
        card = profile.check(folder / "metadata.json")
        (folder / "ehds-readiness.md").write_text(card.to_markdown(), encoding="utf-8")
        print(f"{folder}: ready={card.ok} {card.counts()}")


def main(argv: list[str] | None = None) -> int:
    warnings.filterwarnings("ignore")
    parser = argparse.ArgumentParser(prog="croissant_ehds", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("examples")
    p.add_argument("out", type=pathlib.Path)
    p.add_argument("--patients", type=int, default=12)
    p = sub.add_parser("check")
    p.add_argument("file", type=pathlib.Path)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("export")
    p.add_argument("file", type=pathlib.Path)
    p.add_argument("-o", "--output", type=pathlib.Path)
    p = sub.add_parser("probes")
    p.add_argument("ids", nargs="*")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("bench")
    p.add_argument("--sizes", type=int, nargs="+", default=[12, 120, 600])
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--json", type=pathlib.Path, help="also write raw results to this file")
    args = parser.parse_args(argv)

    if args.command == "examples":
        _examples(args.out, args.patients)
    elif args.command == "check":
        from croissant_ehds import profile

        card = profile.check(args.file)
        print(json.dumps(card.to_json(), indent=2) if args.json else card.to_markdown())
        return 0 if card.ok else 1
    elif args.command == "export":
        from croissant_ehds import healthdcat

        graph = healthdcat.to_healthdcat(args.file)
        report = healthdcat.validate(graph)
        turtle = graph.serialize(format="turtle")
        if args.output:
            args.output.write_text(turtle, encoding="utf-8")
        else:
            print(turtle)
        print(f"HealthDCAT-AP ({report.access_level}): {len(report.violations)} violations, {len(report.warnings)} warnings", file=sys.stderr)
        for v in report.violations:
            print(f"  violation {v.path}: {v.message}", file=sys.stderr)
        return 0 if report.conforms else 1
    elif args.command == "probes":
        import dataclasses

        from croissant_ehds import probes

        results = probes.run(args.ids or None)
        print(json.dumps([dataclasses.asdict(r) for r in results], indent=2) if args.json else probes.to_markdown(results))
    elif args.command == "bench":
        from croissant_ehds import bench

        result = bench.run(tuple(args.sizes), args.repeat)
        if args.json:
            args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(bench.to_markdown(result))
        print(f"Median slowdown of Croissant streaming vs. pandas (FHIR Observations): {bench.summary(result)['median_slowdown_vs_pandas']:.1f}x")
    return 0


if __name__ == "__main__":
    sys.exit(main())
