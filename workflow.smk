# One container per annotation and per review; see README.md for the environment variables.
#   uv run snakemake -s workflow.smk -j 4 --resources qwen=1 deepseek=1
# A failed or timed-out agent run still writes result.json, so the workflow goes on.
from pathlib import Path

from snakemake.exceptions import WorkflowError

from sdrf_pi.settings import Settings


if not workflow.configfiles:
    configfile: "config/pilot.yaml"

if len(workflow.configfiles) != 1:
    raise WorkflowError("Pass one complete run YAML file with --configfile.")

CONFIG = Path(workflow.configfiles[0])
SETTINGS = Settings.load(CONFIG)
if config != SETTINGS.config:
    raise WorkflowError("Set run options in the YAML file so the workflow and sdrf-pi use the same settings.")

ROOT = SETTINGS.run_root
RUN = SETTINGS.run_dir
ANNOTATORS = SETTINGS.annotators
DATASETS = config["datasets"]
REPAIR = SETTINGS.repair_annotators


def slots(model_key, endpoint):
    """1 when the model runs on this endpoint, else 0: limits concurrent jobs per endpoint."""
    return 1 if config["models"][model_key]["endpoint"] == endpoint else 0


wildcard_constraints:
    accession=r"[A-Z]{3}\d+",
    model="|".join(ANNOTATORS),
    annotator="|".join(ANNOTATORS),
    stage="annotate|repair",


rule all:
    input:
        f"{RUN}/summary.tsv",


rule stage:
    output:
        f"{ROOT}/inputs/{{accession}}/.staged",
    shell:
        "sdrf-pi --config {CONFIG:q} stage {wildcards.accession}"


rule annotate:
    input:
        rules.stage.output,
    output:
        f"{RUN}/annotate/{{model}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(wc.model, "qwen"),
        deepseek=lambda wc: slots(wc.model, "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG:q} annotate {wildcards.model} {wildcards.accession}"


rule review:
    input:
        f"{RUN}/annotate/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/review/{{annotator}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(config["reviewer_of"][wc.annotator], "qwen"),
        deepseek=lambda wc: slots(config["reviewer_of"][wc.annotator], "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG:q} review {wildcards.annotator} {wildcards.accession}"


# After a FAIL the annotator fixes or rebuts each finding; a job with nothing to do writes
# result.json with status not_needed and starts no container.
rule repair:
    input:
        f"{RUN}/review/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/repair/{{annotator}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(wc.annotator, "qwen"),
        deepseek=lambda wc: slots(wc.annotator, "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG:q} repair {wildcards.annotator} {wildcards.accession}"


rule rereview:
    input:
        f"{RUN}/repair/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/rereview/{{annotator}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(config["reviewer_of"][wc.annotator], "qwen"),
        deepseek=lambda wc: slots(config["reviewer_of"][wc.annotator], "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG:q} rereview {wildcards.annotator} {wildcards.accession}"


# pass, pass_after_repair, conflict or incomplete; a conflict goes to a judge.
rule outcome:
    input:
        f"{RUN}/rereview/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/outcome/{{annotator}}/{{accession}}.json",
    shell:
        "sdrf-pi --config {CONFIG:q} outcome {wildcards.annotator} {wildcards.accession}"


if SETTINGS.reference_repository:
    rule reference:
        output:
            f"{ROOT}/reference/{{accession}}/.fetched",
        shell:
            "sdrf-pi --config {CONFIG:q} reference {wildcards.accession}"


    rule compare:
        input:
            f"{RUN}/{{stage}}/{{model}}/{{accession}}/result.json",
            f"{ROOT}/reference/{{accession}}/.fetched",
        output:
            f"{RUN}/compare/{{stage}}/{{model}}/{{accession}}.json",
        shell:
            "sdrf-pi --config {CONFIG:q} compare {wildcards.stage} {wildcards.model} {wildcards.accession}"


rule summary:
    input:
        reviews=expand(f"{RUN}/review/{{annotator}}/{{accession}}/result.json", annotator=ANNOTATORS, accession=DATASETS),
        outcomes=expand(f"{RUN}/outcome/{{annotator}}/{{accession}}.json", annotator=REPAIR, accession=DATASETS),
        comparisons=expand(
            [f"{RUN}/compare/annotate/{{model}}/{{accession}}.json", f"{RUN}/compare/repair/{{repair}}/{{accession}}.json"],
            model=ANNOTATORS,
            repair=REPAIR,
            accession=DATASETS,
        ) if SETTINGS.reference_repository else [],
    output:
        f"{RUN}/summary.tsv",
    shell:
        "sdrf-pi --config {CONFIG:q} summary"
