"""Run settings: the YAML run config plus host-specific paths from environment variables.

Host names and paths stay out of the repository; they come from:

- ``SDRF_PI_RUN_ROOT``: read-write folder for inputs, runs, references and image builds
- ``SDRF_PI_DATA_ROOTS``: colon-separated folders holding one ``<accession>/`` folder per dataset
- ``SDRF_PI_MODELS_JSON``: pi provider file (``models.json``) naming the local model endpoints
- ``SDRF_PI_IMAGE``: image tag to build and run, default ``sdrf-pi:latest``
"""

import os
from dataclasses import dataclass
from pathlib import Path

import yaml


class SdrfPiError(Exception):
    """A run cannot proceed: missing setting, dataset or file."""


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SdrfPiError(f"environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Settings:
    """One run config and the environment it runs in."""

    config: dict
    config_path: Path

    @classmethod
    def load(cls, config_path: Path) -> "Settings":
        return cls(config=yaml.safe_load(config_path.read_text()), config_path=config_path)

    @property
    def run_root(self) -> Path:
        return Path(_env("SDRF_PI_RUN_ROOT"))

    @property
    def data_roots(self) -> list[Path]:
        return [Path(part) for part in _env("SDRF_PI_DATA_ROOTS").split(":") if part]

    @property
    def models_json(self) -> Path:
        return Path(_env("SDRF_PI_MODELS_JSON"))

    @property
    def image(self) -> str:
        return os.environ.get("SDRF_PI_IMAGE", "sdrf-pi:latest")

    @property
    def run_name(self) -> str:
        return self.config["run_name"]

    @property
    def run_dir(self) -> Path:
        return self.run_root / "runs" / self.run_name

    def inputs_dir(self, accession: str) -> Path:
        return self.run_root / "inputs" / accession

    def annotate_dir(self, model_key: str, accession: str) -> Path:
        return self.run_dir / "annotate" / model_key / accession

    def review_dir(self, annotator: str, accession: str) -> Path:
        return self.run_dir / "review" / annotator / accession

    def repair_dir(self, annotator: str, accession: str) -> Path:
        return self.run_dir / "repair" / annotator / accession

    def rereview_dir(self, annotator: str, accession: str) -> Path:
        return self.run_dir / "rereview" / annotator / accession

    def outcome_file(self, annotator: str, accession: str) -> Path:
        return self.run_dir / "outcome" / annotator / f"{accession}.json"

    def reference_dir(self, accession: str) -> Path:
        return self.run_root / "reference" / accession

    def compare_file(self, stage: str, model_key: str, accession: str) -> Path:
        return self.run_dir / "compare" / stage / model_key / f"{accession}.json"

    def pi_model(self, model_key: str) -> str:
        return self.config["models"][model_key]["model"]

    def reviewer_of(self, annotator: str) -> str:
        return self.config["reviewer_of"][annotator]

    @property
    def annotators(self) -> list[str]:
        return list(self.config.get("annotators", self.config["models"]))

    @property
    def reference_repository(self) -> str | None:
        return self.config.get("reference_repository")

    @property
    def repair_annotators(self) -> list[str]:
        return self.config.get("repair_annotators", [])
