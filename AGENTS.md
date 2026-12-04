# AGENTS.md — AI Agent Guide for Gaia & PyIngestion

This document gives AI agents everything needed to **(1) operate `gaia` / `pyingestion` to extract structured data from documents** and **(2) develop safely inside this repository**.

---

## Part 1: Using `gaia` (CLI Workflow for AI Agents)

`gaia` is designed for token-efficient, deterministic automation. Always use `--headless` when running from an agent shell to avoid Rich TUI chrome, ANSI codes, and truncated tables.

### Recommended 4-Step Document Extraction Loop

#### Step 1 — Inspect the Document Layout
Extract the raw text of the first unit/page (no UI banners):
```bash
gaia --headless -d path/to/sample.pdf
```
*Note: `gaia` auto-detects `.pdf`, `.docx`, and image files (`.png`, `.jpg`, `.tiff`, `.bmp`) for `-d` and `-t`. Override with `pdf-input`, `docx-input`, or `ocr-input` (and `--pages-per-unit N` if records span multiple pages).*

#### Step 2 — Write Regex Rules in TOML (`rules.toml`)
- **Format**: TOML only (do NOT use JSON).
- **Use single-quoted literal strings (`'...'`)** for regexes so backslashes (`\s`, `\d`, `\.`) are never double-escaped.
- **Order matters**: `NativeRegexEngine` searches **sequentially** (`pos` advances to `match.end()` after each matched field). Declare sections in the exact top-to-bottom order they appear in the document.
- If a regex contains capture groups, group `1` is extracted (named group `(?P<name>...)` counts as group 1); otherwise group `0` is extracted.

```toml
[customer_name]
regex = 'Name:\s+(?P<customer_name>.+?)\s{2,}'
required = true

[document_id]
regex = 'Doc ID:\s+(?P<document_id>[A-Z0-9.-]+)'
required = true

[notes]
regex = 'Notes:\s+(?P<notes>[^\n]+)'
required = false
default = ""
flags = ["IGNORECASE"]
```

#### Step 3 — Validate Rules with Compact JSON Output
```bash
gaia --headless -t path/to/sample.pdf regex-transform -g rules.toml
```
- **Exit code `0`**: all `required = true` fields matched.
- **Exit code `1`**: one or more required fields are missing.
- **Stdout**: a single compact JSON line with complete, untruncated values:
```json
{"file": "sample.pdf", "rules": "rules.toml", "ok": true, "missing_required": [], "fields": {"customer_name": {"matched": true, "required": true, "value": "ACME CORP"}}}
```
Iterate on `rules.toml` until `"ok": true` and every field value is verified.

#### Step 4 — Execute & Stream Results (or Deliver a `pipeline.toml`)
- **Stream JSONL to stdout** (automatically runs headless, constant memory, `SIGPIPE`-safe):
  ```bash
  gaia --source path/to/pdfs pdf-input regex-transform -g rules.toml jsonl-output
  ```
- **Write to CSV / SQLite / JSONL file** (add `--headless` to suppress TUI):
  ```bash
  gaia --headless --source path/to/pdfs pdf-input regex-transform -g rules.toml csv-output -o out.csv
  gaia --headless --source path/to/pdfs pdf-input regex-transform -g rules.toml sqlite-output --db out.db --table records
  ```
- **Chain multiple transforms and/or multiple outputs**:
  ```bash
  gaia --source path/to/pdfs \
    pdf-input \
    regex-transform -g rules.toml \
    custom-transform --target ./normalize.py:NormalizeTransform --arg tag=prod \
    jsonl-output \
    csv-output -o backup.csv
  ```
- **Or deliver a self-contained `pipeline.toml`** for the user:
  ```toml
  source = "path/to/pdfs"

  [input]
  type = "pdf"
  pages_per_unit = 1
  recursive = false

  [[transform]]
  type = "regex"
  config_file = "rules.toml"

  [[transform]]
  type = "custom"
  target = "normalize.py:NormalizeTransform"
  tag = "prod"

  [output]
  type = "csv"
  path = "results.csv"
  ```
  Run with: `gaia --config pipeline.toml` (or `gaia --headless --config pipeline.toml`).

---

## Part 2: Writing Custom `.py` Plugins

When regex extraction needs post-processing (type conversion, normalization, enrichment, filtering) or a custom file reader/writer, create a local `.py` file and reference it as `path/to/file.py:ClassName`.

