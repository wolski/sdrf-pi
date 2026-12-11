"""Image build, input staging, and one container per annotation, review or repair."""

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from sdrf_pi import prompts
from sdrf_pi.settings import SdrfPiError, Settings

BIGBIO_REPOSITORY = "https://github.com/bigbio/sdrf-skills"
BIGBIO_COMMIT = "0dac9ea6c4e9676975cc3f80b795523413008477"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

# Files an annotator must not see in the staged inputs: deposited or community SDRFs.
SDRF_NAME = re.compile(r"sdrf", re.IGNORECASE)


def build(settings: Settings, commit: str) -> None:
    """Build bigbio's sdrf-skills image natively from ``commit``, then this image on top of it."""
    source = settings.run_root / "build" / f"sdrf-skills-{commit[:12]}"
    if not source.exists():
        subprocess.run(["git", "clone", BIGBIO_REPOSITORY, str(source)], check=True)
        subprocess.run(["git", "-C", str(source), "checkout", commit], check=True)
        subprocess.run(["git", "-C", str(source), "submodule", "update", "--init", "--recursive"], check=True)
    base = f"sdrf-skills:{commit[:12]}"
    subprocess.run(["docker", "build", "--build-arg", f"VERSION={commit[:12]}", "-t", base, str(source)], check=True)
    subprocess.run(
        ["docker", "build", "--build-arg", f"SDRF_SKILLS_IMAGE={base}", "-t", settings.image, str(REPOSITORY_ROOT)],
        check=True,
    )


def stage(settings: Settings, accession: str) -> Path:
    """Hard-link a dataset's deposited files into the run's inputs, leaving out SDRF files.

    Hard links cost no space but need the inputs on the same file system as the data roots.
    """
    source = next((root / accession for root in settings.data_roots if (root / accession).is_dir()), None)
    if source is None:
        raise SdrfPiError(f"{accession}: no folder under {settings.data_roots}")
    target = settings.inputs_dir(accession)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for path in sorted(source.rglob("*")):
        if path.is_file() and not SDRF_NAME.search(path.name):
            destination = target / path.relative_to(source)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.link(path, destination)
    (target / ".staged").touch()
    return target


def docker_command(
    settings: Settings, job: Path, container: str, mounts: list[tuple[Path, str]], argv: list[str]
) -> list[str]:
    """Return the ``docker run`` command of one job.

    The job folder is the only writable mount; every other mount is read-only. Blocked hosts
    resolve to 127.0.0.1 inside the container.
    """
    command = [
        "docker", "run", "--rm", "--name", container,
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--env", "HOME=/job/home",
        "--workdir", "/job/work",
        "--volume", f"{job}:/job",
    ]  # fmt: skip
    for host in settings.config.get("block_hosts", []):
        command += ["--add-host", f"{host}:127.0.0.1"]
    for source, target in mounts:
        command += ["--volume", f"{source}:{target}:ro"]
    return [*command, settings.image, *argv]


