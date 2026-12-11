import json
from pathlib import Path

import pytest
import yaml

from sdrf_pi.jobs import repair, rereview
from sdrf_pi.outcome import classify, outcome_job
from sdrf_pi.settings import Settings

CONFIG = Path(__file__).resolve().parents[1] / "config" / "pilot.yaml"


@pytest.fixture
def settings(monkeypatch, tmp_path):
    monkeypatch.setenv("SDRF_PI_RUN_ROOT", str(tmp_path))
    return Settings(config=yaml.safe_load(CONFIG.read_text()), config_path=CONFIG)


def write_json(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content))


def test_classify_sends_every_disagreement_to_the_judge():
    assert classify("PASS", False, [], None) == "pass"
    assert classify(None, False, [], None) == "incomplete"
    assert classify("FAIL", True, ["fixed", "fixed"], "PASS") == "pass_after_repair"
    assert classify("FAIL", True, ["fixed", "rebutted"], "PASS") == "conflict"
    assert classify("FAIL", True, ["fixed"], "FAIL") == "conflict"
    assert classify("FAIL", False, [], None) == "conflict"


def test_passed_annotation_needs_no_repair(settings):
    review = settings.review_dir("qwen", "PXD1") / "work" / "PXD1.review.json"
    write_json(review, {"verdict": "PASS", "findings": [{"severity": "minor", "message": "m"}]})
    assert repair(settings, "qwen", "PXD1")["status"] == "not_needed"
    assert rereview(settings, "qwen", "PXD1")["status"] == "not_needed"
    record = outcome_job(settings, "qwen", "PXD1")
    assert record["status"] == "pass"
    assert record["first_review"]["findings"] == []


def test_rebutted_finding_is_a_conflict_even_after_a_second_pass(settings):
    findings = [{"severity": "minor", "message": "m"}, {"severity": "important", "message": "replicates"}]
    first = settings.review_dir("qwen", "PXD1") / "work" / "PXD1.review.json"
    write_json(first, {"verdict": "FAIL", "findings": findings})
    write_json(settings.repair_dir("qwen", "PXD1") / "result.json", {"status": "ok", "artifact_present": True})
    write_json(
        settings.repair_dir("qwen", "PXD1") / "PXD1.repair.json",
        {"findings": [{"index": 1, "severity": "important", "action": "rebutted", "evidence": "paper"}]},
    )
    write_json(settings.rereview_dir("qwen", "PXD1") / "work" / "PXD1.review.json", {"verdict": "PASS", "findings": []})
    record = outcome_job(settings, "qwen", "PXD1")
    assert record["status"] == "conflict"
    assert record["reviewer"] == "deepseek"
    assert record["first_review"]["findings"] == [{"index": 1, "severity": "important", "message": "replicates"}]
    assert json.loads(settings.outcome_file("qwen", "PXD1").read_text())["status"] == "conflict"
