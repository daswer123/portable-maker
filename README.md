<div align="center">

# portable-maker

**Turn any Python, ML, FastAPI, or bot project into a truly relocatable folder in 30 seconds.**  
Powered by [`uv`](https://docs.astral.sh/uv/) and Astral standalone Python — zero Miniconda, zero hardcoded paths, zero hand-edited `.bat` jungles.

[![Version](https://img.shields.io/badge/version-2.0.0-0ea5e9?style=flat-square)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3b82f6?style=flat-square)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e?style=flat-square)](LICENSE)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Docker-6366f1?style=flat-square)](#three-ways-to-ship)

**English** | **[Русский](README.ru.md)**

</div>

---

<table>
  <tr>
    <td><strong>⚡ <a href="#30-second-quick-start">30-Second Start</a></strong><br/>Three commands from raw repo to portable bundle.</td>
    <td><strong>📦 <a href="#true-relocatability">Move Anywhere</a></strong><br/>Drag the folder to another drive or PC — it just runs.</td>
    <td><strong>🧠 <a href="#presets-that-read-the-room">Smart Presets</a></strong><br/>Auto-detects ML, FastAPI, bots, and CLI projects.</td>
  </tr>
  <tr>
    <td><strong>🚀 <a href="#three-ways-to-ship">3 Delivery Modes</a></strong><br/>Offline bundle, online bootstrapper, or Docker.</td>
    <td><strong>🧼 <a href="#isolated-by-default">Zero System Pollution</a></strong><br/><code>TMP</code>, HuggingFace, Torch, and <code>uv</code> caches stay inside.</td>
    <td><strong>🔥 <a href="#v1-vs-v2-why-the-rewrite">v1 → v2 Leap</a></strong><br/>Goodbye Miniconda ToS & fragile <code>.bat</code> copies.</td>
  </tr>
</table>

---

## v1 vs v2: Why the Rewrite

Old portable scripts worked — until you had to edit 6 `.bat`/`.sh` files by hand, fight Miniconda licensing, or watch a moved folder explode because of a baked-in absolute path.

| What used to hurt in v1 | How `portable-maker v2` solves it |
| :--- | :--- |
| Hand-editing `env.bat`, `env.sh`, `run.bat`, `clone.bat` | **One declarative `portable.toml`** validated with human-readable errors |
| Heavy Miniconda / Anaconda ToS & slow installs | **Astral standalone Python + `uv`** — installs in seconds, MIT/BSD friendly |
| Moving the folder broke venv paths and symlinks | **Strictly relative `runtime/`** — move or rename the folder anywhere, anytime |
| `update.sh` ran `pip install --no-deps` and broke upgrades | **Clean `uv pip install`** with full dependency resolution & CUDA index support |
| HuggingFace / Torch / temp files quietly filled `C:\Users` | **100% isolated caches** (`TMP`, `HF_HOME`, `TORCH_HOME`, `UV_CACHE_DIR`, `LOCALAPPDATA`) |
| Manually deleting dev scripts & SSH keys before zipping | **`--cut` distribution mode** + automatic SSH key stripping & cache cleanup |

---

## 30-Second Quick Start

Install `portable-maker` (requires [`uv`](https://docs.astral.sh/uv/getting-started/installation/) on your build machine):

```bash
uv tool install portable-maker
# or from source:
# uv pip install .
```

Now step into **any** Python project and run three commands:

```bash
pmaker init                  # Auto-detects project & writes portable.toml
pmaker check                 # Validates config, uv, and paths
pmaker build --archive zip   # Builds a self-contained, relocatable bundle
```

That's it. Hand the resulting folder or `.zip` to any user — they double-click `run.bat` (Windows) or run `./run.sh` (Linux/macOS), with **no Python installation required on their machine**.

---

## True Relocatability

Every bundle built by `pmaker build` is a self-contained island with zero references to your build machine:

```text
my-app-portable/
├── app/              # Your project code (cleaned of .venv, __pycache__, secrets)
├── runtime/
│   ├── python/       # Astral standalone Python
│   ├── venv/         # Relocatable virtual environment (relative links only)
│   └── tools/        # Optional portable ffmpeg / git / node
├── cache/            # Isolated HF_HOME, TORCH_HOME, UV_CACHE_DIR, XDG/LOCALAPPDATA
├── tmp/              # Isolated temp dir (auto-cleared on launch when clear_tmp = true)
├── run.sh / run.bat       # Main launcher (forwards all CLI arguments "$@" / %*)
├── update.sh / update.bat # Git pull + dependency sync (without --no-deps)
└── shell.sh / shell.bat   # Interactive dev shell (omitted in --cut mode)
```

Move `my-app-portable/` to a USB stick, rename it, or unpack it on a fresh machine — every path resolves dynamically from the script's own directory.

---

## Three Ways to Ship

Different projects need different delivery formats. One `portable.toml` powers all three:

| Command | Output | Best for |
| :--- | :--- | :--- |
| **`pmaker build`** | Full offline-ready folder (+ optional `.zip` / `.tar.gz`) | Non-technical users, ML WebUIs, USB/offline delivery, one-click releases |
| **`pmaker bootstrap`** | Tiny `install.bat` + `install.sh` + launchers (a few KB!) | Heavy PyTorch/ML repos where users download weights & wheels on first run |
| **`pmaker docker`** | Working `Dockerfile` + `docker-compose.yml` on `ghcr.io/astral-sh/uv` | Servers, cloud VMs, reproducible container deployments |

```bash
pmaker build --cut --archive tar.gz   # Clean user-facing archive (no dev shell)
pmaker bootstrap --output ./installer # Tiny online installer (PowerShell/curl + uv)
pmaker docker                         # Ready-to-run Dockerfile + docker-compose.yml
```

---

## Presets That Read the Room

`pmaker init` inspects your `requirements.txt`, `pyproject.toml`, and entry files (`app.py`, `main.py`, `bot.py`) to pick the right setup automatically — or force a preset explicitly:

```bash
pmaker init --preset ml       # PyTorch CUDA 12.4 index + portable FFmpeg + port 7860
pmaker init --preset fastapi  # Uvicorn entrypoint + port 8000
pmaker init --preset bot      # Telegram / Discord bot layout + clean cache isolation
pmaker init --preset cli      # Minimal standalone Python CLI tool
```

Ready-to-copy templates live in [`examples/`](examples/):
[`ml-gradio.toml`](examples/ml-gradio.toml) · [`fastapi.toml`](examples/fastapi.toml) · [`telegram-bot.toml`](examples/telegram-bot.toml) · [`cli-tool.toml`](examples/cli-tool.toml)

---

## Everything Else You Expect (Yes, It's Built In)

| | | | |
| :--- | :--- | :--- | :--- |
| **PyTorch CUDA shortcuts** (`cu124`, `cu126`, `cu128`, `cpu`) | **Custom PEP 503 indexes** (`index_url` & `extra_index_url`) | **Private Git repos** (build-time SSH key, auto-stripped after build) | **Pinned branches & commits** (`branch` + optional `commit`) |
| **Portable tools** (official `ffmpeg`, `git`, `node` — no Conda) | **Tool download cache** (reuses archives across builds) | **CLI argument forwarding** (`./run.sh --port 9000` works naturally) | **Custom runtime env** (`[runtime.env]` exported on every launch) |

---

## Isolated by Default

A real `portable.toml` takes ~20 readable lines:

```toml
[project]
name = "ml-studio"
entrypoint = "python app.py --listen"

[python]
version = "3.12"

[source]
path = "."

[deps]
requirements = "requirements.txt"
torch_cuda = "cu124"

[tools]
ffmpeg = true

[runtime]
clear_tmp = true
isolate_cache = true
port = 7860

[build]
archive = "zip"
cut = true
strip_ssh = true
```

---

## Development & Tests

```bash
uv sync --extra dev
uv run python -W error::SyntaxWarning -m compileall -q src tests
uv run pytest -v
uv build
```

The test suite includes a real Linux end-to-end portability test: it builds a standalone bundle with `pmaker build`, moves it to a brand-new path, deletes the original build directory, runs `run.sh` with CLI flags, and verifies that Python and every isolated cache variable point strictly inside the relocated folder.

---

<div align="center">

MIT License © Danil Boldyrev · Built for developers who are tired of *"works on my machine"*.

</div>
