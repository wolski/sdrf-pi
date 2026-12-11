"""Outcome of one annotation's review loop, and the record a judge reads when the models disagree.

Statuses:

- ``pass``: the first review passed
- ``pass_after_repair``: the repair fixed every blocker and important finding and the second review passed
- ``conflict``: the repair rebutted a finding, did not finish, or the second review failed; a judge decides
- ``incomplete``: the first review wrote no verdict
"""

import json
from pathlib import Path

from sdrf_pi.settings import Settings

SERIOUS = ("blocker", "important")


def classify(first_verdict: str | None, repair_ok: bool, actions: list[str], second_verdict: str | None) -> str:
    """Return the outcome status of one annotation."""
    if first_verdict == "PASS":
        return "pass"
    if first_verdict != "FAIL":
        return "incomplete"
    if repair_ok and second_verdict == "PASS" and "rebutted" not in actions:
        return "pass_after_repair"
    return "conflict"


def _json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.is_file() else {}


def serious(report: dict) -> list[dict]:
    """Return the blocker and important findings of a review report, with their position in the list."""
    return [
        {"index": index, **finding}
        for index, finding in enumerate(report.get("findings", []))
        if finding.get("severity") in SERIOUS
    ]


def outcome_job(settings: Settings, annotator: str, accession: str) -> dict:
    """Classify one annotation's review loop and write its outcome record."""
    review_job = settings.review_dir(annotator, accession)
    repair_job = settings.repair_dir(annotator, accession)
    rereview_job = settings.rereview_dir(annotator, accession)
    first = _json(review_job / "work" / f"{accession}.review.json")
    repaired = _json(repair_job / "result.json")
    actions = _json(repair_job / f"{accession}.repair.json").get("findings", [])
    second = _json(rereview_job / "work" / f"{accession}.review.json")
    repair_ok = repaired.get("status") == "ok" and repaired.get("artifact_present", False)
    record = {
        "accession": accession,
        "annotator": annotator,
        "reviewer": settings.reviewer_of(annotator),
        "status": classify(first.get("verdict"), repair_ok, [a.get("action") for a in actions], second.get("verdict")),
        "first_review": {"verdict": first.get("verdict"), "findings": serious(first)},
        "repair": {"status": repaired.get("status"), "seconds": repaired.get("seconds"), "actions": actions},
        "second_review": {"verdict": second.get("verdict"), "findings": serious(second)},
        "paths": {
            "annotation": str(settings.annotate_dir(annotator, accession) / "work"),
            "first_review": str(review_job / "work"),
            "repair": str(repair_job),
            "second_review": str(rereview_job / "work"),
            "inputs": str(settings.inputs_dir(accession)),
        },
    }
    path = settings.outcome_file(annotator, accession)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n")
    return record
