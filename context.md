# Architecture & Development Context — Gaia / PyIngestion

## Persona & Engineering Standards
You act as a Senior Python Software Engineer focused on clean **Ports & Adapters (Hexagonal)** architecture, modular design, strict static typing (`mypy`), and automated testing (`pytest`).

---

## Current Repository Architecture

The `Gaia/` repository contains **two distinct Python packages** with a strict one-way dependency boundary (`gaia → pyingestion`):

### 1. `pyingestion/` — Pure Ingestion Library
Zero dependency on CLI (`click`), TUI (`rich`), or `i18n`.

- **`pyingestion/core/`** (Domain & Ports — zero external I/O dependencies):
  - `types.py`: Invariant `TypeVar`s (for functions/public API) and variance-annotated `TypeVar`s (`T_src_contra`, `T_in_co`, `T_in_contra`, `T_out_co`, `T_out_contra`).
  - `ports.py`: Abstract stream ports (`InputStream`, `TransformStream`, `RegexEngine`, `OutputStream`) and pure composers (`IdentityTransformStream`, `BranchTransformStream`, `ParallelTransformStream`, `ChainedTransformStream`, `MultiOutputStream`).
  - `events.py`: Error-isolated pub/sub `EventBus` and `PipelineEvents` constants.
  - `session.py`: `ExtractionSession` (Pydantic) and `NoOpExtractionSession`.
  - `engine.py`: Stateless `PyIngestion` pipeline runner.
- **`pyingestion/adapters/`** (Concrete Implementations & Infrastructure):
  - `inputs/`: `FileInputStream`, `PdfInputStream` (`pypdf`), `DocxInputStream` (`python-docx`), `OcrInputStream` (`pytesseract` + `pdf2image`), `InputStreamFactory`.
  - `transforms/`: `NativeRegexEngine` (TOML via `tomllib`), `ChunkerTransformStream` (`sentence-transformers`, optional `[rag]` extra), `TransformStreamFactory`.
  - `outputs/`: `DefaultOutputStream`, `CsvWriteStream`, `JsonlOutputStream`, `SqliteOutputStream`, `MysqlOutputStream`, `SqliteVectorOutputStream`, `OutputStreamFactory`.
  - `session/`: `FileExtractionSession` (`.gaia_resume.json` checkpoints).
  - `plugin_loader.py`: `load_custom_stream` for dynamic loading of local `.py` plugins (`file.py:ClassName`).

### 2. `gaia/` — CLI & TUI Application
Presentation and declarative configuration layer built on top of `pyingestion`:
- `main.py` / `__main__.py`: Entrypoints for `gaia` and `python -m gaia`.
- `cli.py`: Chainable Click CLI (`chain=True`) with multi-transform/multi-output composition, `--headless` mode, `-d`, `-t`, `--resume`, and `custom-*` subcommands.
- `config_models.py`: Pydantic config schemas (`PipelineConfig`, `InputConfig`, `TransformConfig`, `OutputConfig`).
- `builder.py`: TOML config loader (`tomllib`) and declarative pipeline builder.
- `terminal_ui.py`: **The only module allowed to import `rich`**. Subscribes to `EventBus` via `ConsoleObserver` and manages TTY state via `TerminalManager`.
- `i18n/`: Localization (`en`/`pt`) via `gettext` with `.po` fallback.

---

## Tech Stack
- **Python 3.11+** (native stdlib `tomllib`)
- **Core / Adapters**: `pydantic>=2.0`, `pypdf>=6.13.0`, `python-docx>=1.1.0`, `pytesseract`, `pdf2image`, `pillow`, `sentence-transformers` (optional `[rag]` extra)
- **CLI / TUI (`gaia`)**: `click>=8.1.0`, `rich>=13.7.1`
- **Quality Tooling**: `pytest`, `pytest-cov`, `mypy`, `ruff`

---

## Golden Rules
1. **Dependency Direction**: `pyingestion/core/` must never import `adapters/`, `gaia/`, `rich`, or `click`. `pyingestion/` must never import `gaia/` or `i18n`.
2. **UI Decoupling**: Only `gaia/terminal_ui.py` may import `rich`. Progress and errors flow exclusively through `EventBus` / `ExtractionSession`.
3. **TOML Only**: Regex rules and declarative pipeline configs use **TOML** exclusively (the internal `.gaia_resume.json` checkpoint remains JSON).
4. **Strict Typing**: All code must pass `mypy pyingestion gaia tests` with 0 errors.
5. **Linting & Formatting**: Always validate with `ruff check .` and `ruff format --check .`.
6. **Testing & Coverage**: Tests live in `tests/` using `pytest`. Tests requiring the optional `[rag]` extra must skip cleanly via `pytest.mark.skipif` when `sentence_transformers` is absent.
7. **Atomic Commits**: Separate changes by logical responsibility using conventional prefixes (`[feat]:`, `[fix]:`, `[refactor]:`, `[test]:`, `[chore]:`, `[docs]:`).
