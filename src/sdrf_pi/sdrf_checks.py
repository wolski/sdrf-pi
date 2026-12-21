"""Checks for defects that maintainers reported on our SDRFs and that the official validator accepts.

Usage: ``sdrf-review-checks FILE.sdrf.tsv``. Prints one line per finding; exits 1 when there are any.
Standard library only: the image runs this file on its own, without the sdrf_pi package.
"""

import csv
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

MISSING = {"not available", "not applicable", ""}
UNNUMBERED_REPLICATES = MISSING | {"pooled"}
PROSE_LENGTH = 120
FACTOR = re.compile(r"factor value\[(.+)\]")


class Sdrf:
    """Rows of one SDRF, with access to repeated columns."""

    def __init__(self, header: list[str], rows: list[list[str]]):
        self.rows = rows
        self.positions: dict[str, list[int]] = {}
        for position, name in enumerate(header):
            self.positions.setdefault(name.strip().lower(), []).append(position)

    @classmethod
    def read(cls, path: Path) -> "Sdrf":
        with path.open(encoding="utf-8", newline="") as handle:
            header, *rows = csv.reader(handle, delimiter="\t")
        return cls(header, [row for row in rows if any(row)])

    def __contains__(self, column: str) -> bool:
        return column in self.positions

    def column(self, name: str) -> list[str]:
        """Values of the first column with this name, one per row."""
        position = self.positions[name][0]
        return [row[position] for row in self.rows]

    def values(self, name: str) -> set[str]:
        """Distinct values over every repeat of a column; empty when the column is absent."""
        return {row[position] for position in self.positions.get(name, []) for row in self.rows}

    @property
    def factors(self) -> dict[str, str]:
        return {name: match[1] for name in self.positions if (match := FACTOR.fullmatch(name))}


def prose(sdrf: Sdrf) -> Iterator[str]:
    if "comment[protocol]" in sdrf:
        yield "comment[protocol]: not an SDRF term; move each fact to its typed column, the rest to the report"
    for name in sdrf.positions:
        longest = max((len(value) for value in sdrf.values(name)), default=0)
        if name != "comment[protocol]" and longest > PROSE_LENGTH and "uri]" not in name:
            yield f"{name}: value of {longest} characters; one column holds one fact"


def factors(sdrf: Sdrf) -> Iterator[str]:
    if not sdrf.factors:
        yield "no factor value column: add the compared variable, or state in the report that the runs compare nothing"
    for name, variable in sdrf.factors.items():
        source = next((c for c in (f"characteristics[{variable}]", f"comment[{variable}]") if c in sdrf), None)
        if source is None:
            yield f"{name}: no characteristics[{variable}] or comment[{variable}] column to mirror"
        else:
            differing = sum(a != b for a, b in zip(sdrf.column(name), sdrf.column(source), strict=True))
            if differing:
                yield f"{name}: differs from {source} on {differing} rows"
        if len(sdrf.rows) > 1 and len(sdrf.values(name)) == 1:
            yield f"{name}: constant, so it is not a compared variable"


def replicates(sdrf: Sdrf) -> Iterator[str]:
    column = "characteristics[biological replicate]"
    if column not in sdrf:
        return
    individuals = sdrf.column("characteristics[individual]") if "characteristics[individual]" in sdrf else None
    factor_columns = [sdrf.column(name) for name in sdrf.factors]
    groups: dict[tuple[str, ...], dict[str, str]] = defaultdict(dict)
    for index, (source, replicate) in enumerate(zip(sdrf.column("source name"), sdrf.column(column), strict=True)):
        if replicate.lower() not in UNNUMBERED_REPLICATES:
            individual = individuals[index] if individuals else ""
            key = (replicate, *(values[index] for values in factor_columns))
            groups[key][source] = source if individual.lower() in UNNUMBERED_REPLICATES else individual
    shared = [sorted(sources) for sources in groups.values() if len(set(sources.values())) > 1]
    if shared:
        yield (
            f"{column}: {len(shared)} replicate numbers are shared by different samples of one factor group, "
            f"e.g. {shared[0][0]} and {shared[0][1]}"
        )


