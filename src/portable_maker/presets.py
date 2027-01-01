"""Ready-made presets and automatic project detection for `pmaker init`."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from portable_maker.config import (
    BuildConfig,
    DepsConfig,
    PortableConfig,
    ProjectConfig,
    PythonConfig,
    RuntimeConfig,
    SourceConfig,
    ToolsConfig,
)

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

PresetName = Literal["ml", "fastapi", "bot", "cli"]
VALID_PRESETS: tuple[PresetName, ...] = ("ml", "fastapi", "bot", "cli")


@dataclass(frozen=True)
class DetectedProject:
    name: str
    preset: PresetName
    entrypoint: str | None
    requirements: str | None
    has_pyproject: bool
    python_version: str


def _sanitize_name(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw.strip()).strip("-._")
    if not cleaned or not cleaned[0].isalnum():
        return "my-app"
    return cleaned[:64]


def _read_text_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _collect_dependency_hints(directory: Path) -> set[str]:
    hints: set[str] = set()
    req_file = directory / "requirements.txt"
    if req_file.is_file():
        for line in _read_text_safe(req_file).splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("-"):
                continue
            pkg = re.split(r"[<>=!~;\[\s]", stripped, maxsplit=1)[0].lower()
            if pkg:
                hints.add(pkg)

    pyproject_file = directory / "pyproject.toml"
    if pyproject_file.is_file():
        try:
            data = tomllib.loads(_read_text_safe(pyproject_file))
            deps = data.get("project", {}).get("dependencies", [])
            if isinstance(deps, list):
                for item in deps:
                    if isinstance(item, str):
                        pkg = re.split(r"[<>=!~;\[\s]", item.strip(), maxsplit=1)[0].lower()
                        if pkg:
                            hints.add(pkg)
        except tomllib.TOMLDecodeError:
            pass
    return hints


def detect_project(directory: Path) -> DetectedProject:
    """Inspect a local project directory and infer name, deps, entrypoint, and best preset."""
    directory = directory.resolve()
    name = _sanitize_name(directory.name)
    has_pyproject = (directory / "pyproject.toml").is_file()
    requirements = "requirements.txt" if (directory / "requirements.txt").is_file() else None
    python_version = "3.12"

    if has_pyproject:
        try:
            data = tomllib.loads(_read_text_safe(directory / "pyproject.toml"))
            proj = data.get("project", {})
            if isinstance(proj, dict) and isinstance(proj.get("name"), str) and proj["name"].strip():
                name = _sanitize_name(proj["name"])
        except tomllib.TOMLDecodeError:
            pass

    dep_hints = _collect_dependency_hints(directory)

    # Infer preset from dependencies and filenames
    if dep_hints & {"torch", "torchvision", "torchaudio", "transformers", "diffusers", "gradio", "ultralytics"}:
        preset: PresetName = "ml"
    elif dep_hints & {"fastapi", "uvicorn", "starlette", "litestar"}:
        preset = "fastapi"
    elif dep_hints & {"aiogram", "python-telegram-bot", "telebot", "pytelegrambotapi", "discord.py", "pyrogram"}:
        preset = "bot"
    elif (directory / "bot.py").is_file():
        preset = "bot"
    else:
        preset = "cli"

    # Infer entrypoint from files
    entrypoint: str | None = None
    if preset == "fastapi":
        for candidate in ("app.py", "main.py", "server.py"):
            if (directory / candidate).is_file():
                module = Path(candidate).stem
                entrypoint = f"uvicorn {module}:app --host 0.0.0.0 --port 8000"
                break
    else:
        candidates = (
            ("app.py", "webui.py", "main.py", "run.py")
            if preset == "ml"
            else ("bot.py", "main.py", "app.py", "run.py")
            if preset == "bot"
            else ("main.py", "app.py", "cli.py", "run.py")
        )
        for candidate in candidates:
            if (directory / candidate).is_file():
                entrypoint = f"python {candidate}"
                break

    return DetectedProject(
        name=name,
        preset=preset,
        entrypoint=entrypoint,
        requirements=requirements,
        has_pyproject=has_pyproject,
        python_version=python_version,
    )


def preset_template(preset: PresetName) -> PortableConfig:
    """Return a clean baseline PortableConfig for the given preset."""
    if preset == "ml":
        return PortableConfig(
            project=ProjectConfig(
                name="my-ml-app",
                entrypoint="python app.py",
                description="Portable ML / Gradio application",
            ),
            python=PythonConfig(version="3.12"),
            source=SourceConfig(path="."),
            deps=DepsConfig(requirements="requirements.txt", torch_cuda="cu124"),
            tools=ToolsConfig(git=False, ffmpeg=True),
            runtime=RuntimeConfig(
                clear_tmp=True,
                isolate_cache=True,
                port=7860,
                env={"GRADIO_ANALYTICS_ENABLED": "False"},
            ),
            build=BuildConfig(),
        )
    if preset == "fastapi":
        return PortableConfig(
            project=ProjectConfig(
                name="my-api",
                entrypoint="uvicorn main:app --host 0.0.0.0 --port 8000",
                description="Portable FastAPI web service",
            ),
            python=PythonConfig(version="3.12"),
            source=SourceConfig(path="."),
            deps=DepsConfig(requirements="requirements.txt"),
            tools=ToolsConfig(git=False, ffmpeg=False),
            runtime=RuntimeConfig(clear_tmp=True, isolate_cache=True, port=8000),
            build=BuildConfig(),
        )
    if preset == "bot":
        return PortableConfig(
            project=ProjectConfig(
                name="my-bot",
                entrypoint="python bot.py",
                description="Portable Telegram / Discord bot",
            ),
            python=PythonConfig(version="3.12"),
            source=SourceConfig(path="."),
            deps=DepsConfig(requirements="requirements.txt"),
            tools=ToolsConfig(git=False, ffmpeg=False),
            runtime=RuntimeConfig(clear_tmp=True, isolate_cache=True),
            build=BuildConfig(),
        )
    return PortableConfig(
        project=ProjectConfig(
            name="my-cli",
            entrypoint="python main.py",
            description="Portable Python CLI tool",
        ),
        python=PythonConfig(version="3.12"),
        source=SourceConfig(path="."),
        deps=DepsConfig(requirements="requirements.txt"),
        tools=ToolsConfig(git=False, ffmpeg=False),
        runtime=RuntimeConfig(clear_tmp=True, isolate_cache=True),
        build=BuildConfig(),
    )


def create_config_from_preset(
    preset: PresetName | None = None,
    directory: Path | None = None,
) -> tuple[PortableConfig, PresetName]:
    """Build a PortableConfig by merging preset defaults with auto-detected project metadata."""
    target_dir = (directory or Path.cwd()).resolve()
    detected = detect_project(target_dir)
    chosen_preset: PresetName = preset or detected.preset

    cfg = preset_template(chosen_preset)
    cfg.project.name = detected.name
    if detected.entrypoint:
        cfg.project.entrypoint = detected.entrypoint

    if detected.requirements:
        cfg.deps.requirements = detected.requirements
        cfg.deps.pyproject = False
    elif detected.has_pyproject:
        cfg.deps.requirements = None
        cfg.deps.pyproject = True
    else:
        cfg.deps.requirements = None
        cfg.deps.pyproject = False

    return cfg, chosen_preset
