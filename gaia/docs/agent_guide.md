# Gaia & PyIngestion — AI Agent Operational Guide

This guide covers how to operate `gaia` (CLI) and `pyingestion` (Python API) to extract structured data from documents in automated, token-efficient workflows.

---

## 1. CLI Workflow for AI Agents (Always Use `--headless`)

Always pass `--headless` when running from an agent shell to disable Rich TUI chrome, ANSI escape codes, and truncated tables.

### 4-Step Document Extraction Loop

#### Step 1 — Inspect the Document Layout
Extract the raw text of the first unit/page:
```bash
gaia --headless -d path/to/sample.pdf
```
*Auto-detects `.pdf`, `.docx`, and images (`.png`, `.jpg`, `.jpeg`, `.tiff`, `.bmp`). Override with `pdf-input`, `docx-input`, or `ocr-input` (plus `--pages-per-unit N` when records span multiple pages).*

#### Step 2 — Write Regex Rules in TOML (`rules.toml`)
- **Format**: TOML only (do NOT use JSON).
- **Use single-quoted literal strings (`'...'`)** so regex backslashes (`\s`, `\d`, `\.`) never need double-escaping.
- **Order matters**: `NativeRegexEngine` searches **sequentially** (`pos` advances to `match.end()` after each match). Declare sections in top-to-bottom document order.
- Capture group `1` (including named `(?P<name>...)`) is extracted when present; otherwise group `0`.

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

#### Step 3 — Validate Rules with Compact JSON Diagnostics
```bash
gaia --headless -t path/to/sample.pdf regex-transform -g rules.toml
```
- **Exit code `0`**: all `required = true` fields matched.
- **Exit code `1`**: one or more required fields are missing.
- **Stdout**: a single compact, untruncated JSON line:
```json
{"file": "sample.pdf", "rules": "rules.toml", "ok": true, "missing_required": [], "fields": {"customer_name": {"matched": true, "required": true, "value": "ACME CORP"}}}
```
Iterate on `rules.toml` until `"ok": true` and every extracted value is verified.

#### Step 4 — Execute & Stream Results (or Deliver `pipeline.toml`)
- **Stream JSONL to stdout** (auto-headless, constant memory, `SIGPIPE`-safe for `| head` / `| jq`):
  ```bash
  gaia --source path/to/pdfs pdf-input regex-transform -g rules.toml jsonl-output
  ```
- **Write to CSV / SQLite / JSONL file**:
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
- **Declarative `pipeline.toml`**:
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
  Run with: `gaia --headless --config pipeline.toml` (or `gaia --config pipeline.toml` for interactive TUI).

---

## 2. Writing Custom Local `.py` Plugins

Reference any local Python file as `path/to/file.py:ClassName` (or `path/to/file.py:factory_fn`):
- **Class plugin**: subclass `InputStream`, `TransformStream`, or `OutputStream` from `pyingestion`. Extra TOML keys (or CLI `--arg key=value`) are passed as `**kwargs` to `__init__`.
- **Factory plugin**: expose `def create_stream(cfg: dict[str, object]) -> TransformStream`.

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

## 3. Using `pyingestion` Programmatically (Linear & DAG Composition)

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

- **Linear**: `ChainedTransformStream.compose(t1, t2)` (`mypy`-verified sequential composition).
- **Parallel merge**: `ParallelTransformStream([t1, t2])` (merges dict outputs).
- **Conditional decision trees**: `BranchTransformStream(predicate, left, right)` (recursive; use `IdentityTransformStream` for pass-through branches).
- **Multi-sink fan-out**: `MultiOutputStream([out1, out2])`.
- Raising `ValueError` inside `transform()` records a failed unit via `session.log_failed_page` without aborting the batch.