def modifications(sdrf: Sdrf) -> Iterator[str]:
    column = "comment[modification parameters]"
    invalid = sorted(
        value
        for value in sdrf.values(column)
        if value.lower() not in MISSING and not re.search(r"(^|;)MT=(Variable|Fixed)(;|$)", value)
    )
    if invalid:
        yield f"{column}: converters need MT=Variable or MT=Fixed, e.g. {invalid[0]}"


def acquisition(sdrf: Sdrf) -> Iterator[str]:
    fractions = sdrf.values("comment[fraction identifier]") - MISSING - {"1"}
    if fractions and not sdrf.values("comment[fractionation method]") - MISSING:
        yield "comment[fractionation method]: missing although fraction identifiers go above 1"
    dissociation = sdrf.values("comment[dissociation method]")
    if not dissociation - MISSING:
        yield "comment[dissociation method]: missing; read it from the RAW method or the instrument's only mode"
    if any(re.search(r"AC=(PRIDE:0000590|MS:1002481)\b", value) for value in dissociation):
        yield "comment[dissociation method]: HCD is AC=MS:1000422; the spec forbids PRIDE:0000590 and MS:1002481"
    if any("%" in value for value in sdrf.values("comment[collision energy]")):
        yield "comment[collision energy]: write '30 NCE', not '30% NCE'"
    for level in ("ms1", "ms2"):
        column = f"comment[{level} resolution]"
        if any(value.isdigit() for value in sdrf.values(column)):
            yield f"{column}: add the reference, e.g. '120000 at 200m/z'"


def preparation(sdrf: Sdrf) -> Iterator[str]:
    top_down = any("NT=top-down" in value for value in sdrf.values("comment[sdrf template]"))
    if top_down and sdrf.values("comment[cleavage agent details]") - {"not applicable"}:
        yield "comment[cleavage agent details]: intact proteins take 'not applicable'"
    alkylated = any(
        re.search(r"NT=(Carbamidomethyl|Methylthio)\b", value)
        for value in sdrf.values("comment[modification parameters]")
    )
    for column in ("comment[reduction reagent]", "comment[alkylation reagent]"):
        if alkylated and not sdrf.values(column) - MISSING:
            yield f"{column}: missing although the search has a cysteine alkylation; check the methods"


def files(sdrf: Sdrf) -> Iterator[str]:
    # The templates do not define comment[file uri] and sdrf-tools build refuses it, although the spec README lists it.
    if "comment[file uri]" not in sdrf:
        return
    pairs = zip(sdrf.column("comment[data file]"), sdrf.column("comment[file uri]"), strict=True)
    wrong = sum(uri.lower() not in MISSING and uri.rsplit("/", 1)[-1] != name for name, uri in pairs)
    if wrong:
        yield f"comment[file uri]: last path segment differs from comment[data file] on {wrong} rows"


def provenance(sdrf: Sdrf) -> Iterator[str]:
    if sdrf.values("comment[sdrf version]") != {"v2.0.0"}:
        yield "comment[sdrf version]: declare v2.0.0 and current template versions"
    tools = sdrf.values("comment[sdrf annotation tool]")
    if not tools or any(not re.fullmatch(r"NT=[^;]+;VV=v\S+", tool) for tool in tools):
        yield "comment[sdrf annotation tool]: write NT=<tool>;VV=v<version>, 'manual curation' only for hand-made files"


def spelling(sdrf: Sdrf) -> Iterator[str]:
    for name in sdrf.positions:
        if name.startswith(("characteristics[", "factor value[")):
            spellings = defaultdict(set)
            for value in sdrf.values(name):
                spellings[value.lower()].add(value)
            for variants in spellings.values():
                if len(variants) > 1:
                    yield f"{name}: mixed case {sorted(variants)}"


CHECKS = (prose, factors, replicates, modifications, acquisition, preparation, files, provenance, spelling)


def findings(path: Path) -> list[str]:
    """Return every finding for one SDRF file."""
    sdrf = Sdrf.read(path)
    return [finding for check in CHECKS for finding in check(sdrf)]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: sdrf-review-checks FILE.sdrf.tsv", file=sys.stderr)
        return 2
    found = findings(Path(sys.argv[1]))
    print("\n".join(found) if found else "no findings")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
