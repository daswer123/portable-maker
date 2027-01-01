"""Unit tests for portable_maker.config."""

from __future__ import annotations

from pathlib import Path

import pytest

from portable_maker.config import (
    DEFAULT_NODE_VERSION,
    ConfigError,
    DepsConfig,
    PortableConfig,
    ToolsConfig,
    load_config,
    render_toml,
)


def test_default_config_is_valid() -> None:
    cfg = PortableConfig()
    assert cfg.project.name == "my-app"
    assert cfg.python.version == "3.12"
    assert cfg.python.minor_version == "3.12"
    assert cfg.source.path == "."
    assert cfg.runtime.clear_tmp is True
    assert cfg.runtime.isolate_cache is True
    assert cfg.build.strip_ssh is True


def test_source_git_url_does_not_force_local_path() -> None:
    cfg = PortableConfig.model_validate(
        {"source": {"git_url": "https://github.com/example/demo.git"}}
    )
    assert cfg.source.git_url == "https://github.com/example/demo.git"
    assert cfg.source.path is None


def test_deps_torch_cuda_index_resolution() -> None:
    deps = DepsConfig(
        torch_cuda="cu124",
        extra_index_url=[
            "https://download.pytorch.org/whl/cu124",
            "https://example.org/simple",
        ],
    )
    assert deps.resolved_extra_index_urls() == [
        "https://download.pytorch.org/whl/cu124",
        "https://example.org/simple",
    ]


def test_tools_node_normalization() -> None:
    assert ToolsConfig(node=True).node == DEFAULT_NODE_VERSION
    assert ToolsConfig(node=False).node is None
    assert ToolsConfig(node="v20.18.0").node == "20.18.0"
    with pytest.raises(ValueError):
        ToolsConfig(node="not-a-version")


def test_toml_roundtrip(tmp_path: Path) -> None:
    original = PortableConfig.model_validate(
        {
            "project": {"name": "demo-app", "entrypoint": "python run.py"},
            "python": {"version": "3.12.8"},
            "source": {"path": "."},
            "deps": {"requirements": "requirements.txt", "torch_cuda": "cu128", "packages": ["rich"]},
            "tools": {"git": True, "ffmpeg": True, "node": "22.14.0"},
            "runtime": {"port": 7860, "env": {"FOO": "bar"}},
            "build": {"archive": "zip", "cut": True},
        }
    )
    toml_path = tmp_path / "portable.toml"
    toml_path.write_text(render_toml(original), encoding="utf-8")
    loaded = load_config(toml_path)
    assert loaded.project.name == "demo-app"
    assert loaded.python.version == "3.12.8"
    assert loaded.deps.torch_cuda == "cu128"
    assert loaded.deps.packages == ["rich"]
    assert loaded.tools.node == "22.14.0"
    assert loaded.runtime.env == {"FOO": "bar"}
    assert loaded.build.cut is True


def test_load_config_human_errors(tmp_path: Path) -> None:
    missing = tmp_path / "missing.toml"
    with pytest.raises(ConfigError, match="pmaker init"):
        load_config(missing)

    bad = tmp_path / "bad.toml"
    bad.write_text('[project]\nname = "../evil"\nunknown_key = 123\n', encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(bad)
    text = str(exc_info.value)
    assert "project.name" in text
    assert "project.unknown_key" in text
