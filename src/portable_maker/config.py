"""Pydantic v2 configuration schema and TOML loader/serializer for portable.toml."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

DEFAULT_EXCLUDES: list[str] = [
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "*.pyc",
    "*.pyo",
    ".DS_Store",
    "portable-dist",
]

TORCH_CUDA_INDEXES: dict[str, str] = {
    "cpu": "https://download.pytorch.org/whl/cpu",
    "cu124": "https://download.pytorch.org/whl/cu124",
    "cu126": "https://download.pytorch.org/whl/cu126",
    "cu128": "https://download.pytorch.org/whl/cu128",
}

DEFAULT_NODE_VERSION = "22.14.0"

_PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_PYTHON_VER_RE = re.compile(r"^3\.(1[0-9]|[89])(\.[0-9]+)?$")
_NODE_VER_RE = re.compile(r"^[0-9]+(\.[0-9]+){1,2}$")


class ConfigError(ValueError):
    """Human-friendly configuration error."""


class ProjectConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="my-app", description="Bundle/project folder name")
    entrypoint: str = Field(default="python main.py", description="Command executed inside app/")
    description: str = Field(default="", description="Optional short description")

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or not _PROJECT_NAME_RE.match(cleaned):
            raise ValueError(
                f"Invalid project.name '{value}'. Use 1-64 characters: letters, digits, '.', '_', or '-'."
            )
        return cleaned

    @field_validator("entrypoint")
    @classmethod
    def validate_entrypoint(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("project.entrypoint cannot be empty (e.g. 'python main.py').")
        return cleaned


class PythonConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(default="3.12", description="Standalone Python version installed via uv")

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        cleaned = value.strip()
        if not _PYTHON_VER_RE.match(cleaned):
            raise ValueError(
                f"Invalid python.version '{value}'. Expected a Python 3 version like '3.10', '3.12', or '3.12.8'."
            )
        return cleaned

    @property
    def minor_version(self) -> str:
        parts = self.version.split(".")
        return f"{parts[0]}.{parts[1]}"


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str | None = Field(default=None, description="Local project directory to bundle")
    git_url: str | None = Field(default=None, description="Git repository URL to clone")
    branch: str = Field(default="main", description="Git branch to clone/track")
    commit: str | None = Field(default=None, description="Optional pinned git commit hash")
    exclude: list[str] = Field(default_factory=lambda: list(DEFAULT_EXCLUDES))
    ssh_key: str | None = Field(default=None, description="Optional SSH private key path for private git clone")

    @model_validator(mode="after")
    def ensure_source(self) -> SourceConfig:
        if self.path is None and self.git_url is None:
            self.path = "."
        return self


class DepsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirements: str | None = Field(default=None, description="Path to requirements.txt relative to app/")
    pyproject: bool = Field(default=False, description="Install project itself from pyproject.toml")
    packages: list[str] = Field(default_factory=list, description="Additional Python packages to install")
    torch_cuda: Literal["none", "cpu", "cu124", "cu126", "cu128"] = Field(
        default="none",
        description="PyTorch wheel index shortcut (none, cpu, cu124, cu126, cu128)",
    )
    extra_index_url: list[str] = Field(default_factory=list, description="Additional PEP 503 package index URLs")
    index_url: str | None = Field(default=None, description="Custom primary package index URL")

    def resolved_extra_index_urls(self) -> list[str]:
        urls: list[str] = []
        if self.torch_cuda != "none":
            torch_url = TORCH_CUDA_INDEXES[self.torch_cuda]
            urls.append(torch_url)
        for url in self.extra_index_url:
            stripped = url.strip()
            if stripped and stripped not in urls:
                urls.append(stripped)
        return urls


class ToolsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    git: bool = Field(default=False, description="Bundle portable Git")
    ffmpeg: bool = Field(default=False, description="Bundle portable FFmpeg")
    node: str | None = Field(default=None, description="Bundle portable Node.js version (e.g. '22.14.0') or true")

    @field_validator("node", mode="before")
    @classmethod
    def normalize_node(cls, value: object) -> str | None:
        if value is None or value is False or value == "":
            return None
        if value is True:
            return DEFAULT_NODE_VERSION
        if isinstance(value, str):
            cleaned = value.strip().lstrip("v")
            if not _NODE_VER_RE.match(cleaned):
                raise ValueError(
                    f"Invalid tools.node '{value}'. Use a version like '22.14.0', true, or false."
                )
            return cleaned
        raise ValueError("tools.node must be a version string (e.g. '22.14.0'), true, or false.")


class RuntimeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    env: dict[str, str] = Field(default_factory=dict, description="Custom environment variables for launchers")
    clear_tmp: bool = Field(default=True, description="Clean bundle tmp/ directory before each run")
    isolate_cache: bool = Field(
        default=True,
        description="Redirect TMP/TEMP/TMPDIR, HF_HOME, TORCH_HOME, UV_CACHE_DIR, and XDG/LOCALAPPDATA inside bundle",
    )
    reset_on_update: bool = Field(
        default=False,
        description="Run `git reset --hard HEAD` before `git pull` in update scripts",
    )
    port: int | None = Field(default=None, ge=1, le=65535, description="Optional exposed service port (Docker/UI)")


class BuildConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output_dir: str = Field(default="portable-dist", description="Directory where bundles and archives are written")
    target: Literal["auto", "linux", "windows"] = Field(default="auto", description="Target OS launchers")
    archive: Literal["none", "zip", "tar.gz"] = Field(default="none", description="Optional archive format")
    cut: bool = Field(
        default=False,
        description="Distribution mode: include only runtime launchers (run/update), omit shell helper",
    )
    strip_ssh: bool = Field(default=True, description="Remove any SSH keys from the final bundle")
    clean_cache: bool = Field(default=True, description="Purge build caches and tmp/ after installing dependencies")


class PortableConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: ProjectConfig = Field(default_factory=ProjectConfig)
    python: PythonConfig = Field(default_factory=PythonConfig)
    source: SourceConfig = Field(default_factory=SourceConfig)
    deps: DepsConfig = Field(default_factory=DepsConfig)
    tools: ToolsConfig = Field(default_factory=ToolsConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    build: BuildConfig = Field(default_factory=BuildConfig)


def format_validation_error(exc: ValidationError, config_path: Path | None = None) -> str:
    """Turn a Pydantic ValidationError into concise, human-readable diagnostics."""
    header = f"Invalid configuration in {config_path}:" if config_path else "Invalid configuration:"
    lines = [header]
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
        msg = err.get("msg", "Invalid value")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        lines.append(f"  - [{loc}]: {msg}")
    return "\n".join(lines)


def load_config(path: Path | str) -> PortableConfig:
    """Load and validate portable.toml from disk."""
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(
            f"Config file not found: {config_path}\n"
            "Run `pmaker init` to generate a ready-to-use portable.toml."
        )
    try:
        raw_text = config_path.read_text(encoding="utf-8")
        data = tomllib.loads(raw_text)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"TOML syntax error in {config_path}: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"Could not read {config_path}: {exc}") from exc

    try:
        return PortableConfig.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(format_validation_error(exc, config_path)) from exc


def _toml_str(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _toml_bool(value: bool) -> str:
    return "true" if value else "false"


def _toml_list(values: list[str]) -> str:
    if not values:
        return "[]"
    inner = ", ".join(_toml_str(v) for v in values)
    return f"[{inner}]"


def render_toml(config: PortableConfig) -> str:
    """Render a clean, commented portable.toml file from a PortableConfig."""
    lines: list[str] = [
        "# portable.toml — generated by portable-maker v2",
        "# Docs: https://github.com/daswer123/portable-maker",
        "",
        "[project]",
        f"name = {_toml_str(config.project.name)}",
        f"entrypoint = {_toml_str(config.project.entrypoint)}",
    ]
    if config.project.description:
        lines.append(f"description = {_toml_str(config.project.description)}")

    lines.extend(
        [
            "",
            "[python]",
            f"version = {_toml_str(config.python.version)}",
            "",
            "[source]",
        ]
    )
    if config.source.git_url:
        lines.append(f"git_url = {_toml_str(config.source.git_url)}")
        lines.append(f"branch = {_toml_str(config.source.branch)}")
        if config.source.commit:
            lines.append(f"commit = {_toml_str(config.source.commit)}")
    elif config.source.path is not None:
        lines.append(f"path = {_toml_str(config.source.path)}")
    if config.source.exclude != DEFAULT_EXCLUDES:
        lines.append(f"exclude = {_toml_list(config.source.exclude)}")

    lines.extend(["", "[deps]"])
    if config.deps.requirements:
        lines.append(f"requirements = {_toml_str(config.deps.requirements)}")
    if config.deps.pyproject:
        lines.append(f"pyproject = {_toml_bool(config.deps.pyproject)}")
    if config.deps.packages:
        lines.append(f"packages = {_toml_list(config.deps.packages)}")
    if config.deps.torch_cuda != "none":
        lines.append(f"torch_cuda = {_toml_str(config.deps.torch_cuda)}")
    if config.deps.extra_index_url:
        lines.append(f"extra_index_url = {_toml_list(config.deps.extra_index_url)}")
    if config.deps.index_url:
        lines.append(f"index_url = {_toml_str(config.deps.index_url)}")
    if lines[-1] == "[deps]":
        lines.append('# requirements = "requirements.txt"')
        lines.append("packages = []")

    lines.extend(
        [
            "",
            "[tools]",
            f"git = {_toml_bool(config.tools.git)}",
            f"ffmpeg = {_toml_bool(config.tools.ffmpeg)}",
        ]
    )
    if config.tools.node:
        lines.append(f"node = {_toml_str(config.tools.node)}")

    lines.extend(
        [
            "",
            "[runtime]",
            f"clear_tmp = {_toml_bool(config.runtime.clear_tmp)}",
            f"isolate_cache = {_toml_bool(config.runtime.isolate_cache)}",
            f"reset_on_update = {_toml_bool(config.runtime.reset_on_update)}",
        ]
    )
    if config.runtime.port is not None:
        lines.append(f"port = {config.runtime.port}")
    if config.runtime.env:
        lines.append("")
        lines.append("[runtime.env]")
        for key, val in config.runtime.env.items():
            lines.append(f"{key} = {_toml_str(val)}")

    lines.extend(
        [
            "",
            "[build]",
            f"output_dir = {_toml_str(config.build.output_dir)}",
            f"target = {_toml_str(config.build.target)}",
            f"archive = {_toml_str(config.build.archive)}",
            f"cut = {_toml_bool(config.build.cut)}",
            f"strip_ssh = {_toml_bool(config.build.strip_ssh)}",
            f"clean_cache = {_toml_bool(config.build.clean_cache)}",
            "",
        ]
    )
    return "\n".join(lines)
