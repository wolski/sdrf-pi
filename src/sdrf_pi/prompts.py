"""Requests handed to pi: one annotation per dataset and model, one external review per annotation."""

SKILLS = "/opt/sdrf-skills/skills"


def annotate(accession: str) -> str:
    """Return the annotation request for one dataset."""
    return f"""Annotate {accession} as an SDRF with the sdrf-annotate skill. Read {SKILLS}/sdrf-annotate/SKILL.md first and follow it.

- Unattended mode (SDRF_UNATTENDED=1): never ask a question; take the unattended defaults.
- existing annotation: reannotate. Do not look up, download or read any existing SDRF for {accession}: not the community repository, not `sdrf-tools curated`, not SDRF or experimental-design files in the PRIDE deposit.
- An external reviewer runs sdrf-adversarial-review in a fresh context as a separate pipeline task. Use the External reviewer hand-off of Step 9.5; do not dispatch a review yourself.
- Working directory: /job/work. Write {accession}.sdrf.tsv, {accession}.validation.txt, {accession}.evidence.json and {accession}.report.md there, and keep every evidence file the manifest cites under /job/work.
- Result files deposited with the dataset are read-only under /data/{accession}; inspect them where they help (run names, sample names, labels, fractions).
"""


def review(accession: str) -> str:
    """Return the external review request for one annotation."""
    return f"""You are the external reviewer of the SDRF for {accession}. Use the sdrf-adversarial-review skill. Read {SKILLS}/sdrf-adversarial-review/SKILL.md first and follow it.

- This is a fresh, separate pipeline task; you have no access to the producer's transcript.
- Original request given to the producer:
---
{annotate(accession)}---
- Artifact: /artifact/{accession}.sdrf.tsv
- Evidence manifest: /artifact/{accession}.evidence.json
- Validation output: /artifact/{accession}.validation.txt
- Spec root: /opt/sdrf-skills/spec (revision as bundled in this image)
- Evidence files the manifest cites are under /artifact (read-only).
- Do not look up, download or read any existing SDRF for {accession} from any repository.
- Write the review report JSON to /job/work/{accession}.review.json; check it with `sdrf-tools schema-check`. Do not run review_gate approve.
"""
