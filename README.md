# sdrf-pi

Run bigbio's [sdrf-skills](https://github.com/bigbio/sdrf-skills) with the [pi](https://www.npmjs.com/package/@earendil-works/pi-coding-agent) coding agent against local, OpenAI-compatible model servers. Every annotation and every review runs in its own Docker container that sees only the folders it needs.

## Codex skills

Initialize the project-local skill bundle after cloning. Codex discovers the four linked skills in `.agents/skills` from this checkout, and [AGENTS.md](AGENTS.md) identifies the review and contribution workflows.

```bash
git submodule update --init --recursive .agents/sdrf-skills
```

To verify the local review tools and their bundled specification, run from the project root:

```bash
uv run --no-project --python 3.12 --with-editable .agents/sdrf-skills sdrf-tools doctor
```

The [project evidence guide](src/sdrf_pi/evidence-review.md) is shared by Codex and the campaign job requests. The Docker build applies the [local skill patch](skills/sdrf-skills-local.patch) to the pinned BigBio image, so its skill entry points also use the guide.

## How a run works

- `stage`: hard-links a dataset's deposited result files into the run's inputs, leaving out every SDRF file
- `annotate`: one container per dataset and model runs `sdrf-annotate` unattended, with the review handed to an external reviewer
- `review`: a second model runs `sdrf-adversarial-review` on that annotation in a fresh container
- `repair`: after a FAIL, the annotator gets a copy of its work folder and the review report, and fixes or rebuts each blocker and important finding (`repair_annotators` in the config)
- `rereview`: the reviewer model reviews the repaired SDRF in a fresh container, without the rebuttals
- `outcome`: `pass`, `pass_after_repair`, `conflict` or `incomplete`; a conflict record (`outcome/<annotator>/<accession>.json`) lists both reviews' findings and the repair's actions for a judge
- `reference` and `compare`: when `reference_repository` is set, fetch the curated SDRF on the host and compare rows and columns for the annotation and for the repair
- `summary`: one row per dataset and annotating model

Containers:

- Writable: the job's own folder only, mounted at `/job`
- Read-only: the staged inputs at `/data/<accession>`, the annotation at `/artifact` for reviews
- Blocked: the GitHub hosts in `block_hosts` resolve to 127.0.0.1, so an annotator cannot fetch the curated SDRF it is compared against
- No git credentials; contributing an SDRF is a separate, manual step

## Image

`Dockerfile` adds Node 22, pi 1.8.0, `ripgrep`, `fd`, `duckdb`, `miller`, `sqlite3`, `xmllint`, `7zip`, `uv` and Python `polars`, `pyarrow`, `openpyxl` to bigbio's sdrf-skills image. bigbio publishes that image for amd64 only, so `sdrf-pi build` builds it natively from a pinned commit first:

```bash
uv run sdrf-pi build
```

## Environment

| Variable | Meaning |
| --- | --- |
| `SDRF_PI_RUN_ROOT` | read-write folder for inputs, runs, references and builds |
| `SDRF_PI_DATA_ROOTS` | colon-separated folders with one `<accession>/` folder per dataset; same file system as the run root |
| `SDRF_PI_MODELS_JSON` | pi provider file naming the model endpoints |
| `SDRF_PI_IMAGE` | image tag, default `sdrf-pi:latest` |

The runner itself uses uv and the Docker client on the host, and both write to `$HOME` by default. To keep every file under the run root, set:

```bash
export UV_CACHE_DIR=$SDRF_PI_RUN_ROOT/uv/cache
export UV_PYTHON_INSTALL_DIR=$SDRF_PI_RUN_ROOT/uv/python
export UV_PYTHON_BIN_DIR=$SDRF_PI_RUN_ROOT/uv/bin
export UV_PROJECT_ENVIRONMENT=$SDRF_PI_RUN_ROOT/uv/venv
export UV_NO_MODIFY_PATH=1
export DOCKER_CONFIG=$SDRF_PI_RUN_ROOT/docker
export XDG_CACHE_HOME=$SDRF_PI_RUN_ROOT/xdg/cache
export XDG_DATA_HOME=$SDRF_PI_RUN_ROOT/xdg/data
export XDG_STATE_HOME=$SDRF_PI_RUN_ROOT/xdg/state
```

A provider file for the local servers. Without `maxTokens` pi stops a reply at 16384 tokens, which cuts a long review off before it writes its report:

```json
{
  "providers": {
    "local-qwen": {
      "name": "Local Qwen",
      "baseUrl": "http://gpu-host.example.org:8002/v1",
      "api": "openai-completions",
      "apiKey": "none",
      "models": [{"id": "Qwen/Qwen4-35B-A3B-FP8", "name": "qwen4", "contextWindow": 1048576, "maxTokens": 65536}]
    }
  }
}
```

## Running

```bash
uv sync
uv run snakemake -s workflow.smk -j 4 --resources qwen=1 deepseek=1
```

[config/pilot.yaml](config/pilot.yaml) lists the datasets, the models, which model reviews which, the blocked hosts and the timeout. Results land under `$SDRF_PI_RUN_ROOT/runs/<run_name>/`; each job folder keeps the request, the pi event log, the pi session and `result.json`.

To run the 152 PRIDE plasma datasets in [config/full.yaml](config/full.yaml):

```bash
uv run snakemake -s workflow.smk --configfile config/full.yaml -j 4 --resources qwen=1 deepseek=1
```

Use a single run YAML file. `annotators` selects which models create annotations and defaults to every model in `models`. The full run uses Qwen to annotate and repair, with DeepSeek reviewing both stages. It omits `reference_repository`, so the summary leaves the comparison columns blank.

## Checks

```bash
make check
```
