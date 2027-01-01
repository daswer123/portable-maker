<div align="center">

# portable-maker

**Упакуй любой Python, ML, FastAPI или бот-проект в по-настоящему переносимую папку за 30 секунд.**  
На базе [`uv`](https://docs.astral.sh/uv/) и Astral standalone Python — без Miniconda, без зашитых абсолютных путей и без ручной правки пачки `.bat`-файлов.

[![Version](https://img.shields.io/badge/version-2.0.0-0ea5e9?style=flat-square)](pyproject.toml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3b82f6?style=flat-square)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e?style=flat-square)](LICENSE)
[![Platforms](https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Docker-6366f1?style=flat-square)](#три-способа-отдать-проект)

**[English](README.md)** | **Русский**

</div>

---

<table>
  <tr>
    <td><strong>⚡ <a href="#быстрый-старт-за-30-секунд">Старт за 30 секунд</a></strong><br/>Три команды от обычной репы до готовой сборки.</td>
    <td><strong>📦 <a href="#настоящая-переносимость">Переноси куда угодно</a></strong><br/>Перетащи папку на другой диск или ПК — всё работает.</td>
    <td><strong>🧠 <a href="#умные-пресеты">Умные пресеты</a></strong><br/>Сам узнаёт ML, FastAPI, ботов и CLI-утилиты.</td>
  </tr>
  <tr>
    <td><strong>🚀 <a href="#три-способа-отдать-проект">3 формата выдачи</a></strong><br/>Автономный бандл, онлайн-установщик или Docker.</td>
    <td><strong>🧼 <a href="#пример-portabletoml">Чистая система</a></strong><br/><code>TMP</code>, HuggingFace, Torch и кэш <code>uv</code> остаются внутри папки.</td>
    <td><strong>🔥 <a href="#v1--v2-что-изменилось">Рывок v1 → v2</a></strong><br/>Прощай, Miniconda ToS и хрупкие скрипты.</td>
  </tr>
</table>

---

## v1 → v2: что изменилось

Старый v1 выручал, пока не приходилось руками править шесть `.bat`/`.sh` файлов, обходить лицензию Miniconda или чинить сломанные пути после переноса папки.

| Как было больно в v1 | Как стало в `portable-maker v2` |
| :--- | :--- |
| Ручная правка `env.bat`, `env.sh`, `run.bat`, `clone.bat` | **Один понятный `portable.toml`** с человеческими ошибками валидации |
| Тяжёлая Miniconda, Anaconda ToS и долгие установки | **Astral standalone Python + `uv`** — ставится за секунды, без лишних лицензий |
| Перенос папки ломал `venv` и абсолютные симлинки | **Строго относительный `runtime/`** — переименовывай и переноси куда угодно |
| `update.sh` делал `pip install --no-deps` и ломал пакеты | **Корректный `uv pip install`** с разрешением зависимостей и CUDA-индексами |
| Кэши HuggingFace / Torch / temp тихо забивали `C:\Users` | **Полная изоляция кэшей** (`TMP`, `HF_HOME`, `TORCH_HOME`, `UV_CACHE_DIR`, `LOCALAPPDATA`) |
| Ручная чистка dev-скриптов и SSH-ключей перед архивацией | **Режим `--cut`** для раздачи юзерам + автоудаление SSH-ключей и кэшей |

---

## Быстрый старт за 30 секунд

Установи `portable-maker` (на сборочной машине нужен только [`uv`](https://docs.astral.sh/uv/getting-started/installation/)):

```bash
uv tool install portable-maker
# или из исходников:
# uv pip install .
```

Зайди в папку **любого** Python-проекта и выполни три команды:

```bash
pmaker init                  # Сам распознает проект и создаст portable.toml
pmaker check                 # Проверит конфиг, uv и пути
pmaker build --archive zip   # Соберёт автономную переносимую сборку
```

Готово. Отдай папку или `.zip` пользователю — он запускает `run.bat` (Windows) или `./run.sh` (Linux/macOS), и **Python на его компьютере вообще не нужен**.

---

## Настоящая переносимость

Каждый бандл, собранный через `pmaker build`, полностью автономен и не хранит ни одного пути к твоей машине:

```text
my-app-portable/
├── app/              # Код проекта (без .venv, __pycache__ и секретов)
├── runtime/
│   ├── python/       # Автономный Python от Astral
│   ├── venv/         # Переносимое окружение (только относительные ссылки)
│   └── tools/        # Опциональные портативные ffmpeg / git / node
├── cache/            # Изолированные HF_HOME, TORCH_HOME, UV_CACHE_DIR, XDG/LOCALAPPDATA
├── tmp/              # Временные файлы (автоочистка при запуске, если clear_tmp = true)
├── run.sh / run.bat       # Главный запуск (пробрасывает все аргументы "$@" / %*)
├── update.sh / update.bat # Обновление через git pull + синхронизация зависимостей
└── shell.sh / shell.bat   # Интерактивный терминал среды (убирается в режиме --cut)
```

Перенеси `my-app-portable/` на флешку, переименуй папку или распакуй на чистой системе — все пути вычисляются на лету от папки запуска.

---

## Три способа отдать проект

Разным проектам нужен разный формат доставки. Один `portable.toml` закрывает все три:

| Команда | Что создаёт | Когда выбирать |
| :--- | :--- | :--- |
| **`pmaker build`** | Готовая офлайн-папка (+ опционально `.zip` / `.tar.gz`) | Конечные пользователи, ML WebUI, перенос на флешке, релиз «распаковал и запустил» |
| **`pmaker bootstrap`** | Лёгкие `install.bat` + `install.sh` + лаунчеры (пара КБ!) | Тяжёлые PyTorch/ML проекты, где окружение ставится у юзера при первом запуске |
| **`pmaker docker`** | Рабочие `Dockerfile` + `docker-compose.yml` на `ghcr.io/astral-sh/uv` | Серверы, VPS и воспроизводимый деплой в контейнерах |

```bash
pmaker build --cut --archive tar.gz   # Чистый архив для юзеров (без shell-скрипта)
pmaker bootstrap --output ./installer # Лёгкий онлайн-установщик (PowerShell/curl + uv)
pmaker docker                         # Готовые Dockerfile + docker-compose.yml
```

---

## Умные пресеты

`pmaker init` сам смотрит на `requirements.txt`, `pyproject.toml` и точки входа (`app.py`, `main.py`, `bot.py`) и подбирает подходящую конфигурацию — либо задай пресет явно:

```bash
pmaker init --preset ml       # Индекс PyTorch CUDA 12.4 + портативный FFmpeg + порт 7860
pmaker init --preset fastapi  # Запуск через Uvicorn + порт 8000
pmaker init --preset bot      # Конфиг для Telegram / Discord бота с изоляцией кэша
pmaker init --preset cli      # Минималистичная переносимая CLI-утилита
```

Готовые примеры лежат в [`examples/`](examples/):
[`ml-gradio.toml`](examples/ml-gradio.toml) · [`fastapi.toml`](examples/fastapi.toml) · [`telegram-bot.toml`](examples/telegram-bot.toml) · [`cli-tool.toml`](examples/cli-tool.toml)

---

## Всё остальное, к чему ты привык (да, это тоже есть)

| | | | |
| :--- | :--- | :--- | :--- |
| **Шорткаты PyTorch CUDA** (`cu124`, `cu126`, `cu128`, `cpu`) | **Свои индексы пакетов** (`index_url` и `extra_index_url`) | **Приватные Git-репы** (SSH-ключ на сборке с автоочисткой) | **Фиксация веток и коммитов** (`branch` + `commit`) |
| **Портативные утилиты** (официальные `ffmpeg`, `git`, `node` без Conda) | **Кэш загрузок утилит** (повторные сборки без перекачки) | **Проброс аргументов** (`./run.sh --port 9000` работает из коробки) | **Свои переменные среды** (`[runtime.env]` при каждом запуске) |

---

## Пример `portable.toml`

Весь конфиг сборки помещается в 20 читаемых строк:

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

## Разработка и тесты

```bash
uv sync --extra dev
uv run python -W error::SyntaxWarning -m compileall -q src tests
uv run pytest -v
uv build
```

В наборе тестов есть реальный E2E-тест переносимости на Linux: собирает автономный бандл через `pmaker build`, переносит папку в совершенно другой каталог, удаляет исходную папку сборки, запускает `run.sh` с аргументами и проверяет, что Python и все изолированные кэши указывают строго внутрь нового пути.

---

<div align="center">

MIT License © Danil Boldyrev · Сделано для тех, кто устал от «у меня на машине всё работало».

</div>
