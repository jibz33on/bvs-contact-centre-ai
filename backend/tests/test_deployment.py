"""Private n8n networking and deploy checks use synthetic env files only."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def compose_model() -> dict[str, Any]:
    if not shutil.which("docker"):
        pytest.skip("Docker Compose CLI is not installed")
    result = subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            "-f",
            str(ROOT / "docker-compose.yml"),
            "config",
            "--no-env-resolution",
            "--format",
            "json",
        ],
        env={**os.environ, "SITE_ADDRESS": "example.test"},
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_n8n_publishes_only_loopback_and_only_backend_shares_its_network() -> None:
    services = compose_model()["services"]
    n8n = services["n8n"]
    assert len(n8n["ports"]) == 1
    port = n8n["ports"][0]
    assert port["host_ip"] == "127.0.0.1"
    assert int(port["published"]) == 5679
    assert port["target"] == 5678
    assert port["protocol"] == "tcp"
    private = set(n8n["networks"])
    assert private & set(services["backend"]["networks"])
    assert not private & set(services["web"]["networks"])
    assert n8n["restart"] == "unless-stopped"
    assert any(
        v["target"] == "/home/node/.n8n" and v["type"] == "volume"
        for v in n8n["volumes"]
    )
    assert int(n8n["mem_limit"]) == 768 * 1024 * 1024
    assert n8n["environment"]["NODE_OPTIONS"] == "--max-old-space-size=512"
    assert ":latest" not in n8n["image"] and ":stable" not in n8n["image"]
    assert "N8N_ACK_WEBHOOK_URL" not in services["backend"].get("environment", {})
    assert "n8n" not in (ROOT / "deploy/Caddyfile").read_text().lower()


def test_n8n_does_not_store_customer_payloads_in_execution_history() -> None:
    environment = compose_model()["services"]["n8n"]["environment"]
    for name in ("EXECUTIONS_DATA_SAVE_ON_SUCCESS", "EXECUTIONS_DATA_SAVE_ON_ERROR"):
        assert environment[name] == "none"
    assert environment["EXECUTIONS_DATA_SAVE_MANUAL_EXECUTIONS"] == "false"
    assert environment["EXECUTIONS_DATA_SAVE_ON_PROGRESS"] == "false"


def deploy_fixture(tmp_path: Path) -> dict[str, str]:
    (tmp_path / "deploy").mkdir()
    (tmp_path / "backend").mkdir()
    shutil.copy(ROOT / "deploy/deploy.sh", tmp_path / "deploy/deploy.sh")
    (tmp_path / ".env").write_text("SITE_ADDRESS=example.test\n")
    (tmp_path / "backend/.env").write_text("# Synthetic test settings\n")
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for name in ("docker", "git", "curl"):
        command = binaries / name
        command.write_text(f'#!/bin/sh\necho "{name} $*" >> "$COMMAND_LOG"\nexit 0\n')
        command.chmod(0o755)
    return {
        **os.environ,
        "PATH": f"{binaries}:{os.environ['PATH']}",
        "COMMAND_LOG": str(tmp_path / "commands"),
        "DEPLOY_REF": "tested-commit",
    }


def test_deploy_refuses_missing_n8n_env_before_changing_checkout(
    tmp_path: Path,
) -> None:
    environment = deploy_fixture(tmp_path)
    result = subprocess.run(
        ["bash", str(tmp_path / "deploy/deploy.sh")],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "deploy/n8n.env" in result.stderr
    assert not (tmp_path / "commands").exists()


def test_deploy_validates_compose_and_waits_for_n8n_health(tmp_path: Path) -> None:
    environment = deploy_fixture(tmp_path)
    (tmp_path / "deploy/n8n.env").write_text(
        "N8N_ENCRYPTION_KEY=test-only-placeholder\n"
    )
    subprocess.run(
        ["bash", str(tmp_path / "deploy/deploy.sh")],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    commands = (tmp_path / "commands").read_text()
    assert "git merge --ff-only --quiet tested-commit" in commands
    assert commands.index("docker compose config --quiet") < commands.index(
        "docker compose up"
    )
    assert "docker compose up -d --build --wait --wait-timeout 120" in commands
    assert (tmp_path / "deploy/n8n.env").stat().st_mode & 0o777 == 0o600
