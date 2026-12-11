"""Command line: ``sdrf-pi [--config FILE] <command> ...``; the Snakemake workflow calls these."""

import argparse
import json
import sys
from pathlib import Path

from sdrf_pi import compare, jobs, outcome
from sdrf_pi.settings import SdrfPiError, Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdrf-pi", description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/pilot.yaml"))
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="build bigbio's image natively, then the pi image on top")
    build.add_argument("--commit", default=jobs.BIGBIO_COMMIT)
    commands.add_parser("stage", help="hard-link a dataset's files without SDRFs").add_argument("accession")
    annotate = commands.add_parser("annotate", help="annotate one dataset with one model")
    annotate.add_argument("model")
    annotate.add_argument("accession")
    compare_command = commands.add_parser("compare", help="compare an annotation or repair with the reference")
    compare_command.add_argument("stage", choices=["annotate", "repair"])
    compare_command.add_argument("model")
    compare_command.add_argument("accession")
    for name, text in (
        ("review", "review one model's annotation with its reviewer"),
        ("repair", "after a FAIL, let the annotator fix or rebut each finding"),
        ("rereview", "review the repaired annotation in a fresh context"),
        ("outcome", "classify the review loop and write the record a judge reads"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("annotator")
        command.add_argument("accession")
    commands.add_parser("reference", help="fetch the curated SDRFs of a dataset").add_argument("accession")
    commands.add_parser("summary", help="write summary.tsv for the run")
    args = parser.parse_args(argv)

    try:
        settings = Settings.load(args.config)
        match args.command:
            case "build":
                jobs.build(settings, args.commit)
            case "stage":
                print(jobs.stage(settings, args.accession))
            case "annotate":
                print(json.dumps(jobs.annotate(settings, args.model, args.accession)))
            case "review":
                print(json.dumps(jobs.review(settings, args.annotator, args.accession)))
            case "repair":
                print(json.dumps(jobs.repair(settings, args.annotator, args.accession)))
            case "rereview":
                print(json.dumps(jobs.rereview(settings, args.annotator, args.accession)))
            case "outcome":
                print(json.dumps(outcome.outcome_job(settings, args.annotator, args.accession)["status"]))
            case "reference":
                print("\n".join(str(path) for path in compare.fetch_reference(settings, args.accession)))
            case "compare":
                print(json.dumps(compare.compare_job(settings, args.stage, args.model, args.accession)))
            case "summary":
                print(compare.summary(settings))
    except SdrfPiError as error:
        print(f"sdrf-pi: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
