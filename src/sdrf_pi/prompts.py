"""Requests handed to pi: annotation, repair after an external FAIL, and external review."""

from pathlib import Path

SKILLS = "/opt/sdrf-skills/skills"
EVIDENCE_REVIEW = Path(__file__).with_name("evidence-review.md").read_text(encoding="utf-8").strip()


def annotate(accession: str) -> str:
    """Return the annotation request for one dataset."""
    return f"""Annotate {accession} as an SDRF with the sdrf-annotate skill. Read {SKILLS}/sdrf-annotate/SKILL.md first and follow it.

- Unattended mode (SDRF_UNATTENDED=1): never ask a question; take the unattended defaults.
- existing annotation: reannotate. Do not look up, download or read any existing SDRF for {accession}: not the community repository, not `sdrf-tools curated`, not SDRF or experimental-design files in the PRIDE deposit.
- An external reviewer runs sdrf-adversarial-review in a fresh context as a separate pipeline task. Use the External reviewer hand-off of Step 9.5; do not dispatch a review yourself.
- Working directory: /job/work. Write {accession}.sdrf.tsv, {accession}.validation.txt, {accession}.evidence.json and {accession}.report.md there, and keep every evidence file the manifest cites under /job/work.
- Before the hand-off run `sdrf-review-checks {accession}.sdrf.tsv`. Fix each finding, or explain in {accession}.report.md with the evidence why the file is right.
- Result files deposited with the dataset are read-only under /data/{accession}; inspect them where they help (run names, sample names, labels, fractions).

{EVIDENCE_REVIEW}
"""


def repair(accession: str) -> str:
    """Return the request that repairs one annotation after an external FAIL."""
    return f"""Repair your SDRF for {accession} after an external review returned FAIL. Use the sdrf-annotate skill. Read {SKILLS}/sdrf-annotate/SKILL.md first and follow it.

- Unattended mode (SDRF_UNATTENDED=1): never ask a question; take the unattended defaults.
- /job/work holds your own earlier annotation: samples.tsv, technical.tsv, runs.tsv, evidence/, {accession}.evidence.json, {accession}.validation.txt, {accession}.report.md. Continue from these files; do not start over.
- existing annotation: reannotate. Do not look up, download or read any existing SDRF for {accession}: not the community repository, not `sdrf-tools curated`, not SDRF or experimental-design files in the PRIDE deposit.
- The external reviewer's report is /review/{accession}.review.json. For every finding of severity blocker or important, do one of two things:
  - fix it: change the value in samples.tsv, technical.tsv or runs.tsv, rebuild (Step 6), validate again (Step 9), run `sdrf-review-checks {accession}.sdrf.tsv` and update the evidence manifest; never edit {accession}.sdrf.tsv directly
  - rebut it: when the sources contradict the finding, give that counter-evidence with its source path or URL
- Fix minor findings only when the fix is clearly right and cheap.
- Write /job/{accession}.repair.json (outside /job/work): {{"findings": [{{"index": <position of the finding in the report's findings list, from 0>, "severity": "<severity>", "action": "fixed" or "rebutted", "evidence": "<what you changed, or the counter-evidence and its source>"}}]}}, one entry per blocker or important finding.
- Another external reviewer reviews the rebuilt SDRF in a fresh context. Use the External reviewer hand-off of Step 9.5 again; do not dispatch a review yourself.
- Result files deposited with the dataset are read-only under /data/{accession}.

{EVIDENCE_REVIEW}
"""


def review(accession: str) -> str:
    """Return the external review request for one annotation."""
    return f"""You are the external reviewer of the SDRF for {accession}. Use the sdrf-adversarial-review skill. Read {SKILLS}/sdrf-adversarial-review/SKILL.md first and follow it.

- This is a fresh, separate pipeline task; you have no access to the producer's transcript.
- Current annotation requirements for this dataset:
---
{annotate(accession)}---
- Artifact: /artifact/{accession}.sdrf.tsv
- Evidence manifest: /artifact/{accession}.evidence.json
- Validation output: /artifact/{accession}.validation.txt
- Spec root: /opt/sdrf-skills/spec (revision as bundled in this image)
- Evidence files the manifest cites are under /artifact (read-only).
- Apply the evidence requirements in the quoted request independently. In the review report, give the exact filename coverage for run-level claims in `source_evidence` and explain any mismatch or uncovered claim. A run-level value (collision energy, dates, resolution, scan settings) written for files whose header nobody read is an important finding, even when the report names the coverage. Read the headers of some of those files yourself and report every difference.
- Run `sdrf-review-checks /artifact/{accession}.sdrf.tsv` and read /artifact/{accession}.report.md. Report each finding the report does not explain with evidence, severity important.
- Do not look up, download or read any existing SDRF for {accession} from any repository.
- Write the review report JSON to /job/work/{accession}.review.json; check it with `sdrf-tools schema-check`. Do not run review_gate approve.
"""
