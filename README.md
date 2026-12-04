# Gaia & PyIngestion — Modular Document Data Ingestion System

**Gaia** is a document data ingestion and extraction project split into two cleanly separated Python packages in the same repository:

- **`pyingestion`** — Pure, typed ingestion library built on a **Ports & Adapters (Hexagonal)** architecture (`core/` + `adapters/`), with zero dependency on CLI or terminal UI frameworks.
- **`gaia`** — Command-Line Application and interactive Terminal UI (Click + Rich + i18n) powered by `pyingestion`, designed for both human operators and automated/AI-agent workflows (`--headless`, streaming JSONL, TOML rules, and local `.py` plugins).

---

## Key Features

- **Clean Separation (`pyingestion` vs. `gaia`)**:
  - Use `pyingestion` programmatically without pulling in CLI/TUI concerns.
  - Use `gaia` from the shell for interactive TUI runs or headless UNIX pipelines.
- **Compile-Time Generic Stream Safety**:
  - `InputStream[T_src_contra, T_in_co]`, `TransformStream[T_in_contra, T_out_co]`, and `OutputStream[T_out_contra]` use variance-annotated generics verified by `mypy`.
  - Type-safe transform chaining via `ChainedTransformStream.compose(...)`, parallel merging via `ParallelTransformStream`, conditional trees via `BranchTransformStream`, and fan-out via `MultiOutputStream`.
- **Built-In Document Parsers**:
  - **PDF** (`PdfInputStream`, layout-aware extraction via `pypdf`).
  - **DOCX** (`DocxInputStream`, page-break & table extraction via `python-docx`).
  - **OCR** (`OcrInputStream`, images & scanned PDFs via `pytesseract` + `pdf2image`).
- **TOML-Only Rules & Pipeline Configuration**:
  - Standardized on **TOML** (Python 3.11+ native `tomllib`) for both regex extraction rules and declarative pipeline definitions — literal `'...'` strings eliminate regex double-escaping.
- **Headless Mode & Streaming JSONL (AI-Agent & UNIX Pipe Friendly)**:
  - `gaia --headless -d <file>` dumps raw extracted text with zero UI chrome.
  - `gaia --headless -t <file> regex-transform -g rules.toml` returns compact, untruncated JSON diagnostics.
  - `jsonl-output` streams one JSON object per line to `stdout` (or file) in constant memory, with clean `SIGPIPE` handling for pipes like `| head` or `| jq`.
- **Local `.py` Custom Plugins**:
  - Load custom `InputStream`, `TransformStream`, or `OutputStream` classes/factories directly from any local Python file (`path/to/plugin.py:ClassName`) via CLI or `pipeline.toml`.
- **Optional RAG Pipeline**:
  - `ChunkerTransformStream` (`sentence-transformers`) + `SqliteVectorOutputStream` via the optional `[rag]` extra.
- **Event-Driven TUI, Session Resume & i18n**:
  - Decoupled `EventBus` (`PipelineEvents`) driving a real-time `rich.live` dashboard with `ESC`/`Ctrl+C` graceful cancellation, `.gaia_resume.json` checkpoints (`--resume`), and `en`/`pt` localization.

---

## Use Cases & Pipeline Patterns

Because `pyingestion` is built on generic `InputStream → TransformStream → OutputStream` ports with custom `.py` plugin support, it adapts to far more than just PDF-to-CSV:

| Workflow | Input | Transform(s) | Output |
| :--- | :--- | :--- | :--- |
| **Document ETL** (invoices, receipts, fines, forms) | `PdfInputStream` / `DocxInputStream` / `OcrInputStream` | `NativeRegexEngine` → custom normalization plugin | `CsvWriteStream` / `SqliteOutputStream` / `MysqlOutputStream` |
| **RAG Ingestion** (semantic search & LLM knowledge bases) | `PdfInputStream` / `DocxInputStream` | `ChunkerTransformStream` | `SqliteVectorOutputStream` (or custom vector DB plugin) |
| **Web Scraping / API Ingestion** | Custom HTTP/HTML `InputStream` (lazy generator) | HTML parser / cleaner + validation `TransformStream` | `SqliteOutputStream` / `JsonlOutputStream` / custom Excel writer |
| **AI-Agent Document Automation** | `gaia --headless -d` (inspect) | `rules.toml` iterated via `gaia --headless -t` | `jsonl-output` piped to `jq` or downstream tools |
| **Conditional ETL & Fan-Out** | Any `InputStream` | `BranchTransformStream` + `ChainedTransformStream` | `MultiOutputStream` (e.g., JSONL stream + CSV/DB archive) |

