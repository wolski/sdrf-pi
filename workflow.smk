# One container per annotation and per review; see README.md for the environment variables.
#   uv run snakemake -s workflow.smk -j 4 --resources qwen=1 deepseek=1
# A failed or timed-out agent run still writes result.json, so the workflow goes on.
import os


configfile: "config/pilot.yaml"


ROOT = os.environ["SDRF_PI_RUN_ROOT"]
RUN = f"{ROOT}/runs/{config['run_name']}"
CONFIG = workflow.configfiles[0]
MODELS = list(config["models"])
DATASETS = config["datasets"]
REPAIR = config.get("repair_annotators", [])


def slots(model_key, endpoint):
    """1 when the model runs on this endpoint, else 0: limits concurrent jobs per endpoint."""
    return 1 if config["models"][model_key]["endpoint"] == endpoint else 0


wildcard_constraints:
    accession=r"[A-Z]{3}\d+",
    model="|".join(MODELS),
    annotator="|".join(MODELS),
    stage="annotate|repair",


rule all:
    input:
        f"{RUN}/summary.tsv",


rule stage:
    output:
        f"{ROOT}/inputs/{{accession}}/.staged",
    shell:
        "sdrf-pi --config {CONFIG} stage {wildcards.accession}"


rule annotate:
    input:
        rules.stage.output,
    output:
        f"{RUN}/annotate/{{model}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(wc.model, "qwen"),
        deepseek=lambda wc: slots(wc.model, "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG} annotate {wildcards.model} {wildcards.accession}"


rule review:
    input:
        f"{RUN}/annotate/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/review/{{annotator}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(config["reviewer_of"][wc.annotator], "qwen"),
        deepseek=lambda wc: slots(config["reviewer_of"][wc.annotator], "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG} review {wildcards.annotator} {wildcards.accession}"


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
        "sdrf-pi --config {CONFIG} repair {wildcards.annotator} {wildcards.accession}"


rule rereview:
    input:
        f"{RUN}/repair/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/rereview/{{annotator}}/{{accession}}/result.json",
    resources:
        qwen=lambda wc: slots(config["reviewer_of"][wc.annotator], "qwen"),
        deepseek=lambda wc: slots(config["reviewer_of"][wc.annotator], "deepseek"),
    shell:
        "sdrf-pi --config {CONFIG} rereview {wildcards.annotator} {wildcards.accession}"


# pass, pass_after_repair, conflict or incomplete; a conflict goes to a judge.
rule outcome:
    input:
        f"{RUN}/rereview/{{annotator}}/{{accession}}/result.json",
    output:
        f"{RUN}/outcome/{{annotator}}/{{accession}}.json",
    shell:
        "sdrf-pi --config {CONFIG} outcome {wildcards.annotator} {wildcards.accession}"


rule reference:
    output:
        f"{ROOT}/reference/{{accession}}/.fetched",
    shell:
        "sdrf-pi --config {CONFIG} reference {wildcards.accession}"


rule compare:
    input:
        f"{RUN}/{{stage}}/{{model}}/{{accession}}/result.json",
        f"{ROOT}/reference/{{accession}}/.fetched",
    output:
        f"{RUN}/compare/{{stage}}/{{model}}/{{accession}}.json",
    shell:
        "sdrf-pi --config {CONFIG} compare {wildcards.stage} {wildcards.model} {wildcards.accession}"


rule summary:
    input:
        expand(f"{RUN}/compare/annotate/{{model}}/{{accession}}.json", model=MODELS, accession=DATASETS),
        expand(f"{RUN}/review/{{annotator}}/{{accession}}/result.json", annotator=MODELS, accession=DATASETS),
        expand(f"{RUN}/outcome/{{annotator}}/{{accession}}.json", annotator=REPAIR, accession=DATASETS),
        expand(f"{RUN}/compare/repair/{{model}}/{{accession}}.json", model=REPAIR, accession=DATASETS),
    output:
        f"{RUN}/summary.tsv",
    shell:
        "sdrf-pi --config {CONFIG} summary"
