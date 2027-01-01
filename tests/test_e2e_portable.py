"""Real end-to-end portability test: build bundle -> move to new path -> run run.sh."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from portable_maker.cli import main as cli_main


@pytest.mark.skipif(
    platform.system().lower().startswith("win") or shutil.which("uv") is None,
    reason="Linux E2E portability test requires Linux and uv",
)
def test_e2e_build_relocate_and_run(tmp_path: Path) -> None:
    # 1. Create a mini Python project
    src_dir = tmp_path / "mini-app"
    src_dir.mkdir()
    (src_dir / "main.py").write_text(
        (
            "import json, os, sys\n"
            "payload = {\n"
            "    'executable': sys.executable,\n"
            "    'prefix': sys.prefix,\n"
            "    'args': sys.argv[1:],\n"
            "    'TMPDIR': os.environ.get('TMPDIR'),\n"
            "    'HF_HOME': os.environ.get('HF_HOME'),\n"
            "    'TORCH_HOME': os.environ.get('TORCH_HOME'),\n"
            "    'UV_CACHE_DIR': os.environ.get('UV_CACHE_DIR'),\n"
            "    'CUSTOM_FLAG': os.environ.get('CUSTOM_FLAG'),\n"
            "}\n"
            "print(json.dumps(payload))\n"
        ),
        encoding="utf-8",
    )
    # Plant a fake SSH key to verify strip_ssh removes it
    ssh_dir = src_dir / "system" / "ssh"
    ssh_dir.mkdir(parents=True)
    (ssh_dir / "id_ed25519").write_text("FAKE-KEY\n", encoding="utf-8")

    # 2. Create portable.toml
    config_path = src_dir / "portable.toml"
    config_path.write_text(
        (
            "[project]\n"
            'name = "mini-app"\n'
            'entrypoint = "python main.py"\n\n'
            "[python]\n"
            'version = "3.12"\n\n'
            "[source]\n"
            'path = "."\n\n'
            "[runtime]\n"
            "clear_tmp = true\n"
            "isolate_cache = true\n\n"
            "[runtime.env]\n"
            'CUSTOM_FLAG = "portable-ok"\n\n'
            "[build]\n"
            'output_dir = "dist-out"\n'
            'archive = "tar.gz"\n'
            "strip_ssh = true\n"
            "clean_cache = true\n"
        ),
        encoding="utf-8",
    )

    # 3. Validate via `pmaker check` and build via `pmaker build`
    assert cli_main(["check", str(config_path)]) == 0
    assert cli_main(["build", str(config_path), "--cut"]) == 0

    built_bundle = src_dir / "dist-out" / "mini-app-portable"
    archive_path = src_dir / "dist-out" / "mini-app-portable.tar.gz"
    assert built_bundle.is_dir()
    assert archive_path.is_file()
    assert (built_bundle / "run.sh").is_file()
    assert (built_bundle / "update.sh").is_file()
    assert not (built_bundle / "shell.sh").exists()  # --cut mode omits shell.sh
    assert not (built_bundle / "app" / "system" / "ssh").exists()  # strip_ssh worked

    # Verify archive is valid
    with tarfile.open(archive_path, "r:gz") as tf:
        names = tf.getnames()
        assert any(name.endswith("mini-app-portable/run.sh") for name in names)

    # 4. Move the bundle to a COMPLETELY DIFFERENT directory and delete original build dir
    relocated_parent = tmp_path / "brand-new-location" / "nested"
    relocated_parent.mkdir(parents=True)
    relocated_bundle = relocated_parent / "moved-mini-app"
    shutil.move(str(built_bundle), str(relocated_bundle))
    shutil.rmtree(src_dir / "dist-out")

    # 5. Execute run.sh from the relocated path with extra CLI arguments
    clean_env = {k: v for k, v in os.environ.items() if k not in ("TMPDIR", "HF_HOME", "TORCH_HOME", "UV_CACHE_DIR", "VIRTUAL_ENV")}
    proc = subprocess.run(
        [str(relocated_bundle / "run.sh"), "--hello", "world"],
        capture_output=True,
        text=True,
        env=clean_env,
        timeout=60,
    )
    assert proc.returncode == 0, f"run.sh failed:\nstdout={proc.stdout}\nstderr={proc.stderr}"

    data = json.loads(proc.stdout.strip())
    relocated_str = str(relocated_bundle.resolve())
    assert data["args"] == ["--hello", "world"]
    assert data["CUSTOM_FLAG"] == "portable-ok"
    assert data["executable"].startswith(relocated_str)
    assert data["prefix"].startswith(relocated_str)
    assert data["TMPDIR"] == f"{relocated_str}/tmp"
    assert data["HF_HOME"] == f"{relocated_str}/cache/huggingface"
    assert data["TORCH_HOME"] == f"{relocated_str}/cache/torch"
    assert data["UV_CACHE_DIR"] == f"{relocated_str}/cache/uv"


def test_cli_init_bootstrap_docker(tmp_path: Path) -> None:
    proj = tmp_path / "sample-api"
    proj.mkdir()
    (proj / "requirements.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")
    (proj / "main.py").write_text("app = None\n", encoding="utf-8")

    cfg_file = proj / "portable.toml"
    assert cli_main(["init", "--output", str(cfg_file)]) == 0
    assert cfg_file.is_file()

    boot_dir = proj / "boot-out"
    assert cli_main(["bootstrap", str(cfg_file), "--output", str(boot_dir)]) == 0
    assert (boot_dir / "install.sh").is_file()
    assert (boot_dir / "install.bat").is_file()
    assert (boot_dir / "run.sh").is_file()
    assert (boot_dir / "run.bat").is_file()

    docker_dir = proj / "docker-out"
    assert cli_main(["docker", str(cfg_file), "--output", str(docker_dir)]) == 0
    assert (docker_dir / "Dockerfile").is_file()
    assert (docker_dir / "docker-compose.yml").is_file()