### Contract
- **Class plugin**: subclass `InputStream`, `TransformStream`, or `OutputStream` from `pyingestion`. Extra TOML keys (or CLI `--arg key=value` flags) are passed as `**kwargs` to `__init__`.
- **Factory plugin**: alternatively expose `def create_stream(cfg: dict[str, object]) -> TransformStream`.

### Example Custom Transform Plugin
```python
# normalize.py
from pyingestion import TransformStream


class NormalizeTransform(TransformStream[dict[str, str], dict[str, object]]):
    def __init__(self, tag: str = "default"):
        self.tag = tag

    def transform(self, data: dict[str, str]) -> dict[str, object]:
        amount = float(data.get("amount", "0").replace(".", "").replace(",", "."))
        return {**data, "amount_float": amount, "tag": self.tag}
```

---

## Part 3: Using `pyingestion` Programmatically (Python API)

Import all public classes from the top-level `pyingestion` package:

```python
from pyingestion import (
    BranchTransformStream,
    ChainedTransformStream,
    CsvWriteStream,
    DefaultOutputStream,
    DocxInputStream,
    EventBus,
    ExtractionSession,
    IdentityTransformStream,
    InputStream,
    JsonlOutputStream,
    MultiOutputStream,
    NativeRegexEngine,
    OcrInputStream,
    OutputStream,
    ParallelTransformStream,
    PdfInputStream,
    PipelineEvents,
    PyIngestion,
    SqliteOutputStream,
    TransformStream,
)
```

### Core Pipeline Semantics (Linear & DAG Composition)
1. `InputStream[T_src, T_in].read(source, session=None)` yields units lazily (`Generator`).
2. `PyIngestion.process(source, input_stream, transform_stream, output_stream, session=None) -> bool` skips blank `str` units, calls `transform_stream.transform(unit)`, and passes the result to `output_stream.write(item)`.
3. Raising `ValueError` inside `transform()` marks that unit as a failed page (logged via `session.log_failed_page`) without aborting the rest of the batch.
4. **DAG & Tree Composition** (Python API): combine pure stream composers recursively to build complex topologies without leaving `PyIngestion`:
   - `ChainedTransformStream.compose(t1, t2)` — `mypy`-verified sequential pipeline (`A → B → C`).
   - `ParallelTransformStream([t1, t2])` — parallel fan-out merging multiple dict-producing transforms.
   - `BranchTransformStream(predicate, left, right)` — recursive binary decision tree (use `IdentityTransformStream` for pass-through branches, or wrap an `OutputStream` in a thin pass-through `TransformStream` to route conditionally to different sinks).
   - `MultiOutputStream([out1, out2])` — fan-out to multiple outputs simultaneously.
   - *(Note: the `gaia` CLI intentionally stays linear — `Input → Transform* → Output*`; use the Python API when building branching trees/DAGs.)*

---

## Part 4: Developing Inside This Repository

### Package Boundaries (Strict)
- `pyingestion/core/` — Pure domain & ports. **Never** import `pyingestion.adapters`, `gaia`, `rich`, `click`, `pypdf`, or database drivers here.
- `pyingestion/adapters/` — Concrete inputs, transforms, outputs, session persistence, and `plugin_loader.py`. **Never** import `gaia` or `i18n` here.
- `gaia/` — CLI (`cli.py`), TOML config/builder (`config_models.py`, `builder.py`), `i18n/`, and Rich TUI (`terminal_ui.py`). Only `gaia/terminal_ui.py` may import `rich`.

### Verification Commands (Run Before Any Commit)
```bash
# Tests + coverage (pyingestion & gaia, configured in pyproject.toml)
pytest -v --cov --cov-report=term-missing

# Static typing (must report 0 errors)
mypy pyingestion gaia tests

# Linting & formatting
ruff check .
ruff format --check .
```

### Conventions
- **Python**: `>=3.11`, strict type annotations everywhere.
- **Configs & rules**: TOML only (`tomllib`). Internal checkpoint `.gaia_resume.json` remains JSON.
- **Optional dependencies**: `[rag]` (`sentence-transformers`) is optional; tests requiring it must be skipped via `pytest.mark.skipif` when absent.
- **Commits**: Atomic commits with bracketed conventional prefixes (`[feat]:`, `[fix]:`, `[refactor]:`, `[test]:`, `[chore]:`, `[docs]:`).
