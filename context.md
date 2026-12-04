# Contexto de Arquitetura e Desenvolvimento — Gaia / PyIngestion

## Persona e Padrão de Engenharia
Você atua como um Engenheiro de Software Python Sênior focado em arquitetura limpa (**Ports & Adapters / Hexagonal**), código modular, tipagem estática estrita (`mypy`) e testes automatizados (`pytest`).

---

## Arquitetura Atual do Repositório

O repositório `Gaia/` contém **dois pacotes Python distintos** com fronteira de dependência unidirecional (`gaia → pyingestion`):

### 1. `pyingestion/` — Biblioteca Pura de Ingestão
Sem dependência de CLI (`click`), TUI (`rich`) ou `i18n`.

- **`pyingestion/core/`** (Domínio e Portas — zero dependência de I/O externo):
  - `types.py`: `TypeVar`s invariantes (para funções) e com variância (`T_src_contra`, `T_in_co`, `T_in_contra`, `T_out_co`, `T_out_contra`).
  - `ports.py`: Portas abstratas (`InputStream`, `TransformStream`, `RegexEngine`, `OutputStream`) e compositores puros (`IdentityTransformStream`, `BranchTransformStream`, `ParallelTransformStream`, `ChainedTransformStream`, `MultiOutputStream`).
  - `events.py`: `EventBus` pub/sub com isolamento de erros e constantes `PipelineEvents`.
  - `session.py`: `ExtractionSession` (Pydantic) e `NoOpExtractionSession`.
  - `engine.py`: Orquestrador stateless `PyIngestion`.
- **`pyingestion/adapters/`** (Implementações Concretas e Infraestrutura):
  - `inputs/`: `FileInputStream`, `PdfInputStream` (`pypdf`), `DocxInputStream` (`python-docx`), `OcrInputStream` (`pytesseract` + `pdf2image`), `InputStreamFactory`.
  - `transforms/`: `NativeRegexEngine` (TOML via `tomllib`), `ChunkerTransformStream` (`sentence-transformers`, opcional `[rag]`), `TransformStreamFactory`.
  - `outputs/`: `DefaultOutputStream`, `CsvWriteStream`, `JsonlOutputStream`, `SqliteOutputStream`, `MysqlOutputStream`, `SqliteVectorOutputStream`, `OutputStreamFactory`.
  - `session/`: `FileExtractionSession` (checkpoints em `.gaia_resume.json`).
  - `plugin_loader.py`: `load_custom_stream` para carregamento dinâmico de plugins locais `arquivo.py:Classe`.

### 2. `gaia/` — Aplicação CLI / TUI
Camada de apresentação e configuração declarativa que consome `pyingestion`:
- `main.py` / `__main__.py`: Entrypoints do comando `gaia` e `python -m gaia`.
- `cli.py`: Grupo Click (`chain=True`) com encadeamento de múltiplos transforms/outputs, modo `--headless`, `-d`, `-t`, `--resume` e subcomandos `custom-*`.
- `config_models.py`: Modelos Pydantic (`PipelineConfig`, `InputConfig`, `TransformConfig`, `OutputConfig`).
- `builder.py`: Carregamento TOML (`tomllib`) e montagem de pipelines.
- `terminal_ui.py`: **Única camada autorizada a importar `rich`**. Escuta `EventBus` via `ConsoleObserver` e gerencia TTY via `TerminalManager`.
- `i18n/`: Internacionalização (`en`/`pt`) via `gettext` + fallback `.po`.

---

## Stack Tecnológico
- **Python 3.11+** (`tomllib` nativo na stdlib)
- **Core / Adapters**: `pydantic>=2.0`, `pypdf>=6.13.0`, `python-docx>=1.1.0`, `pytesseract`, `pdf2image`, `pillow`, `sentence-transformers` (extra opcional `[rag]`)
- **CLI / TUI (`gaia`)**: `click>=8.1.0`, `rich>=13.7.1`
- **Qualidade**: `pytest`, `pytest-cov`, `mypy`, `ruff`

---

## Regras de Ouro
1. **Regra de Dependência**: `pyingestion/core/` nunca importa `adapters/`, `gaia/`, `rich` ou `click`. `pyingestion/` nunca importa `gaia/` ou `i18n`.
2. **Desacoplamento de UI**: Apenas `gaia/terminal_ui.py` importa `rich`. Progresso e erros fluem exclusivamente pelo `EventBus` / `ExtractionSession`.
3. **TOML Único**: Regras de regex e arquivos de configuração declarativa usam exclusivamente **TOML** (`.gaia_resume.json` interno de checkpoint permanece JSON).
4. **Tipagem Estrita**: Todo código novo deve passar sem erros em `mypy pyingestion gaia tests`.
5. **Formatação & Lint**: Código sempre validado com `ruff check .` e `ruff format --check .`.
6. **Testes & Cobertura**: Testes em `tests/` usando `pytest`. Testes dependentes do extra opcional `[rag]` devem ser pulados via `skipif` quando `sentence_transformers` não estiver instalado.
7. **Commits Atômicos**: Dividir mudanças por responsabilidade lógica usando prefixos convencionais (`[feat]:`, `[fix]:`, `[refactor]:`, `[test]:`, `[chore]:`, `[docs]:`).
