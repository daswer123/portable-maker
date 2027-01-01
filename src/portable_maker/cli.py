"""Friendly Rich-powered CLI for portable-maker (`pmaker` / `portable-maker`)."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from portable_maker import __version__
from portable_maker.builder import BuildError, build_bootstrap, build_bundle, build_docker, ensure_uv
from portable_maker.config import ConfigError, load_config, render_toml
from portable_maker.presets import VALID_PRESETS, create_config_from_preset

console = Console()
err_console = Console(stderr=True)


def _cmd_init(args: argparse.Namespace) -> int:
    output = Path(args.output)
    if output.exists() and not args.force:
        err_console.print(
            f"[red]Error:[/red] {output} already exists. Pass [bold]--force[/bold] to overwrite."
        )
        return 1

    directory = output.resolve().parent
    config, chosen_preset = create_config_from_preset(preset=args.preset, directory=directory)
    output.write_text(render_toml(config), encoding="utf-8")

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_row("[cyan]Preset[/cyan]", chosen_preset)
    table.add_row("[cyan]Project[/cyan]", config.project.name)
    table.add_row("[cyan]Python[/cyan]", config.python.version)
    table.add_row("[cyan]Entrypoint[/cyan]", config.project.entrypoint)
    deps_summary = config.deps.requirements or ("pyproject.toml" if config.deps.pyproject else "(none detected)")
    table.add_row("[cyan]Deps[/cyan]", deps_summary)

    console.print(
        Panel(
            table,
            title=f"[green]Created {output}[/green]",
            subtitle="Next: pmaker check && pmaker build",
            border_style="green",
        )
    )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = load_config(config_path)
    config_dir = config_path.resolve().parent

    issues: list[str] = []
    warnings: list[str] = []

    try:
        uv_path = ensure_uv()
    except BuildError as exc:
        uv_path = None
        issues.append(str(exc))

    if config.source.git_url:
        if not shutil.which("git"):
            issues.append("source.git_url is set, but `git` is not found in PATH.")
        if config.source.ssh_key:
            key_path = Path(config.source.ssh_key)
            if not key_path.is_absolute():
                key_path = (config_dir / key_path).resolve()
            if not key_path.is_file():
                issues.append(f"source.ssh_key not found: {key_path}")
    else:
        src_path = Path(config.source.path or ".")
        if not src_path.is_absolute():
            src_path = (config_dir / src_path).resolve()
        if not src_path.is_dir():
            issues.append(f"source.path directory not found: {src_path}")
        elif config.deps.requirements and not (src_path / config.deps.requirements).is_file():
            warnings.append(f"deps.requirements '{config.deps.requirements}' not found in {src_path}")

    table = Table(title=f"portable-maker v{__version__} — Config Check", show_header=True)
    table.add_column("Check", style="cyan")
    table.add_column("Value")
    table.add_row("Config", str(config_path))
    table.add_row("Project", f"{config.project.name} ({config.project.entrypoint})")
    table.add_row("Python", config.python.version)
    table.add_row("uv", uv_path or "[red]missing[/red]")
    table.add_row("Target", config.build.target)
    table.add_row("Archive", config.build.archive)
    console.print(table)

    for warn in warnings:
        console.print(f"[yellow]Warning:[/yellow] {warn}")
    if issues:
        for issue in issues:
            err_console.print(f"[red]Error:[/red] {issue}")
        return 1

    console.print("[green]All checks passed.[/green]")
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = load_config(config_path)
    config_dir = config_path.resolve().parent

    console.print(f"[cyan]Building portable bundle for[/cyan] [bold]{config.project.name}[/bold]...")
    result = build_bundle(
        config,
        config_dir,
        target_override=args.target,
        archive_override=args.archive,
        cut_override=True if args.cut else None,
        output_override=Path(args.output) if args.output else None,
    )

    lines = [
        f"[bold]Bundle:[/bold]    {result.bundle_dir}",
        f"[bold]Target:[/bold]    {result.target} (Python {result.python_version})",
        f"[bold]Launchers:[/bold] {', '.join(result.launchers)}",
    ]
    if result.tools_installed:
        lines.append(f"[bold]Tools:[/bold]     {', '.join(result.tools_installed)}")
    if result.archive_path:
        lines.append(f"[bold]Archive:[/bold]   {result.archive_path}")

    console.print(Panel("\n".join(lines), title="[green]Build Complete[/green]", border_style="green"))
    return 0


def _cmd_bootstrap(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = load_config(config_path)
    out_dir = Path(args.output) if args.output else (config_path.resolve().parent / config.build.output_dir / f"{config.project.name}-bootstrap")
    files = build_bootstrap(config, out_dir)
    console.print(
        Panel(
            "\n".join(f"• {f.name}" for f in files),
            title=f"[green]Bootstrap Installers Ready ({out_dir})[/green]",
            border_style="green",
        )
    )
    return 0


def _cmd_docker(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    config = load_config(config_path)
    out_dir = Path(args.output) if args.output else config_path.resolve().parent
    files = build_docker(config, out_dir)
    console.print(
        Panel(
            "\n".join(f"• {f}" for f in files),
            title="[green]Docker Files Ready[/green]",
            subtitle="Next: docker compose up --build",
            border_style="green",
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pmaker",
        description="Package any Python, ML, FastAPI, or bot project into a relocatable portable bundle.",
    )
    parser.add_argument("--version", action="version", version=f"portable-maker {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a portable.toml with smart project auto-detection")
    p_init.add_argument("--preset", choices=VALID_PRESETS, default=None, help="Preset template (auto-detected if omitted)")
    p_init.add_argument("--output", default="portable.toml", help="Output config path (default: portable.toml)")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing portable.toml")
    p_init.set_defaults(func=_cmd_init)

    p_check = sub.add_parser("check", help="Validate portable.toml and verify uv/source paths")
    p_check.add_argument("config", nargs="?", default="portable.toml", help="Path to portable.toml")
    p_check.set_defaults(func=_cmd_check)

    p_build = sub.add_parser("build", help="Build a self-contained, relocatable portable bundle")
    p_build.add_argument("config", nargs="?", default="portable.toml", help="Path to portable.toml")
    p_build.add_argument("--target", choices=("auto", "linux", "windows"), default=None, help="Target OS launchers")
    p_build.add_argument("--archive", choices=("none", "zip", "tar.gz"), default=None, help="Archive format")
    p_build.add_argument("--cut", action="store_true", help="Distribution mode (omit shell helper)")
    p_build.add_argument("--output", default=None, help="Override build.output_dir")
    p_build.set_defaults(func=_cmd_build)

    p_boot = sub.add_parser("bootstrap", help="Generate lightweight online installers (install.bat + install.sh)")
    p_boot.add_argument("config", nargs="?", default="portable.toml", help="Path to portable.toml")
    p_boot.add_argument("--output", default=None, help="Output directory")
    p_boot.set_defaults(func=_cmd_bootstrap)

    p_docker = sub.add_parser("docker", help="Generate Dockerfile and docker-compose.yml")
    p_docker.add_argument("config", nargs="?", default="portable.toml", help="Path to portable.toml")
    p_docker.add_argument("--output", default=None, help="Output directory")
    p_docker.set_defaults(func=_cmd_docker)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, BuildError) as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        return 1
    except KeyboardInterrupt:
        err_console.print("\n[yellow]Interrupted.[/yellow]")
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