---

## Pipeline Architecture (Linear, Trees & DAGs)

Every pipeline is built by composing three generic, variance-checked ports — `InputStream`, `TransformStream`, and `OutputStream`. While the **`gaia` CLI** focuses on ergonomic linear pipelines (`Input → Transform* → Output*`), the **`pyingestion` Python API** lets you compose arbitrary **Directed Acyclic Graphs (DAGs)** and conditional **decision trees** by combining four pure built-in composers:

- **`ChainedTransformStream`** — Sequential composition (`T1 → T2 → T3`), type-checked at compile time via `.compose(...)`.
- **`ParallelTransformStream`** — Runs multiple transforms on the same unit and merges their dict outputs (`T → [T_a, T_b] → merged dict`).
- **`BranchTransformStream`** — Binary conditional router (`predicate(data)` → `left` or `right`). Either branch can itself be a `ChainedTransformStream`, another nested `BranchTransformStream`, or `IdentityTransformStream` (pass-through).
- **`MultiOutputStream`** — Unconditional fan-out to multiple sinks (e.g., live `JsonlOutputStream` + `CsvWriteStream` / `SqliteOutputStream`).

```mermaid
flowchart LR
    In["InputStream (PDF / DOCX / OCR / Custom)"] --> Chain["ChainedTransformStream"]
    Chain --> Par["ParallelTransformStream (Merge)"]
    Par --> Branch{"BranchTransformStream (predicate)"}
    Branch -- "True" --> Left["Left Transform / Nested Branch"]
    Branch -- "False" --> Right["Right Transform / IdentityTransformStream"]
    Left --> Multi["MultiOutputStream (Fan-Out)"]
    Right --> Multi
    Multi --> Out1["JsonlOutputStream (stdout / file)"]
    Multi --> Out2["CsvWriteStream / SqliteOutputStream"]
```

---

## Project Structure

```text
Gaia/
├── pyingestion/                     # Pure Python ingestion library
│   ├── __init__.py                  # Public library API
│   ├── core/                        # Framework-free domain & ports
│   │   ├── engine.py                # PyIngestion stateless pipeline runner
│   │   ├── events.py                # EventBus & PipelineEvents
│   │   ├── ports.py                 # Stream ABCs & pure composers (Chained, Parallel, Branch, Multi, Identity)
│   │   ├── session.py               # ExtractionSession & NoOpExtractionSession
│   │   └── types.py                 # Invariant & variance-annotated TypeVars
│   └── adapters/                    # Concrete I/O implementations & factories
│       ├── plugin_loader.py         # Dynamic local .py plugin loader
│       ├── inputs/                  # FileInputStream, Pdf, Docx, Ocr, InputStreamFactory
│       ├── transforms/              # NativeRegexEngine, ChunkerTransformStream, TransformStreamFactory
│       ├── outputs/                 # Csv, Jsonl, Sqlite, Mysql, SqliteVector, Default (memory), OutputStreamFactory
│       └── session/                 # FileExtractionSession (.gaia_resume.json)
├── gaia/                            # CLI & TUI application (depends on pyingestion)
│   ├── __main__.py                  # python -m gaia
│   ├── main.py                      # Console entrypoint (`gaia`)
│   ├── cli.py                       # Click chainable CLI commands & headless execution
│   ├── builder.py                   # Declarative TOML pipeline builder
│   ├── config_models.py             # Pydantic config schemas
│   ├── terminal_ui.py               # Rich TUI, ConsoleObserver, TerminalManager
│   └── i18n/                        # Gettext & .po/.mo catalogs (en, pt)
├── tests/                           # Pytest unit & integration suite
├── tools/linux/                     # Helper scripts (run_tests.sh, compile_locales.sh)
├── AGENTS.md                        # Operational guide for AI agents (CLI, Python API & repo rules)
├── llms.txt                         # Compact LLM index
├── context.md                       # Developer architecture context
└── pyproject.toml                   # Packaging, Ruff, Mypy & Coverage config
```

