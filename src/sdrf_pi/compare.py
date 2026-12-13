"""Compare a produced SDRF with the curated reference, and collect one summary row per job.

Rows are matched on ``comment[data file]`` (plus ``comment[label]`` when present). A column is
compared on the matched rows; values agree when their ontology accessions agree or, failing
that, their names. SDRF column names may repeat; a repeated column is compared as the sorted
list of its values.
"""

import csv
import json
import re
import urllib.request
from pathlib import Path, PurePosixPath

from sdrf_pi.settings import SdrfPiError, Settings

FILE_COLUMN = "comment[data file]"
LABEL_COLUMN = "comment[label]"
URL = re.compile(r"(?:https?|ftp)://[^\s\"'\\)]+")

type Row = dict[str, list[str]]


def leak_calls(log: Path) -> list[str]:
    """Return the tool calls in a pi event log that reach for an existing SDRF.

    Counted: ``sdrf-tools curated`` and any URL containing ``github`` or ``sdrf``. Only tool
    calls are read, because the request and the skill text name the same things. File writes
    are skipped: a manifest may record that the community SDRF was not consulted.
    """
    calls = []
    if not log.is_file():
        return calls
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if (
            not isinstance(event, dict)
            or event.get("type") != "tool_execution_start"
            or event.get("toolName") == "write"
        ):
            continue
        arguments = json.dumps(event.get("args", {}))
        urls = [url for url in URL.findall(arguments) if re.search(r"github|sdrf", url, re.IGNORECASE)]
        if "sdrf-tools curated" in arguments or urls:
            calls.append(urls[0] if urls else "sdrf-tools curated")
    return calls


