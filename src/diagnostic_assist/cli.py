"""Command line entry point.

    diagnostic-assist build      # label sample cases, build catalogues, write out/
    diagnostic-assist evaluate   # score against data/gold_causes.json   (--sweep for the grid)
    diagnostic-assist replay     # nightly assignment + weekly rebuild, simulated on the sample
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from .catalogue.assign import CauseAssigner
from .catalogue.embedding import CharNgramEmbedder
from .catalogue.versioning import carry_over_ids
from .domain import Case, load_cases
from .evaluation import evaluate, load_gold, sweep
from .extraction.extractors import RecordedExtractor
from .parts import SkuPartCatalog
from .pipeline import STAND_IN_CONFIG, LabelRun, build_catalogues, label_cases
from .report import render_markdown
from .text import slug


def _label(args: argparse.Namespace, cases: Sequence[Case] | None = None) -> tuple[list[Case], LabelRun, RecordedExtractor]:
    all_cases = load_cases(args.cases)
    extractor = RecordedExtractor(args.extractions)
    parts = SkuPartCatalog.from_cases(all_cases)
    run = label_cases(cases if cases is not None else all_cases, extractor, parts)
    return all_cases, run, extractor


def cmd_build(args: argparse.Namespace) -> int:
    cases, run, extractor = _label(args)
    parts = SkuPartCatalog.from_cases(cases)
    catalogues = build_catalogues(run.labelled, CharNgramEmbedder(), parts, STAND_IN_CONFIG, extractor.version)

    out = Path(args.out)
    (out / "catalogue").mkdir(parents=True, exist_ok=True)
    for family, catalogue in catalogues.items():
        (out / "catalogue" / f"{slug(family)}.json").write_text(catalogue.model_dump_json(indent=2), encoding="utf-8")
    (out / "review.md").write_text(render_markdown(catalogues.values()), encoding="utf-8")

    print(f"{len(cases)} cases, {len(run.failed)} extraction failures, {run.usable_share:.0%} usable as cause labels")
    for family, catalogue in catalogues.items():
        print(f"\n{family}: {len(catalogue.causes)} causes, {len(catalogue.review)} review items, "
              f"outcomes {catalogue.outcome_counts}")
        for cause in catalogue.causes:
            print(f"  {cause.support:>4g}  {cause.cause_id:<55} {', '.join(cause.case_ids)}")
    print(f"\nwrote {out / 'catalogue'}/*.json and {out / 'review.md'}")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    cases, run, extractor = _label(args)
    parts = SkuPartCatalog.from_cases(cases)
    gold = load_gold(args.gold)
    embedder = CharNgramEmbedder()

    if args.sweep:
        rows = sweep(run.labelled, gold, embedder, parts,
                     thresholds=[round(0.05 * i, 2) for i in range(2, 17)], part_weights=[0.5, 0.7, 1.0])
        print("part_weight  threshold  B3-precision  B3-recall  F0.5")
        for threshold, weight, b3 in rows:
            print(f"{weight:>11.1f}  {threshold:>9.2f}  {b3.precision:>12.3f}  {b3.recall:>9.3f}  {b3.f(0.5):.3f}")
        return 0

    catalogues = build_catalogues(run.labelled, embedder, parts, STAND_IN_CONFIG, extractor.version)
    report = evaluate(run.labelled, catalogues, gold)
    print(f"outcome accuracy        {report.outcome_accuracy:.3f}")
    print(f"label precision/recall  {report.label_precision:.3f} / {report.label_recall:.3f}")
    b3 = report.clustering
    print(f"B-cubed P / R / F0.5    {b3.precision:.3f} / {b3.recall:.3f} / {b3.f(0.5):.3f}   (n={b3.n})")
    for family, fb3 in report.per_family.items():
        print(f"  {family:<22} P {fb3.precision:.3f}  R {fb3.recall:.3f}  (n={fb3.n})")
    print("\n22 hand-labelled cases: this shows the harness runs, not that the method works.")
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    split = datetime.fromisoformat(args.split_date).replace(tzinfo=timezone.utc)
    cases = load_cases(args.cases)
    before = [c for c in cases if c.created_at < split]
    after = [c for c in cases if c.created_at >= split]
    _, run_before, extractor = _label(args, before)
    _, run_after, _ = _label(args, after)
    parts = SkuPartCatalog.from_cases(cases)
    embedder = CharNgramEmbedder()

    v1 = build_catalogues(run_before.labelled, embedder, parts, STAND_IN_CONFIG, extractor.version)
    print(f"v1 built from {len(before)} cases closed before {args.split_date}: "
          f"{sum(len(c.causes) for c in v1.values())} causes\n")

    print(f"nightly assignment of {len(after)} later cases:")
    for family in sorted({c.equipment_family for c in after}):
        new = [lc for lc in run_after.labelled if lc.case.equipment_family == family]
        if family not in v1:
            for lc in new:
                print(f"  {lc.case.case_id}  -> pooled (no catalogue for {family} yet)")
            continue
        for a in CauseAssigner(v1[family], embedder, parts, STAND_IN_CONFIG).assign_all(new):
            target = a.cause_id or "pooled"
            dist = f"d={a.distance:.2f}" if a.distance is not None else ""
            print(f"  {a.case_id}  -> {target:<50} {dist:<7} {a.reason}")

    v2 = build_catalogues(run_before.labelled + run_after.labelled, embedder, parts, STAND_IN_CONFIG, extractor.version)
    print("\nweekly rebuild on all cases, IDs carried over from v1:")
    for family, catalogue in v2.items():
        if family not in v1:
            print(f"  {family}: new family, {len(catalogue.causes)} proposed causes")
            continue
        _, ids = carry_over_ids(v1[family], catalogue)
        print(f"  {family}: kept {len(ids.kept)}, new {list(ids.new)}, retired {list(ids.retired)}")
        for provisional, inherited in ids.kept.items():
            if provisional != inherited:
                print(f"    name changed this build ({provisional}), ID kept: {inherited}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="diagnostic-assist", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", default="sample_cases.json")
    parser.add_argument("--extractions", default="data/recorded_extractions.json")
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="build catalogues and the review report")
    build.add_argument("--out", default="out")
    build.set_defaults(func=cmd_build)

    ev = sub.add_parser("evaluate", help="score against gold labels")
    ev.add_argument("--gold", default="data/gold_causes.json")
    ev.add_argument("--sweep", action="store_true", help="grid over threshold and part weight")
    ev.set_defaults(func=cmd_evaluate)

    replay = sub.add_parser("replay", help="simulate nightly assignment and weekly rebuild")
    replay.add_argument("--split-date", default="2026-02-20")
    replay.set_defaults(func=cmd_replay)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
