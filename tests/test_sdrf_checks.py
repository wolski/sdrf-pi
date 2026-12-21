import pytest

from sdrf_pi.sdrf_checks import findings

CLEAN = {
    "source name": ["patient1", "patient2"],
    "characteristics[disease]": ["normal", "breast cancer"],
    "characteristics[individual]": ["p1", "p2"],
    "characteristics[biological replicate]": ["1", "1"],
    "comment[data file]": ["a.raw", "b.raw"],
    "comment[file uri]": ["https://x.org/a.raw", "https://x.org/b.raw"],
    "comment[fraction identifier]": ["1", "1"],
    "comment[dissociation method]": ["NT=HCD;AC=MS:1000422"] * 2,
    "comment[collision energy]": ["30 NCE"] * 2,
    "comment[modification parameters]": ["NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable"] * 2,
    "comment[sdrf version]": ["v2.0.0"] * 2,
    "comment[sdrf annotation tool]": ["NT=sdrf-pi;VV=v0.1.0"] * 2,
    "factor value[disease]": ["normal", "breast cancer"],
}


@pytest.fixture
def check(tmp_path):
    def run(changes=None, drop=()):
        columns = {name: values for name, values in {**CLEAN, **(changes or {})}.items() if name not in drop}
        lines = ["\t".join(columns), *("\t".join(row) for row in zip(*columns.values(), strict=True))]
        path = tmp_path / "x.sdrf.tsv"
        path.write_text("\n".join(lines) + "\n")
        return findings(path)

    return run


def test_clean_file_has_no_findings(check):
    assert check() == []


@pytest.mark.parametrize(
    ("changes", "drop", "expected"),
    [
        ({"comment[protocol]": ["DTT, then 10% GELFrEE."] * 2}, (), "comment[protocol]"),
        ({}, ("factor value[disease]",), "no factor value column"),
        ({}, ("characteristics[disease]",), "no characteristics[disease]"),
        ({"factor value[disease]": ["normal", "not applicable"]}, (), "differs from characteristics[disease] on 1"),
        ({"comment[modification parameters]": ["NT=Acetyl;AC=UNIMOD:1;TA=K"] * 2}, (), "MT=Variable or MT=Fixed"),
        ({"comment[modification parameters]": ["NT=Acetyl;TA=K;MT=annotated"] * 2}, (), "MT=Variable or MT=Fixed"),
        ({"comment[fraction identifier]": ["1", "2"]}, (), "comment[fractionation method]"),
        ({"comment[dissociation method]": ["not available"] * 2}, (), "comment[dissociation method]"),
        ({"comment[dissociation method]": ["NT=HCD;AC=PRIDE:0000590"] * 2}, (), "AC=MS:1000422"),
        ({"comment[collision energy]": ["30% NCE"] * 2}, (), "comment[collision energy]"),
        ({"comment[file uri]": ["https://x.org/a.raw"] * 2}, (), "differs from comment[data file] on 1 rows"),
        ({"comment[sdrf annotation tool]": ["pi v1.8.0"] * 2}, (), "comment[sdrf annotation tool]"),
        ({"comment[sdrf annotation tool]": ["manual curation"] * 2}, (), "comment[sdrf annotation tool]"),
        ({"comment[sdrf version]": ["v1.1.0"] * 2}, (), "comment[sdrf version]"),
        ({"characteristics[organism part]": ["Blood plasma", "blood plasma"]}, (), "mixed case"),
    ],
)
def test_each_reported_defect_is_found(check, changes, drop, expected):
    assert [finding for finding in check(changes, drop) if expected in finding]


def test_file_without_file_uri_column_has_no_findings(check):
    assert check(drop=("comment[file uri]",)) == []


def test_independent_samples_may_not_share_a_replicate_number(check):
    same_group = {"characteristics[disease]": ["normal"] * 2, "factor value[disease]": ["normal"] * 2}
    assert any("patient1 and patient2" in finding for finding in check(same_group))


def test_two_preparations_of_one_individual_may_share_a_replicate_number(check):
    same_person = {
        "characteristics[disease]": ["normal"] * 2,
        "factor value[disease]": ["normal"] * 2,
        "characteristics[individual]": ["p1", "p1"],
    }
    assert not any("biological replicate" in finding for finding in check(same_person))
