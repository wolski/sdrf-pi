from pathlib import Path

import yaml

from sdrf_pi.jobs import docker_command, stage
from sdrf_pi.settings import Settings

CONFIG = Path(__file__).resolve().parents[1] / "config" / "pilot.yaml"


def test_docker_command_mounts_read_only_and_blocks_hosts(monkeypatch, tmp_path):
    monkeypatch.setenv("SDRF_PI_IMAGE", "sdrf-pi:test")
    settings = Settings(config=yaml.safe_load(CONFIG.read_text()), config_path=CONFIG)
    command = docker_command(settings, tmp_path / "job", "c1", [(tmp_path / "in", "/data/PXD1")], ["pi", "--version"])
    assert command[command.index("--volume") + 1] == f"{tmp_path / 'job'}:/job"
    assert f"{tmp_path / 'in'}:/data/PXD1:ro" in command
    assert "raw.githubusercontent.com:127.0.0.1" in command
    assert command[-3:] == ["sdrf-pi:test", "pi", "--version"]


def test_stage_links_files_and_leaves_out_sdrf(monkeypatch, tmp_path):
    data = tmp_path / "data"
    (data / "PXD1" / "sub").mkdir(parents=True)
    (data / "PXD1" / "proteinGroups.txt").write_text("x")
    (data / "PXD1" / "sub" / "report.tsv").write_text("y")
    (data / "PXD1" / "PXD1_community_annotated.sdrf.tsv").write_text("answer")
    monkeypatch.setenv("SDRF_PI_RUN_ROOT", str(tmp_path / "root"))
    monkeypatch.setenv("SDRF_PI_DATA_ROOTS", f"{tmp_path / 'missing'}:{data}")
    settings = Settings(config=yaml.safe_load(CONFIG.read_text()), config_path=CONFIG)
    target = stage(settings, "PXD1")
    names = sorted(path.relative_to(target).as_posix() for path in target.rglob("*") if path.is_file())
    assert names == [".staged", "proteinGroups.txt", "sub/report.tsv"]
    assert (target / "proteinGroups.txt").stat().st_ino == (data / "PXD1" / "proteinGroups.txt").stat().st_ino
