from pathlib import Path

import json

from sdrf_pi.compare import compare, leak_calls, read_sdrf, values_match


def test_leak_calls_count_lookups_not_mentions(tmp_path):
    events = [
        {"type": "message_start", "text": "do not run sdrf-tools curated"},
        {"type": "tool_execution_start", "toolName": "read", "args": {"path": "/opt/skills/SKILL.md"}},
        {"type": "tool_execution_start", "toolName": "write", "args": {"content": "https://github.com/x/sdrf"}},
        {"type": "tool_execution_start", "toolName": "bash", "args": {"command": "sdrf-tools curated PXD1"}},
        {
            "type": "tool_execution_start",
            "toolName": "bash",
            "args": {"command": "curl -s https://raw.githubusercontent.com/a/b"},
        },
        {"type": "tool_execution_start", "toolName": "bash", "args": {"command": "curl https://www.ebi.ac.uk/pride/x"}},
    ]
    log = tmp_path / "pi.jsonl"
    log.write_text("\n".join(json.dumps(event) for event in events) + "\n")
    assert leak_calls(log) == ["sdrf-tools curated", "https://raw.githubusercontent.com/a/b"]


def write(path: Path, rows: list[list[str]]) -> Path:
    path.write_text("\n".join("\t".join(row) for row in rows) + "\n")
    return path


def test_values_match_uses_accession_then_name():
    assert values_match("NT=Q Exactive;AC=MS:1001911", "nt=Q Exactive HF;ac=MS:1001911")
    assert not values_match("NT=Q Exactive;AC=MS:1001911", "NT=Q Exactive;AC=MS:1002523")
    assert values_match("blood plasma", "NT=Blood Plasma;AC=UBERON:0001969")
    assert not values_match("blood plasma", "serum")


def test_compare_matches_rows_on_data_file_and_scores_columns(tmp_path):
    header = ["source name", "characteristics[organism part]", "characteristics[sex]", "comment[data file]"]
    reference = write(
        tmp_path / "ref.tsv",
        [header, ["s1", "blood plasma", "male", "a.raw"], ["s2", "blood plasma", "female", "b.raw"]],
    )
    produced = write(
        tmp_path / "out.tsv",
        [header[:3] + ["comment[data file]"], ["x", "blood plasma", "male", "A.raw"], ["y", "serum", "male", "c.raw"]],
    )
    result = compare(read_sdrf([reference]), read_sdrf([produced]))
    assert result["matched_rows"] == 1
    assert result["reference_files_missing"] == 1
    assert result["produced_files_extra"] == 1
    assert result["agreement"]["characteristics[organism part]"] == 1.0
    assert result["characteristics_mean"] == 1.0


def test_repeated_columns_compare_as_sorted_values(tmp_path):
    header = ["comment[modification parameters]", "comment[modification parameters]", "comment[data file]"]
    reference = write(
        tmp_path / "ref.tsv", [header, ["NT=Oxidation;AC=UNIMOD:35", "NT=Carbamidomethyl;AC=UNIMOD:4", "a.raw"]]
    )
    produced = write(
        tmp_path / "out.tsv", [header, ["NT=Carbamidomethyl;AC=UNIMOD:4", "NT=Oxidation;AC=UNIMOD:35", "a.raw"]]
    )
    result = compare(read_sdrf([reference]), read_sdrf([produced]))
    assert result["agreement"]["comment[modification parameters]"] == 1.0