def normalise_header(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def read_sdrf(paths: list[Path]) -> list[Row]:
    """Read one or more SDRF files into rows keyed by normalised column name."""
    rows: list[Row] = []
    for path in paths:
        with open(path, newline="", encoding="utf-8", errors="replace") as handle:
            reader = csv.reader(handle, delimiter="\t")
            header = [normalise_header(name) for name in next(reader, [])]
            for values in reader:
                if not any(value.strip() for value in values):
                    continue
                row: Row = {}
                for name, value in zip(header, values, strict=False):
                    row.setdefault(name, []).append(value)
                rows.append(row)
    return rows


def term(value: str) -> tuple[str, str]:
    """Return (name, accession) of a value; bare values have no accession."""
    text = re.sub(r"\s+", " ", value.strip().lower())
    if "nt=" not in text and "ac=" not in text:
        return text, ""
    parts = dict(part.split("=", 1) for part in text.split(";") if "=" in part)
    return parts.get("nt", "").strip(), parts.get("ac", "").strip()


def values_match(left: str, right: str) -> bool:
    (left_name, left_accession), (right_name, right_accession) = term(left), term(right)
    if left_accession and right_accession:
        return left_accession == right_accession
    return left_name == right_name


def column_match(left: list[str], right: list[str]) -> bool:
    if len(left) != len(right):
        return False
    return all(values_match(a, b) for a, b in zip(sorted(left, key=term), sorted(right, key=term), strict=True))


def row_key(row: Row) -> tuple[str, str] | None:
    files = row.get(FILE_COLUMN)
    if not files:
        return None
    labels = row.get(LABEL_COLUMN, [""])
    return PurePosixPath(files[0].strip()).name.lower(), term(labels[0])[0]


def compare(reference: list[Row], produced: list[Row]) -> dict:
    """Return row coverage and per-column agreement of ``produced`` against ``reference``."""
    reference_rows = {key: row for row in reference if (key := row_key(row)) is not None}
    produced_rows = {key: row for row in produced if (key := row_key(row)) is not None}
    matched = sorted(reference_rows.keys() & produced_rows.keys())
    reference_columns = {name for row in reference for name in row}
    produced_columns = {name for row in produced for name in row}
    shared = sorted(reference_columns & produced_columns)
    agreement = {}
    for name in shared:
        pairs = [(reference_rows[key].get(name), produced_rows[key].get(name)) for key in matched]
        pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
        if pairs:
            agreement[name] = round(sum(column_match(a, b) for a, b in pairs) / len(pairs), 3)
    characteristics = [value for name, value in agreement.items() if name.startswith("characteristics[")]
    return {
        "reference_rows": len(reference),
        "produced_rows": len(produced),
        "matched_rows": len(matched),
        "reference_files_missing": len(reference_rows.keys() - produced_rows.keys()),
        "produced_files_extra": len(produced_rows.keys() - reference_rows.keys()),
        "columns_missing": sorted(reference_columns - produced_columns),
        "columns_extra": sorted(produced_columns - reference_columns),
        "agreement": agreement,
        "characteristics_mean": round(sum(characteristics) / len(characteristics), 3) if characteristics else None,
    }


def fetch_reference(settings: Settings, accession: str) -> list[Path]:
    """Download the curated SDRF files of a dataset from the reference repository."""
    repository = settings.reference_repository
    if not repository:
        raise SdrfPiError("reference_repository is not configured for this run")
    url = f"https://api.github.com/repos/{repository}/contents/datasets/{accession}"
    with urllib.request.urlopen(url, timeout=60) as response:
        listing = json.load(response)
    target = settings.reference_dir(accession)
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for entry in listing:
        if entry["name"].endswith(".sdrf.tsv"):
            path = target / entry["name"]
            with urllib.request.urlopen(entry["download_url"], timeout=120) as response:
                path.write_bytes(response.read())
            paths.append(path)
    (target / ".fetched").write_text("\n".join(path.name for path in paths) + "\n")
    return paths


def compare_job(settings: Settings, stage: str, model_key: str, accession: str) -> dict:
    """Compare one annotation (``stage`` annotate) or repair (``stage`` repair) with its reference."""
    job = {"annotate": settings.annotate_dir, "repair": settings.repair_dir}[stage](model_key, accession)
    produced = job / "work" / f"{accession}.sdrf.tsv"
    references = sorted(settings.reference_dir(accession).glob("*.sdrf.tsv"))
    if not produced.is_file():
        result: dict = {"status": "no_artifact"}
    elif not references:
        result = {"status": "no_reference"}
    else:
        result = {"status": "compared", **compare(read_sdrf(references), read_sdrf([produced]))}
    path = settings.compare_file(stage, model_key, accession)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n")
    return result


def _json(path: Path) -> dict:
    return json.loads(path.read_text()) if path.is_file() else {}


def summary(settings: Settings) -> Path:
    """Write one row per annotating model and dataset: run, reviews, repair, outcome and agreement."""
    columns = [
        "accession", "annotator", "status", "seconds", "sdrf", "leak_calls", "reviewer", "review_status",
        "verdict", "reference_rows", "produced_rows", "matched_rows", "columns_missing", "characteristics_mean",
        "repair_status", "repair_leak_calls", "fixed", "rebutted", "second_verdict", "outcome",
        "characteristics_mean_repaired",
    ]  # fmt: skip
    path = settings.run_dir / "summary.tsv"
    has_reference = bool(settings.reference_repository)
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(columns)
        for accession in settings.config["datasets"]:
            for model_key in settings.annotators:
                annotate_dir = settings.annotate_dir(model_key, accession)
                run = _json(annotate_dir / "result.json")
                leaks = len(leak_calls(annotate_dir / "pi.jsonl"))
                review_dir = settings.review_dir(model_key, accession)
                review = _json(review_dir / "result.json")
                report = _json(review_dir / "work" / f"{accession}.review.json")
                comparison = _json(settings.compare_file("annotate", model_key, accession)) if has_reference else {}
                outcome = _json(settings.outcome_file(model_key, accession))
                repair_dir = settings.repair_dir(model_key, accession)
                actions = [entry.get("action") for entry in outcome.get("repair", {}).get("actions", [])]
                repaired = _json(settings.compare_file("repair", model_key, accession)) if has_reference else {}
                writer.writerow([
                    accession, model_key, run.get("status"), run.get("seconds"), run.get("artifact_present"),
                    leaks, review.get("model_key"), review.get("status"), report.get("verdict"),
                    comparison.get("reference_rows"), comparison.get("produced_rows"),
                    comparison.get("matched_rows"),
                    len(comparison.get("columns_missing", [])) if has_reference else None,
                    comparison.get("characteristics_mean"),
                    outcome.get("repair", {}).get("status"),
                    len(leak_calls(repair_dir / "pi.jsonl")) if outcome else None,
                    actions.count("fixed") if outcome else None, actions.count("rebutted") if outcome else None,
                    outcome.get("second_review", {}).get("verdict"), outcome.get("status"),
                    repaired.get("characteristics_mean"),
                ])  # fmt: skip
    return path
