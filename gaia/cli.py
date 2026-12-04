import importlib.resources
import json
import os
import signal
import sys
from typing import Any, cast

import click

from gaia.builder import (
    build_input_stream_from_config,
    build_output_stream_from_config,
    build_transform_stream_from_config,
    load_config_file,
)
from gaia.config_models import PipelineConfig
from gaia.i18n import set_lang
from pyingestion.core.ports import (
    ChainedTransformStream,
    InputStream,
    MultiOutputStream,
    OutputStream,
    TransformStream,
)


def _add_transform_stream(
    ctx: click.Context,
    stream: TransformStream[Any, Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    ctx.obj.setdefault("transform_streams", []).append(stream)


def _add_output_stream(
    ctx: click.Context,
    stream: OutputStream[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    ctx.obj.setdefault("output_streams", []).append(stream)


@click.group(chain=True, invoke_without_command=True)
@click.option(
    "--source", "-s", type=click.Path(), help="Input source path (file or directory)."
)
@click.option("--resume", is_flag=True, help="Resume execution using checkpoint store.")
@click.option(
    "--test",
    "-t",
    type=click.Path(exists=True),
    help="Run in test mode on a specific file.",
)
@click.option(
    "--dump",
    "-d",
    type=click.Path(exists=True),
    help="Run in dump mode on a specific file.",
)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True),
    help="Path to config file (TOML).",
)
@click.option(
    "--lang", "-l", type=click.Choice(["en", "pt"]), help="Language for the interface."
)
@click.option(
    "--headless",
    is_flag=True,
    help="Run without terminal UI (useful for piping and automation).",
)
@click.version_option(package_name="pyingestion")
@click.pass_context
def cli(ctx, source, resume, test, dump, config, lang, headless):
    """
    Gaia — Document Ingestion CLI powered by PyIngestion.

    Run `gaia docs` (or `gaia docs --short`) for the AI agent & CLI guide.
    """
    ctx.ensure_object(dict)
    ctx.obj["source"] = source
    ctx.obj["resume"] = resume
    ctx.obj["test"] = test
    ctx.obj["dump"] = dump
    ctx.obj["config"] = config
    ctx.obj["headless"] = headless

    if lang:
        set_lang(lang)


@cli.command("docs")
@click.option(
    "--short",
    is_flag=True,
    help="Print the compact quick-reference version (llms.txt).",
)
@click.pass_context
def show_docs(ctx: click.Context, short: bool) -> None:
    """Print the packaged AI agent & CLI operational guide to stdout."""
    filename = "llms.txt" if short else "agent_guide.md"
    content = (
        importlib.resources.files("gaia.docs")
        .joinpath(filename)
        .read_text(encoding="utf-8")
    )
    click.echo(content, nl=False)
    ctx.obj["skip_pipeline"] = True


@cli.command("pdf-input")
@click.option(
    "--pages-per-unit", default=1, type=int, help="Number of pages per processing unit."
)
@click.option("--recursive", is_flag=True, help="Scan directories recursively.")
@click.pass_context
def pdf_input(ctx, pages_per_unit, recursive):
    from pyingestion.adapters.inputs import PdfInputStream

    ctx.obj["input_stream"] = PdfInputStream(
        pages_per_unit=pages_per_unit, recursive=recursive
    )


@cli.command("docx-input")
@click.option(
    "--pages-per-unit", default=1, type=int, help="Number of pages per processing unit."
)
@click.option("--recursive", is_flag=True, help="Scan directories recursively.")
@click.pass_context
def docx_input(ctx, pages_per_unit, recursive):
    from pyingestion.adapters.inputs import DocxInputStream

    ctx.obj["input_stream"] = DocxInputStream(
        pages_per_unit=pages_per_unit, recursive=recursive
    )


@cli.command("ocr-input")
@click.option(
    "--pages-per-unit", default=1, type=int, help="Number of pages per processing unit."
)
@click.option("--recursive", is_flag=True, help="Scan directories recursively.")
@click.pass_context
def ocr_input(ctx, pages_per_unit, recursive):
    from pyingestion.adapters.inputs import OcrInputStream

    ctx.obj["input_stream"] = OcrInputStream(
        pages_per_unit=pages_per_unit, recursive=recursive
    )


@cli.command("regex-transform")
@click.option(
    "-g",
    "--regex",
    "--config-file",
    required=True,
    help="Path to regex rules TOML file.",
)
@click.pass_context
def regex_transform(ctx, regex):
    from pyingestion.adapters.transforms import NativeRegexEngine

    _add_transform_stream(ctx, NativeRegexEngine.from_file(regex))


@cli.command("embed-transform")
@click.option("--chunk-size", default=500, type=int, help="Size of each text chunk.")
@click.option("--chunk-overlap", default=100, type=int, help="Overlap between chunks.")
@click.option(
    "--device",
    default=None,
    type=str,
    help="Device to run embedding model on (e.g., cpu, cuda).",
)
@click.pass_context
def embed_transform(ctx, chunk_size, chunk_overlap, device):
    from pyingestion.adapters.transforms import ChunkerTransformStream

    _add_transform_stream(
        ctx,
        ChunkerTransformStream(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap, device=device
        ),
    )


@cli.command("csv-output")
@click.option(
    "-o", "--output", "--path", default="output.csv", help="Path to output CSV file."
)
@click.pass_context
def csv_output(ctx, output):
    from pyingestion.adapters.outputs import CsvWriteStream

    _add_output_stream(ctx, CsvWriteStream(output))


@cli.command("jsonl-output")
@click.option(
    "-o",
    "--output",
    "--path",
    default=None,
    help="Path to output JSONL file (defaults to stdout).",
)
@click.pass_context
def jsonl_output(ctx, output):
    from pyingestion.adapters.outputs import JsonlOutputStream

    _add_output_stream(ctx, JsonlOutputStream(output))


@cli.command("sqlite-output")
@click.option(
    "--db", "--db-path", "--path", required=True, help="Path to SQLite database file."
)
@click.option(
    "--table", "--table-name", default="extracted_data", help="Table name in database."
)
@click.pass_context
def sqlite_output(ctx, db, table):
    from pyingestion.adapters.outputs import SqliteOutputStream

    _add_output_stream(ctx, SqliteOutputStream(db, table))


@cli.command("sqlite-vector-output")
@click.option(
    "--db",
    "--db-path",
    "--path",
    default="vector_store.db",
    help="Path to SQLite database file.",
)
@click.option(
    "--table", "--table-name", default="embeddings", help="Table name in database."
)
@click.pass_context
def sqlite_vector_output(ctx, db, table):
    from pyingestion.adapters.outputs import SqliteVectorOutputStream

    _add_output_stream(ctx, SqliteVectorOutputStream(db_path=db, table_name=table))


@cli.command("mysql-output")
@click.option("--connection", "--connection-uri", help="MySQL connection URI.")
@click.option(
    "--table", "--table-name", default="extracted_data", help="Table name in database."
)
@click.pass_context
def mysql_output(ctx, connection, table):
    from pyingestion.adapters.outputs import MysqlOutputStream

    conn = connection or os.environ.get("DATABASE_URL")
    if not conn:
        raise click.UsageError(
            "MySQL output requires --connection or environment variable DATABASE_URL."
        )
    _add_output_stream(ctx, MysqlOutputStream(connection_uri=conn, table_name=table))


def _parse_key_value_args(args: tuple[str, ...]) -> dict[str, object]:
    parsed: dict[str, object] = {}
    for item in args:
        if "=" not in item:
            raise click.BadParameter(
                f"Expected 'key=value' format for --arg, got '{item}'."
            )
        k, v = item.split("=", 1)
        parsed[k.strip()] = v
    return parsed


@cli.command("custom-input")
@click.option(
    "--target",
    required=True,
    help="Path to custom InputStream ('path/to/file.py:ClassName').",
)
@click.option(
    "--arg",
    "args",
    multiple=True,
    help="Key-value argument passed to the plugin ('key=value').",
)
@click.pass_context
def custom_input(ctx, target, args):
    from pyingestion.adapters.plugin_loader import load_custom_stream

    try:
        ctx.obj["input_stream"] = load_custom_stream(
            target,
            InputStream,  # type: ignore[type-abstract]
            _parse_key_value_args(args),
        )
    except Exception as e:
        raise click.UsageError(f"Custom input error: {e}")


@cli.command("custom-transform")
@click.option(
    "--target",
    required=True,
    help="Path to custom TransformStream ('path/to/file.py:ClassName').",
)
@click.option(
    "--arg",
    "args",
    multiple=True,
    help="Key-value argument passed to the plugin ('key=value').",
)
@click.pass_context
def custom_transform(ctx, target, args):
    from pyingestion.adapters.plugin_loader import load_custom_stream

    try:
        _add_transform_stream(
            ctx,
            load_custom_stream(
                target,
                TransformStream,
                _parse_key_value_args(args),
            ),
        )
    except Exception as e:
        raise click.UsageError(f"Custom transform error: {e}")


@cli.command("custom-output")
@click.option(
    "--target",
    required=True,
    help="Path to custom OutputStream ('path/to/file.py:ClassName').",
)
@click.option(
    "--arg",
    "args",
    multiple=True,
    help="Key-value argument passed to the plugin ('key=value').",
)
@click.pass_context
def custom_output(ctx, target, args):
    from pyingestion.adapters.plugin_loader import load_custom_stream

    try:
        _add_output_stream(
            ctx,
            load_custom_stream(
                target,
                OutputStream,
                _parse_key_value_args(args),
            ),
        )
    except Exception as e:
        raise click.UsageError(f"Custom output error: {e}")


def _load_pipeline_config(config_path: str | None) -> PipelineConfig | None:
    if not config_path:
        return None
    config_data = load_config_file(config_path)
    if "config" in config_data and isinstance(config_data["config"], dict):
        config_data = config_data["config"]
    try:
        return PipelineConfig.model_validate(config_data)
    except Exception as e:
        raise click.ClickException(f"Configuration validation error: {e}")


def _resolve_source_from_resume() -> str | None:
    cwd_state = os.path.join(os.getcwd(), ".gaia_resume.json")
    if not os.path.exists(cwd_state):
        return None
    try:
        with open(cwd_state, "r", encoding="utf-8") as f:
            data = cast(dict[str, object], json.load(f))
            if data.get("input_dir"):
                return str(data.get("input_dir"))
    except Exception:
        pass
    return None


def _resolve_transform_from_resume(
    source: str,
) -> TransformStream[Any, Any] | None:  # pyright: ignore[reportExplicitAny]
    from pyingestion.adapters.session import FileExtractionSession
    from pyingestion.adapters.transforms import NativeRegexEngine

    state = FileExtractionSession.load(source)
    if not state:
        return None
    regex_path = state.get("config_file") or state.get("regex_file")
    if isinstance(regex_path, str):
        return NativeRegexEngine.from_file(regex_path)
    return None


def _resolve_streams(
    ctx_obj: dict[str, Any],  # pyright: ignore[reportExplicitAny]
    config_obj: PipelineConfig | None,
    target_file: str | None,
) -> tuple[
    InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    TransformStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    OutputStream[Any],  # pyright: ignore[reportExplicitAny]
]:
    input_stream = ctx_obj.get("input_stream")
    if not input_stream and config_obj is not None:
        input_stream = build_input_stream_from_config(config_obj)
    if not input_stream and target_file:
        from pyingestion.adapters.inputs import InputStreamFactory

        input_stream = InputStreamFactory.from_file_path(str(target_file))

    transform_streams = ctx_obj.get("transform_streams") or []
    transform_stream: TransformStream[Any, Any] | None = None  # pyright: ignore[reportExplicitAny]
    if len(transform_streams) == 1:
        transform_stream = transform_streams[0]
    elif len(transform_streams) > 1:
        transform_stream = ChainedTransformStream(transform_streams)
    elif config_obj is not None:
        transform_stream = build_transform_stream_from_config(config_obj)

    output_streams = ctx_obj.get("output_streams") or []
    output_stream: OutputStream[Any] | None = None  # pyright: ignore[reportExplicitAny]
    if len(output_streams) == 1:
        output_stream = output_streams[0]
    elif len(output_streams) > 1:
        output_stream = MultiOutputStream(output_streams)
    elif config_obj is not None:
        output_stream = build_output_stream_from_config(config_obj)
    if not output_stream:
        from pyingestion.adapters.outputs import CsvWriteStream

        output_stream = CsvWriteStream()

    return input_stream, transform_stream, output_stream


def _run_dump_headless(
    dump_file: str,
    input_stream: InputStream[Any, Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    try:
        first_unit = next(iter(input_stream.read(dump_file)), None)
        if first_unit is None:
            sys.stderr.write("ERROR: No text extracted from file.\n")
            sys.exit(1)
        sys.stdout.write(str(first_unit))
        if not str(first_unit).endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()
    except Exception as e:
        sys.stderr.write(f"ERROR: {e}\n")
        sys.exit(1)


def _execute_dump_mode(
    dump_file: str,
    input_stream: InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    headless: bool = False,
) -> None:
    if not input_stream:
        raise click.UsageError("Dump mode requires an input stream type.")
    if headless:
        _run_dump_headless(dump_file, input_stream)
        return

    from gaia.terminal_ui import run_dump_mode

    run_dump_mode(dump_file, input_stream)


def _run_test_headless(
    test_file: str,
    input_stream: InputStream[Any, Any],  # pyright: ignore[reportExplicitAny]
    transform_stream: TransformStream[Any, Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    parse_test_fn = getattr(transform_stream, "parse_test", None)
    patterns = getattr(transform_stream, "patterns", None)
    if not callable(parse_test_fn) or not isinstance(patterns, dict):
        raise click.UsageError(
            "Headless test mode requires a regex transform stream supporting parse_test."
        )

    try:
        first_unit = next(iter(input_stream.read(test_file)), None)
        if first_unit is None:
            sys.stderr.write("ERROR: No pages/units extracted from file.\n")
            sys.exit(1)
    except Exception as e:
        sys.stderr.write(f"ERROR: {e}\n")
        sys.exit(1)

    results, matched_status = cast(
        tuple[dict[str, str], dict[str, bool]], parse_test_fn(first_unit)
    )
    missing_required: list[str] = []
    fields: dict[str, dict[str, object]] = {}

    for key, entry in patterns.items():
        required = bool(entry.get("required", False))
        val = results.get(key, "")
        matched = bool(matched_status.get(key, False))
        if required and not val:
            missing_required.append(key)
        fields[key] = {
            "matched": matched,
            "required": required,
            "value": val,
        }

    payload = {
        "file": test_file,
        "rules": getattr(transform_stream, "config_file", None),
        "ok": len(missing_required) == 0,
        "missing_required": missing_required,
        "fields": fields,
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()

    if missing_required:
        sys.exit(1)


def _execute_test_mode(
    test_file: str,
    input_stream: InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    transform_stream: TransformStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    resume: bool,
    headless: bool = False,
) -> None:
    if not transform_stream and resume:
        transform_stream = _resolve_transform_from_resume(str(test_file))
    if not transform_stream:
        raise click.UsageError("Test mode requires a transform stream.")

    if headless:
        if not input_stream:
            raise click.UsageError("Test mode requires an input stream type.")
        _run_test_headless(test_file, input_stream, transform_stream)
        return

    from gaia.terminal_ui import run_test_mode

    run_test_mode(test_file, transform_stream, input_stream=input_stream)


def _resolve_execution_inputs(
    source: str | None,
    input_stream: InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    transform_stream: TransformStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    resume: bool,
) -> tuple[
    str,
    InputStream[Any, Any],  # pyright: ignore[reportExplicitAny]
    TransformStream[Any, Any],  # pyright: ignore[reportExplicitAny]
]:
    if not source and resume:
        source = _resolve_source_from_resume()
    if not source:
        raise click.UsageError("Source path is required.")

    if not transform_stream and resume:
        transform_stream = _resolve_transform_from_resume(str(source))
    if not transform_stream:
        raise click.UsageError("Transform stream is required.")

    if not input_stream:
        from pyingestion.adapters.inputs import PdfInputStream

        input_stream = PdfInputStream()

    return source, input_stream, transform_stream


def _is_stdout_output(output_stream: OutputStream[Any]) -> bool:  # pyright: ignore[reportExplicitAny]
    if isinstance(output_stream, MultiOutputStream):
        return any(_is_stdout_output(s) for s in output_stream.streams)
    return bool(getattr(output_stream, "is_stdout", False))


def _execute_headless_mode(
    source: str | None,
    input_stream: InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    transform_stream: TransformStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    output_stream: OutputStream[Any],  # pyright: ignore[reportExplicitAny]
    resume: bool,
) -> None:
    resolved_source, resolved_input, resolved_transform = _resolve_execution_inputs(
        source, input_stream, transform_stream, resume
    )

    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)

    from pyingestion.adapters.session import FileExtractionSession
    from pyingestion.core.engine import PyIngestion
    from pyingestion.core.events import PipelineEvents

    session: FileExtractionSession | None = None
    if resume:
        state_data = FileExtractionSession.load(resolved_source)
        if not state_data:
            raise click.ClickException("No resume state found for the given source.")
        session = FileExtractionSession.model_validate(state_data)
    else:
        session = FileExtractionSession(
            input_dir=resolved_source,
            config_file=getattr(resolved_transform, "config_file", None),
        )

    session.bus.on(
        PipelineEvents.EXTRACTION_ERROR,
        lambda session, error_message, **_kw: sys.stderr.write(
            f"ERROR: {error_message}\n"
        ),
    )

    runner = PyIngestion()
    success = runner.process(
        source=resolved_source,
        input_stream=resolved_input,
        transform_stream=resolved_transform,
        output_stream=output_stream,
        session=session,
    )
    if not success:
        sys.exit(1)


def _execute_ui_mode(
    source: str | None,
    input_stream: InputStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    transform_stream: TransformStream[Any, Any] | None,  # pyright: ignore[reportExplicitAny]
    output_stream: OutputStream[Any],  # pyright: ignore[reportExplicitAny]
    resume: bool,
) -> None:
    resolved_source, resolved_input, resolved_transform = _resolve_execution_inputs(
        source, input_stream, transform_stream, resume
    )

    from gaia.terminal_ui import run_with_ui

    run_with_ui(
        resolved_source,
        input_stream=resolved_input,
        transform_stream=resolved_transform,
        output_stream=output_stream,
        resume=resume,
    )


@cli.result_callback()
@click.pass_context
def process_pipeline(
    ctx: click.Context, _processors: object, **_kwargs: object
) -> None:
    if ctx.obj.get("skip_pipeline"):
        return

    source = ctx.obj.get("source")
    resume = bool(ctx.obj.get("resume"))
    headless = bool(ctx.obj.get("headless"))
    test_file = ctx.obj.get("test")
    dump_file = ctx.obj.get("dump")
    config_path = ctx.obj.get("config")

    config_obj = _load_pipeline_config(config_path)
    if not source and config_obj:
        source = config_obj.input_dir or config_obj.source

    input_stream, transform_stream, output_stream = _resolve_streams(
        ctx.obj, config_obj, test_file or dump_file
    )

    if dump_file:
        _execute_dump_mode(dump_file, input_stream, headless=headless)
        return

    if test_file:
        _execute_test_mode(
            test_file, input_stream, transform_stream, resume, headless=headless
        )
        return

    if headless or _is_stdout_output(output_stream):
        _execute_headless_mode(
            source, input_stream, transform_stream, output_stream, resume
        )
        return

    _execute_ui_mode(source, input_stream, transform_stream, output_stream, resume)
