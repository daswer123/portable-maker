"""Optional portable tool manager (git, ffmpeg, node) from official releases without Conda."""

from __future__ import annotations

import os
import platform
import shutil
import tarfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from portable_maker.config import ToolsConfig

TargetOS = Literal["linux", "windows"]


class ToolInstallError(RuntimeError):
    """Raised when downloading or extracting a portable tool fails."""


@dataclass(frozen=True)
class ToolArtifact:
    name: str
    url: str
    archive_type: Literal["zip", "tar.xz", "tar.gz"]
    subdir: str


def default_cache_dir() -> Path:
    override = os.environ.get("PMAKER_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".cache" / "portable-maker" / "tools"


def _arch_tag() -> Literal["x64", "arm64"]:
    machine = platform.machine().lower()
    if machine in ("arm64", "aarch64"):
        return "arm64"
    return "x64"


def resolve_tool_artifacts(tools: ToolsConfig, target: TargetOS) -> list[ToolArtifact]:
    """Return official release download specs for enabled portable tools."""
    artifacts: list[ToolArtifact] = []
    arch = _arch_tag()

    if tools.node:
        ver = tools.node
        if target == "windows":
            artifacts.append(
                ToolArtifact(
                    name=f"node-{ver}-win-x64",
                    url=f"https://nodejs.org/dist/v{ver}/node-v{ver}-win-x64.zip",
                    archive_type="zip",
                    subdir="node",
                )
            )
        else:
            node_arch = "arm64" if arch == "arm64" else "x64"
            artifacts.append(
                ToolArtifact(
                    name=f"node-{ver}-linux-{node_arch}",
                    url=f"https://nodejs.org/dist/v{ver}/node-v{ver}-linux-{node_arch}.tar.xz",
                    archive_type="tar.xz",
                    subdir="node",
                )
            )

    if tools.ffmpeg:
        if target == "windows":
            artifacts.append(
                ToolArtifact(
                    name="ffmpeg-release-essentials-win64",
                    url="https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
                    archive_type="zip",
                    subdir="ffmpeg",
                )
            )
        else:
            ff_arch = "arm64" if arch == "arm64" else "amd64"
            artifacts.append(
                ToolArtifact(
                    name=f"ffmpeg-release-linux-{ff_arch}",
                    url=f"https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-{ff_arch}-static.tar.xz",
                    archive_type="tar.xz",
                    subdir="ffmpeg",
                )
            )

    if tools.git and target == "windows":
        artifacts.append(
            ToolArtifact(
                name="mingit-2.47.1-64bit",
                url="https://github.com/git-for-windows/git/releases/download/v2.47.1.windows.1/MinGit-2.47.1-64-bit.zip",
                archive_type="zip",
                subdir="git",
            )
        )

    return artifacts


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for member in zf.infolist():
            target_path = (dest_resolved / member.filename).resolve()
            if not str(target_path).startswith(str(dest_resolved)):
                raise ToolInstallError(f"Unsafe path in zip archive: {member.filename}")
        zf.extractall(dest_resolved)


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    with tarfile.open(archive_path, "r:*") as tf:
        for member in tf.getmembers():
            target_path = (dest_resolved / member.name).resolve()
            if not str(target_path).startswith(str(dest_resolved)):
                raise ToolInstallError(f"Unsafe path in tar archive: {member.name}")
        tf.extractall(dest_resolved)


def _flatten_single_root(dest_dir: Path) -> None:
    """If an archive extracted into a single wrapper folder, lift its contents up one level."""
    entries = [p for p in dest_dir.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        wrapper = entries[0]
        for child in list(wrapper.iterdir()):
            shutil.move(str(child), str(dest_dir / child.name))
        wrapper.rmdir()


def _download_cached(artifact: ToolArtifact, cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    ext = f".{artifact.archive_type}"
    cached_file = cache_dir / f"{artifact.name}{ext}"
    if cached_file.is_file() and cached_file.stat().st_size > 0:
        return cached_file

    tmp_file = cached_file.with_suffix(cached_file.suffix + ".part")
    try:
        req = urllib.request.Request(
            artifact.url,
            headers={"User-Agent": "portable-maker/2.0.0"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp, tmp_file.open("wb") as out:
            shutil.copyfileobj(resp, out)
        tmp_file.replace(cached_file)
    except Exception as exc:
        if tmp_file.exists():
            tmp_file.unlink(missing_ok=True)
        raise ToolInstallError(f"Failed to download {artifact.name} from {artifact.url}: {exc}") from exc
    return cached_file


def install_tools(
    tools: ToolsConfig,
    target: TargetOS,
    dest_tools_dir: Path,
    cache_dir: Path | None = None,
) -> list[str]:
    """Download (with caching) and unpack configured portable tools into runtime/tools/."""
    artifacts = resolve_tool_artifacts(tools, target)
    if not artifacts:
        return []

    cache = cache_dir or default_cache_dir()
    installed: list[str] = []
    dest_tools_dir.mkdir(parents=True, exist_ok=True)

    for artifact in artifacts:
        archive_path = _download_cached(artifact, cache)
        target_dir = dest_tools_dir / artifact.subdir
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        if artifact.archive_type == "zip":
            _safe_extract_zip(archive_path, target_dir)
        else:
            _safe_extract_tar(archive_path, target_dir)

        _flatten_single_root(target_dir)
        installed.append(artifact.subdir)

    return installed
