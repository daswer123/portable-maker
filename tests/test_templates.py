"""Unit tests for launcher, bootstrap, and Docker templates (including bash -n syntax checks)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from portable_maker.config import PortableConfig
from portable_maker.templates import (
    render_docker_compose,
    render_dockerfile,
    render_install_bat,
    render_install_sh,
    render_run_bat,
    render_run_sh,
    render_shell_bat,
    render_shell_sh,
    render_update_bat,
    render_update_sh,
)


def _sample_config() -> PortableConfig:
    return PortableConfig.model_validate(
        {
            "project": {"name": "demo-ml", "entrypoint": "python app.py --host 0.0.0.0"},
            "python": {"version": "3.12.8"},
            "source": {"git_url": "https://github.com/example/demo-ml.git", "branch": "main"},
            "deps": {
                "requirements": "requirements.txt",
                "torch_cuda": "cu124",
                "packages": ["rich"],
            },
            "tools": {"git": True, "ffmpeg": True},
            "runtime": {
                "clear_tmp": True,
                "isolate_cache": True,
                "port": 7860,
                "env": {"APP_MODE": "portable", "GREETING": "hello world"},
            },
        }
    )


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")
def test_all_generated_sh_pass_bash_syntax_check(tmp_path: Path) -> None:
    cfg = _sample_config()
    scripts = {
        "run.sh": render_run_sh(cfg),
        "update.sh": render_update_sh(cfg),
        "shell.sh": render_shell_sh(cfg),
        "install.sh": render_install_sh(cfg),
    }
    for name, content in scripts.items():
        script_path = tmp_path / name
        script_path.write_text(content, encoding="utf-8")
        proc = subprocess.run(["bash", "-n", str(script_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"{name} failed bash -n: {proc.stderr}"


def test_sh_templates_isolation_and_no_legacy_bugs() -> None:
    cfg = _sample_config()
    run_sh = render_run_sh(cfg)
    assert 'export TMPDIR="$ROOT_DIR/tmp"' in run_sh
    assert 'export HF_HOME="$ROOT_DIR/cache/huggingface"' in run_sh
    assert 'export TORCH_HOME="$ROOT_DIR/cache/torch"' in run_sh
    assert 'export UV_CACHE_DIR="$ROOT_DIR/cache/uv"' in run_sh
    assert 'exec python app.py --host 0.0.0.0 "$@"' in run_sh

    update_sh = render_update_sh(cfg)
    assert "--no-deps" not in update_sh
    assert "https://download.pytorch.org/whl/cu124" in update_sh

    install_sh = render_install_sh(cfg)
    assert "conda" not in install_sh.lower()
    assert "astral.sh/uv/install.sh" in install_sh


def test_bat_templates_isolation_and_forwarding() -> None:
    cfg = _sample_config()
    run_bat = render_run_bat(cfg)
    assert 'set "TMP=%ROOT_DIR%\\tmp"' in run_bat
    assert 'set "TEMP=%ROOT_DIR%\\tmp"' in run_bat
    assert 'set "HF_HOME=%ROOT_DIR%\\cache\\huggingface"' in run_bat
    assert 'set "TORCH_HOME=%ROOT_DIR%\\cache\\torch"' in run_bat
    assert 'set "UV_CACHE_DIR=%ROOT_DIR%\\cache\\uv"' in run_bat
    assert 'set "LOCALAPPDATA=%ROOT_DIR%\\cache\\localappdata"' in run_bat
    assert "python app.py --host 0.0.0.0 %*" in run_bat

    update_bat = render_update_bat(cfg)
    assert "--no-deps" not in update_bat
    assert "https://download.pytorch.org/whl/cu124" in update_bat

    shell_bat = render_shell_bat(cfg)
    assert "Portable Shell" in shell_bat

    install_bat = render_install_bat(cfg)
    assert "conda" not in install_bat.lower()
    assert "astral.sh/uv/install.ps1" in install_bat


def test_docker_templates() -> None:
    cfg = _sample_config()
    dockerfile = render_dockerfile(cfg)
    assert "FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim" in dockerfile
    assert "ffmpeg" in dockerfile
    assert "EXPOSE 7860" in dockerfile
    assert 'CMD ["python", "app.py", "--host", "0.0.0.0"]' in dockerfile

    compose = render_docker_compose(cfg)
    assert '7860:7860' in compose
    assert 'APP_MODE: "portable"' in compose
