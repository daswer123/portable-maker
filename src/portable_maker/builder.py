"""Core bundle, bootstrap, and Docker build engine powered by uv + standalone Python."""

from __future__ import annotations

import fnmatch
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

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
from portable_maker.tools import TargetOS, install_tools


class BuildError(RuntimeError):
    """Raised when a build step fails."""


@dataclass(frozen=True)
class BuildResult:
    bundle_dir: Path
    archive_path: Path | None
    target: TargetOS
    python_version: str
    launchers: list[str]
    tools_installed: list[str]


def detect_host_target() -> TargetOS:
    return "windows" if platform.system().lower().startswith("win") else "linux"


def resolve_target(target: Literal["auto", "linux", "windows"]) -> TargetOS:
    if target == "auto":
        return detect_host_target()
    return target


def ensure_uv() -> str:
    """Find the `uv` executable or raise a helpful BuildError."""
    found = shutil.which("uv")
    if found:
        return found
    for candidate in (
        Path.home() / ".local" / "bin" / "uv",
        Path.home() / ".cargo" / "bin" / "uv",
        Path.home() / ".local" / "bin" / "uv.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    raise BuildError(
        "`uv` was not found in PATH.\n"
        "Install uv in 5 seconds:\n"
        "  Linux/macOS: curl -LsSf https://astral.sh/uv/install.sh | sh\n"
        "  Windows:     powershell -ExecutionPolicy ByPass -c \"irm https://astral.sh/uv/install.ps1 | iex\""
    )


def _run(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        details = (proc.stderr or proc.stdout or "").strip()
        raise BuildError(f"Command failed ({' '.join(cmd)}):\n{details}")
    return proc


def _is_excluded(rel_path: Path, patterns: list[str], output_dir_name: str) -> bool:
    parts = rel_path.parts
    if output_dir_name and parts and parts[0] == output_dir_name:
        return True
    rel_posix = rel_path.as_posix()
    for pattern in patterns:
        if any(fnmatch.fnmatch(part, pattern) for part in parts):
            return True
        if fnmatch.fnmatch(rel_posix, pattern):
            return True
    return False


def _copy_local_source(src_dir: Path, dst_dir: Path, excludes: list[str], output_dir: Path) -> None:
    if not src_dir.is_dir():
        raise BuildError(f"Source directory does not exist: {src_dir}")
    dst_dir.mkdir(parents=True, exist_ok=True)
    src_resolved = src_dir.resolve()
    out_resolved = output_dir.resolve()
    out_name = out_resolved.name if out_resolved.parent == src_resolved else ""

    for root, dirs, files in os.walk(src_resolved):
        root_path = Path(root)
        rel_root = root_path.relative_to(src_resolved)

        # Prune excluded directories and prevent recursive copy into output_dir
        kept_dirs: list[str] = []
        for d in dirs:
            d_path = root_path / d
            if d_path.resolve() == out_resolved:
                continue
            rel_d = rel_root / d if rel_root != Path(".") else Path(d)
            if not _is_excluded(rel_d, excludes, out_name):
                kept_dirs.append(d)
        dirs[:] = kept_dirs

        target_root = dst_dir / rel_root if rel_root != Path(".") else dst_dir
        target_root.mkdir(parents=True, exist_ok=True)

        for fname in files:
            rel_f = rel_root / fname if rel_root != Path(".") else Path(fname)
            if _is_excluded(rel_f, excludes, out_name):
                continue
            shutil.copy2(root_path / fname, target_root / fname)


def _clone_git_source(config: PortableConfig, config_dir: Path, dst_dir: Path) -> None:
    git_bin = shutil.which("git")
    if not git_bin:
        raise BuildError("`git` is required to clone source.git_url, but was not found in PATH.")

    env = os.environ.copy()
    if config.source.ssh_key:
        key_path = Path(config.source.ssh_key)
        if not key_path.is_absolute():
            key_path = (config_dir / key_path).resolve()
        if not key_path.is_file():
            raise BuildError(f"Configured source.ssh_key not found: {key_path}")
        env["GIT_SSH_COMMAND"] = f'ssh -i "{key_path}" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new'

    cmd = [git_bin, "clone", "--branch", config.source.branch, config.source.git_url or "", str(dst_dir)]
    _run(cmd, env=env)
    if config.source.commit:
        _run([git_bin, "-C", str(dst_dir), "checkout", config.source.commit], env=env)


def _find_standalone_python(python_install_dir: Path, target: TargetOS) -> Path:
    candidates: list[Path] = []
    if target == "windows":
        for path in python_install_dir.rglob("python.exe"):
            if path.is_file():
                candidates.append(path)
    else:
        for path in python_install_dir.rglob("python3"):
            if path.parent.name == "bin" and (path.is_file() or path.is_symlink()):
                # Prefer real directory over minor-version symlink wrapper
                if not path.parent.parent.is_symlink():
                    candidates.append(path)
    if not candidates:
        raise BuildError(f"Standalone Python executable was not found in {python_install_dir}")
    return sorted(candidates)[0]


def _make_runtime_relocatable(bundle_dir: Path, python_bin: Path, target: TargetOS) -> None:
    """Convert any absolute symlinks and pyvenv.cfg home path inside runtime/ to relative paths."""
    bundle_resolved = bundle_dir.resolve()
    runtime_dir = bundle_resolved / "runtime"
    venv_dir = runtime_dir / "venv"

    # Remove uv python installer lock/temp metadata
    for junk in (runtime_dir / "python" / ".lock", runtime_dir / "python" / ".temp"):
        if junk.is_dir():
            shutil.rmtree(junk, ignore_errors=True)
        elif junk.exists():
            junk.unlink(missing_ok=True)

    # Rewrite all internal symlinks inside runtime/ to relative links
    for root, dirs, files in os.walk(runtime_dir):
        root_path = Path(root)
        for name in dirs + files:
            link_path = root_path / name
            if not link_path.is_symlink():
                continue
            raw_target = Path(os.readlink(link_path))
            if not raw_target.is_absolute():
                continue
            try:
                resolved_target = raw_target.resolve()
                resolved_target.relative_to(bundle_resolved)
            except ValueError:
                continue
            rel_target = os.path.relpath(resolved_target, link_path.parent)
            link_path.unlink()
            link_path.symlink_to(rel_target)

    # Rewrite pyvenv.cfg `home = ...` to a relative path from venv/ to python/bin
    pyvenv_cfg = venv_dir / "pyvenv.cfg"
    if pyvenv_cfg.is_file():
        python_home = python_bin.resolve().parent
        rel_home = os.path.relpath(python_home, venv_dir)
        new_lines: list[str] = []
        for line in pyvenv_cfg.read_text(encoding="utf-8").splitlines():
            if line.startswith("home = "):
                new_lines.append(f"home = {rel_home}")
            else:
                new_lines.append(line)
        pyvenv_cfg.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _write_executable(path: Path, content: str, make_exec: bool) -> None:
    path.write_text(content, encoding="utf-8", newline="")
    if make_exec:
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _strip_ssh_keys(bundle_dir: Path) -> None:
    for rel in ("system/ssh", "app/system/ssh", ".ssh", "app/.ssh"):
        target = bundle_dir / rel
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink(missing_ok=True)


def _clean_bundle_caches(bundle_dir: Path) -> None:
    for rel in ("cache", "tmp"):
        folder = bundle_dir / rel
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)


