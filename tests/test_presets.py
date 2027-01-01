"""Unit tests for presets and project auto-detection."""

from __future__ import annotations

from pathlib import Path

from portable_maker.presets import create_config_from_preset, detect_project


def test_detect_ml_project(tmp_path: Path) -> None:
    proj = tmp_path / "voice-cloner"
    proj.mkdir()
    (proj / "requirements.txt").write_text("torch>=2.4\ngradio==5.0.0\n", encoding="utf-8")
    (proj / "app.py").write_text("print('hi')\n", encoding="utf-8")

    detected = detect_project(proj)
    assert detected.name == "voice-cloner"
    assert detected.preset == "ml"
    assert detected.entrypoint == "python app.py"
    assert detected.requirements == "requirements.txt"

    cfg, preset = create_config_from_preset(directory=proj)
    assert preset == "ml"
    assert cfg.deps.torch_cuda == "cu124"
    assert cfg.tools.ffmpeg is True


def test_detect_fastapi_project(tmp_path: Path) -> None:
    proj = tmp_path / "billing-api"
    proj.mkdir()
    (proj / "requirements.txt").write_text("fastapi\nuvicorn[standard]\n", encoding="utf-8")
    (proj / "main.py").write_text("app = None\n", encoding="utf-8")

    cfg, preset = create_config_from_preset(directory=proj)
    assert preset == "fastapi"
    assert cfg.project.entrypoint == "uvicorn main:app --host 0.0.0.0 --port 8000"
    assert cfg.runtime.port == 8000


def test_detect_bot_project(tmp_path: Path) -> None:
    proj = tmp_path / "notify-bot"
    proj.mkdir()
    (proj / "requirements.txt").write_text("aiogram>=3.0\n", encoding="utf-8")
    (proj / "bot.py").write_text("print('bot')\n", encoding="utf-8")

    cfg, preset = create_config_from_preset(directory=proj)
    assert preset == "bot"
    assert cfg.project.entrypoint == "python bot.py"


def test_detect_pyproject_cli(tmp_path: Path) -> None:
    proj = tmp_path / "cool-cli"
    proj.mkdir()
    (proj / "pyproject.toml").write_text(
        '[project]\nname = "cool-tool"\ndependencies = ["rich"]\n',
        encoding="utf-8",
    )
    (proj / "main.py").write_text("print('cli')\n", encoding="utf-8")

    cfg, preset = create_config_from_preset(directory=proj)
    assert preset == "cli"
    assert cfg.project.name == "cool-tool"
    assert cfg.deps.pyproject is True
    assert cfg.deps.requirements is None