---

## Installation

### Prerequisites
- **Python 3.11+**

### Setup
```bash
python -m venv .venv
source .venv/bin/activate

# Core library + Gaia CLI
pip install -e .

# Development tools (pytest, ruff, mypy)
pip install -e ".[dev]"

# Optional RAG embeddings support (sentence-transformers)
pip install -e ".[rag]"
```

Verify installation:
```bash
gaia --version
python -m gaia --version
```

---

## Usage as a Python Library (`pyingestion`)

### 1. Basic Extraction Pipeline
```python
from pyingestion import (
    CsvWriteStream,
    NativeRegexEngine,
    PdfInputStream,
    PyIngestion,
)

runner = PyIngestion()
success = runner.process(
    source="path/to/pdfs",
    input_stream=PdfInputStream(pages_per_unit=1),
    transform_stream=NativeRegexEngine.from_file("rules.toml"),
    output_stream=CsvWriteStream("output.csv"),
)
```

### 2. Type-Safe Chaining & Conditional Decision Trees
```python
from pyingestion import (
    BranchTransformStream,
    ChainedTransformStream,
    IdentityTransformStream,
    JsonlOutputStream,
    NativeRegexEngine,
    PdfInputStream,
    PyIngestion,
    TransformStream,
)


class FlagHighValue(TransformStream[dict[str, str], dict[str, str]]):
    def transform(self, data: dict[str, str]) -> dict[str, str]:
        return {**data, "priority": "high"}


branch = BranchTransformStream(
    predicate=lambda rec: float(rec["amount"].replace(",", ".")) >= 500.0,
    left=FlagHighValue(),
    right=IdentityTransformStream[dict[str, str]](),
)

transform = ChainedTransformStream.compose(
    NativeRegexEngine.from_file("rules.toml"),
    branch,
)

PyIngestion().process(
    source="path/to/pdfs",
    input_stream=PdfInputStream(),
    transform_stream=transform,
    output_stream=JsonlOutputStream("results.jsonl"),
)
```

### 3. RAG Chunking & Vector Storage
```python
from pyingestion import (
    ChunkerTransformStream,
    PdfInputStream,
    PyIngestion,
    SqliteVectorOutputStream,
)

PyIngestion().process(
    source="path/to/pdfs",
    input_stream=PdfInputStream(pages_per_unit=1),
    transform_stream=ChunkerTransformStream(
        chunk_size=300, chunk_overlap=50, device="cpu"
    ),
    output_stream=SqliteVectorOutputStream(
        db_path="vector_store.db", table_name="embeddings"
    ),
)
```

---

## Usage as a CLI (`gaia`)

`gaia` uses Click command chaining (`chain=True`). Multiple transform commands are automatically composed via `ChainedTransformStream`, and multiple output commands fan out via `MultiOutputStream`.

### Global Options
| Option | Description |
| :--- | :--- |
| `-s, --source <path>` | Input file or directory path |
| `-c, --config <file>` | Declarative TOML pipeline configuration file |
| `-d, --dump <file>` | Dump extracted text of the first unit for inspection |
| `-t, --test <file>` | Test regex rules against the first unit of a file |
| `--headless` | Disable TUI: raw text on `-d`, compact JSON on `-t`, clean `stdout` on runs |
| `--resume` | Resume an interrupted run from `.gaia_resume.json` |
| `-l, --lang {en,pt}` | Interface language |
| `--version` | Print version |