def _pack_archive(bundle_dir: Path, archive_format: Literal["zip", "tar.gz"]) -> Path:
    if archive_format == "zip":
        archive_path = bundle_dir.with_suffix(".zip")
        if archive_path.exists():
            archive_path.unlink()
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(bundle_dir):
                root_path = Path(root)
                for fname in files:
                    fpath = root_path / fname
                    arcname = Path(bundle_dir.name) / fpath.relative_to(bundle_dir)
                    zf.write(fpath, arcname)
        return archive_path

    archive_path = bundle_dir.parent / f"{bundle_dir.name}.tar.gz"
    if archive_path.exists():
        archive_path.unlink()
    with tarfile.open(archive_path, "w:gz") as tf:
        tf.add(bundle_dir, arcname=bundle_dir.name)
    return archive_path


def build_bundle(
    config: PortableConfig,
    config_dir: Path,
    *,
    target_override: Literal["auto", "linux", "windows"] | None = None,
    archive_override: Literal["none", "zip", "tar.gz"] | None = None,
    cut_override: bool | None = None,
    output_override: Path | None = None,
) -> BuildResult:
    """Build a self-contained, relocatable portable bundle."""
    uv_bin = ensure_uv()
    target = resolve_target(target_override or config.build.target)
    archive_fmt = archive_override or config.build.archive
    cut_mode = config.build.cut if cut_override is None else cut_override

    host_target = detect_host_target()
    if target != host_target:
        raise BuildError(
            f"Cannot build a native {target} Python bundle on {host_target} directly.\n"
            f"Tip: use `pmaker bootstrap` to generate cross-platform install.bat + install.sh, "
            f"or run `pmaker build --target {target}` on a {target} runner (e.g. GitHub Actions)."
        )

    out_base = output_override or Path(config.build.output_dir)
    if not out_base.is_absolute():
        out_base = (config_dir / out_base).resolve()
    out_base.mkdir(parents=True, exist_ok=True)

    bundle_dir = out_base / f"{config.project.name}-portable"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)

    app_dir = bundle_dir / "app"
    runtime_dir = bundle_dir / "runtime"
    python_dir = runtime_dir / "python"
    venv_dir = runtime_dir / "venv"
    tools_dir = runtime_dir / "tools"
    cache_dir = bundle_dir / "cache"
    tmp_dir = bundle_dir / "tmp"

    for d in (runtime_dir, python_dir, cache_dir, tmp_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Populate app/
    if config.source.git_url:
        _clone_git_source(config, config_dir, app_dir)
    else:
        src_path = Path(config.source.path or ".")
        if not src_path.is_absolute():
            src_path = (config_dir / src_path).resolve()
        _copy_local_source(src_path, app_dir, config.source.exclude, out_base)

    # 2. Install standalone Python into runtime/python
    uv_env = os.environ.copy()
    uv_env["UV_PYTHON_INSTALL_DIR"] = str(python_dir)
    uv_env["UV_CACHE_DIR"] = str(cache_dir / "uv")
    _run([uv_bin, "python", "install", config.python.version, "--no-bin"], env=uv_env)
    python_bin = _find_standalone_python(python_dir, target)

    # 3. Create relocatable venv
    _run(
        [
            uv_bin,
            "venv",
            "--relocatable",
            "--python",
            str(python_bin),
            "--python-preference",
            "only-managed",
            str(venv_dir),
        ],
        env=uv_env,
    )

    venv_python = (
        venv_dir / "Scripts" / "python.exe"
        if target == "windows"
        else venv_dir / "bin" / "python"
    )

    # 4. Install dependencies via uv pip install
    index_flags: list[str] = []
    if config.deps.index_url:
        index_flags.extend(["--index-url", config.deps.index_url])
    for url in config.deps.resolved_extra_index_urls():
        index_flags.extend(["--extra-index-url", url])

    if config.deps.requirements:
        req_path = app_dir / config.deps.requirements
        if not req_path.is_file():
            raise BuildError(f"Requirements file not found in app/: {config.deps.requirements}")
        _run(
            [uv_bin, "pip", "install", "--python", str(venv_python), "-r", str(req_path), *index_flags],
            cwd=app_dir,
            env=uv_env,
        )

    if config.deps.pyproject:
        if not (app_dir / "pyproject.toml").is_file():
            raise BuildError("deps.pyproject = true, but pyproject.toml was not found in app/.")
        _run(
            [uv_bin, "pip", "install", "--python", str(venv_python), str(app_dir), *index_flags],
            cwd=app_dir,
            env=uv_env,
        )

    if config.deps.packages:
        _run(
            [uv_bin, "pip", "install", "--python", str(venv_python), *config.deps.packages, *index_flags],
            cwd=app_dir,
            env=uv_env,
        )

    # 5. Optional portable tools
    tools_installed = install_tools(config.tools, target, tools_dir)

    # 6. Make all symlinks and pyvenv.cfg strictly relative
    _make_runtime_relocatable(bundle_dir, python_bin, target)

    # 7. Generate launchers
    launchers: list[str] = []
    if target == "windows":
        _write_executable(bundle_dir / "run.bat", render_run_bat(config), make_exec=False)
        _write_executable(bundle_dir / "update.bat", render_update_bat(config), make_exec=False)
        launchers.extend(["run.bat", "update.bat"])
        if not cut_mode:
            _write_executable(bundle_dir / "shell.bat", render_shell_bat(config), make_exec=False)
            launchers.append("shell.bat")
    else:
        _write_executable(bundle_dir / "run.sh", render_run_sh(config), make_exec=True)
        _write_executable(bundle_dir / "update.sh", render_update_sh(config), make_exec=True)
        launchers.extend(["run.sh", "update.sh"])
        if not cut_mode:
            _write_executable(bundle_dir / "shell.sh", render_shell_sh(config), make_exec=True)
            launchers.append("shell.sh")

    # 8. Cleanup SSH keys & build caches
    if config.build.strip_ssh:
        _strip_ssh_keys(bundle_dir)
    if config.build.clean_cache:
        _clean_bundle_caches(bundle_dir)

    # 9. Optional archive
    archive_path = _pack_archive(bundle_dir, archive_fmt) if archive_fmt != "none" else None

    return BuildResult(
        bundle_dir=bundle_dir,
        archive_path=archive_path,
        target=target,
        python_version=config.python.version,
        launchers=launchers,
        tools_installed=tools_installed,
    )


def build_bootstrap(config: PortableConfig, output_dir: Path) -> list[Path]:
    """Generate lightweight cross-platform online installers (install.sh, install.bat + launchers)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    files: list[tuple[str, str, bool]] = [
        ("install.sh", render_install_sh(config), True),
        ("install.bat", render_install_bat(config), False),
        ("run.sh", render_run_sh(config), True),
        ("run.bat", render_run_bat(config), False),
        ("update.sh", render_update_sh(config), True),
        ("update.bat", render_update_bat(config), False),
    ]
    if not config.build.cut:
        files.append(("shell.sh", render_shell_sh(config), True))
        files.append(("shell.bat", render_shell_bat(config), False))

    for filename, content, is_exec in files:
        dest = output_dir / filename
        _write_executable(dest, content, make_exec=is_exec)
        written.append(dest)
    return written


def build_docker(config: PortableConfig, output_dir: Path) -> list[Path]:
    """Generate Dockerfile and docker-compose.yml."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dockerfile = output_dir / "Dockerfile"
    compose = output_dir / "docker-compose.yml"
    dockerfile.write_text(render_dockerfile(config), encoding="utf-8")
    compose.write_text(render_docker_compose(config), encoding="utf-8")
    return [dockerfile, compose]