def run_job(
    settings: Settings,
    job: Path,
    model_key: str,
    request: str,
    skill: str,
    mounts: list[tuple[Path, str]],
    artifact: str,
    seed: Path | None = None,
) -> dict:
    """Run pi once in a fresh container and write ``result.json`` into the job folder.

    ``seed`` is copied in as the starting ``work`` folder. A failed or timed-out run is a
    result, not an error: the workflow goes on with the next job.
    """
    if job.exists():
        shutil.rmtree(job)
    job.mkdir(parents=True)
    if seed is None:
        (job / "work").mkdir()
    else:
        shutil.copytree(seed, job / "work", symlinks=True)
    for sub in ("home", "pi-agent", "sessions"):
        (job / sub).mkdir()
    shutil.copy(settings.models_json, job / "pi-agent" / "models.json")
    (job / "pi-agent" / "settings.json").write_text(json.dumps({"quietStartup": True}))
    (job / "request.txt").write_text(request)
    model = settings.pi_model(model_key)
    container = re.sub(
        r"[^a-z0-9_.-]",
        "-",
        f"sdrf-pi-{settings.run_name}-{job.parent.parent.name}-{job.parent.name}-{job.name}".lower(),
    )
    argv = [
        "pi", "-p", "--mode", "json",
        "--agent-dir", "/job/pi-agent", "--session-dir", "/job/sessions",
        "--model", model, "--skill", f"{prompts.SKILLS}/{skill}",
        request,
    ]  # fmt: skip
    command = docker_command(settings, job, container, mounts, argv)
    started = time.time()
    with open(job / "pi.jsonl", "w") as out, open(job / "pi.stderr", "w") as err:
        try:
            completed = subprocess.run(command, stdout=out, stderr=err, timeout=settings.config["timeout_min"] * 60)
            status, exit_code = ("ok" if completed.returncode == 0 else "failed"), completed.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", container], capture_output=True)
            status, exit_code = "timeout", None
    result = {
        "status": status,
        "exit_code": exit_code,
        "seconds": round(time.time() - started),
        "model_key": model_key,
        "model": model,
        "image": settings.image,
        "artifact": artifact,
        "artifact_present": (job / "work" / artifact).is_file(),
    }
    (job / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def annotate(settings: Settings, model_key: str, accession: str) -> dict:
    """Annotate one dataset with one model."""
    return run_job(
        settings,
        settings.annotate_dir(model_key, accession),
        model_key,
        prompts.annotate(accession),
        "sdrf-annotate",
        [(settings.inputs_dir(accession), f"/data/{accession}")],
        f"{accession}.sdrf.tsv",
    )


def skip(job: Path, status: str, model_key: str) -> dict:
    """Write the ``result.json`` of a job that needs no container, and return it."""
    if job.exists():
        shutil.rmtree(job)
    job.mkdir(parents=True)
    result = {"status": status, "model_key": model_key, "artifact_present": False}
    (job / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def review_verdict(review_job: Path, accession: str) -> str | None:
    """Return the verdict of a review job's report, or None when it wrote none."""
    report = review_job / "work" / f"{accession}.review.json"
    return json.loads(report.read_text()).get("verdict") if report.is_file() else None


def _review(settings: Settings, job: Path, produced: Path, annotator: str, accession: str) -> dict:
    reviewer = settings.reviewer_of(annotator)
    if not (produced / f"{accession}.sdrf.tsv").is_file():
        return skip(job, "no_artifact", reviewer)
    return run_job(
        settings,
        job,
        reviewer,
        prompts.review(accession),
        "sdrf-adversarial-review",
        [(produced, "/artifact"), (settings.inputs_dir(accession), f"/data/{accession}")],
        f"{accession}.review.json",
    )


def review(settings: Settings, annotator: str, accession: str) -> dict:
    """Review one annotation with the annotator's reviewer model."""
    produced = settings.annotate_dir(annotator, accession) / "work"
    return _review(settings, settings.review_dir(annotator, accession), produced, annotator, accession)


def repair(settings: Settings, annotator: str, accession: str) -> dict:
    """After a FAIL, let the annotator fix or rebut each finding, starting from its own work folder."""
    job = settings.repair_dir(annotator, accession)
    review_job = settings.review_dir(annotator, accession)
    if review_verdict(review_job, accession) != "FAIL":
        return skip(job, "not_needed", annotator)
    return run_job(
        settings,
        job,
        annotator,
        prompts.repair(accession),
        "sdrf-annotate",
        [
            (settings.inputs_dir(accession), f"/data/{accession}"),
            (review_job / "work" / f"{accession}.review.json", f"/review/{accession}.review.json"),
        ],
        f"{accession}.sdrf.tsv",
        seed=settings.annotate_dir(annotator, accession) / "work",
    )


def rereview(settings: Settings, annotator: str, accession: str) -> dict:
    """Review a repaired annotation in a fresh context; the reviewer does not see the rebuttals."""
    job = settings.rereview_dir(annotator, accession)
    repaired = settings.repair_dir(annotator, accession)
    if json.loads((repaired / "result.json").read_text())["status"] == "not_needed":
        return skip(job, "not_needed", settings.reviewer_of(annotator))
    return _review(settings, job, repaired / "work", annotator, accession)