### Chainable Subcommands
- **Inputs**: `pdf-input`, `docx-input`, `ocr-input`, `custom-input --target file.py:Class [--arg k=v]`
- **Transforms**: `regex-transform -g rules.toml`, `embed-transform`, `custom-transform --target file.py:Class [--arg k=v]`
- **Outputs**: `csv-output -o out.csv`, `jsonl-output [-o out.jsonl]`, `sqlite-output --db db.sqlite`, `sqlite-vector-output --db vec.db`, `mysql-output --connection uri`, `custom-output --target file.py:Class [--arg k=v]`

### CLI Examples

```bash
# 1. Inspect extracted layout of a PDF (headless raw text)
gaia --headless -d sample.pdf

# 2. Test TOML regex rules (compact JSON diagnostics for scripts/AI agents)
gaia --headless -t sample.pdf regex-transform -g rules.toml

# 3. Interactive TUI run writing to CSV
gaia --source ./pdfs pdf-input regex-transform -g rules.toml csv-output -o results.csv

# 4. Headless JSONL streaming into jq / UNIX pipes (auto-headless when writing to stdout)
gaia --source ./pdfs pdf-input regex-transform -g rules.toml jsonl-output | jq .

# 5. Chain multiple transforms (regex + custom .py plugin) and multiple outputs (JSONL + CSV)
gaia --source ./pdfs \
  pdf-input \
  regex-transform -g rules.toml \
  custom-transform --target ./plugins/normalize.py:NormalizeTransform --arg origin=prod \
  jsonl-output \
  csv-output -o backup.csv

# 6. Run from a declarative TOML pipeline file
gaia --config pipeline.toml

# 7. Resume an interrupted run
gaia --resume
```

---

## TOML Configuration Formats

### 1. Regex Rules (`rules.toml`)
Rules are evaluated **sequentially** from top to bottom in document order (`pos` advances on each match). Use TOML literal strings (`'...'`) to avoid double-escaping backslashes.

```toml
[issue_date]
regex = 'Issue Date:\s*(?P<issue_date>\d{2}/\d{2}/\d{4})'
required = true
description = "Document issue date"

[vehicle]
regex = 'Vehicle:\s*(?P<vehicle>.*?)\s{2,}Plate'
required = false
default = ""
flags = ["IGNORECASE"]
```

### 2. Declarative Pipeline (`pipeline.toml`)
```toml
source = "docs/pdfs"

[input]
type = "pdf"
pages_per_unit = 1
recursive = false

[[transform]]
type = "regex"
config_file = "rules.toml"

[[transform]]
type = "custom"
target = "plugins/normalize.py:NormalizeTransform"
origin = "prod"

[[output]]
type = "sqlite"
db_path = "records.db"
table_name = "documents"

[[output]]
type = "jsonl"
```

### 3. Writing a Local `.py` Custom Plugin
Subclass `InputStream`, `TransformStream`, or `OutputStream` (or expose a factory function `def create(cfg: dict) -> ...`):

```python
# plugins/normalize.py
from pyingestion import TransformStream


class NormalizeTransform(TransformStream[dict[str, str], dict[str, object]]):
    def __init__(self, origin: str = "default"):
        self.origin = origin

    def transform(self, data: dict[str, str]) -> dict[str, object]:
        return {**data, "origin": self.origin}
```

---

## Development & Quality Checks

```bash
# Run test suite with coverage (configured in pyproject.toml)
pytest -v --cov --cov-report=term-missing

# Static type checking (strict generic stream checks)
mypy pyingestion gaia tests

# Linting & formatting
ruff check .
ruff format --check .

# Recompile i18n .po -> .mo catalogs
./tools/linux/compile_locales.sh
```

---

## Documentation for AI Agents & LLMs

- **`gaia docs`** / **`gaia docs --short`** — Print the bundled AI agent operational guide (or compact LLM reference) straight from any installed `pyingestion` wheel — no repo clone needed.
- **[AGENTS.md](AGENTS.md)** — Complete operational guide for AI agents using `gaia`/`pyingestion` (including the inspect → write TOML → headless test → stream/plugin workflow) and contributing to this repository.
- **[llms.txt](llms.txt)** — Compact LLM-friendly index of entrypoints, commands, and APIs.
- **[context.md](context.md)** — Architectural principles and engineering guidelines for contributors.
