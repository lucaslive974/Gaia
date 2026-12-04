import json
from pathlib import Path

import click
import pytest

from gaia.builder import (
    build_input_stream_from_config,
    build_output_stream_from_config,
    build_transform_stream_from_config,
    load_config_file,
)
from pyingestion.adapters.inputs import DocxInputStream, PdfInputStream
from pyingestion.adapters.outputs import (
    CsvWriteStream,
    SqliteOutputStream,
    SqliteVectorOutputStream,
)
from pyingestion.adapters.transforms import NativeRegexEngine
from pyingestion.core.ports import ChainedTransformStream, MultiOutputStream


def test_load_config_file_json_and_error(tmp_path: Path) -> None:
    json_cfg = tmp_path / "config.json"
    json_cfg.write_text(json.dumps({"input_dir": "/data"}), encoding="utf-8")
    assert load_config_file(str(json_cfg)) == {"input_dir": "/data"}

    bad_cfg = tmp_path / "broken.json"
    bad_cfg.write_text("{invalid json", encoding="utf-8")
    with pytest.raises(click.ClickException, match="Error loading config file"):
        load_config_file(str(bad_cfg))


def test_build_input_stream_from_config_dict_and_error() -> None:
    stream = build_input_stream_from_config(
        {"input": {"type": "docx", "pages_per_unit": 2, "recursive": True}}
    )
    assert isinstance(stream, DocxInputStream)
    assert stream.pages_per_unit == 2
    assert stream.recursive is True

    default_stream = build_input_stream_from_config({})
    assert isinstance(default_stream, PdfInputStream)

    with pytest.raises(click.UsageError, match="Input configuration error"):
        build_input_stream_from_config({"input": {"pages_per_unit": 0}})


def test_build_transform_stream_from_config_variants(tmp_path: Path) -> None:
    rules_file = tmp_path / "rules.json"
    rules_file.write_text(
        json.dumps({"code": {"regex": r"CODE:\s*(\w+)", "required": True}}),
        encoding="utf-8",
    )

    # Root regex shorthand
    t_shorthand = build_transform_stream_from_config({"regex": str(rules_file)})
    assert isinstance(t_shorthand, NativeRegexEngine)

    # Single-item list returns transform directly
    t_single = build_transform_stream_from_config(
        {"transform": [{"type": "regex", "config_file": str(rules_file)}]}
    )
    assert isinstance(t_single, NativeRegexEngine)

    # Multi-item list returns ChainedTransformStream
    t_multi = build_transform_stream_from_config(
        {
            "transform": [
                {"type": "regex", "config_file": str(rules_file)},
                {"type": "regex", "config_file": str(rules_file)},
            ]
        }
    )
    assert isinstance(t_multi, ChainedTransformStream)
    assert len(t_multi.transforms) == 2

    # Missing transform and regex
    with pytest.raises(click.UsageError, match="Transform section or 'regex'"):
        build_transform_stream_from_config({})

    # Unknown transform type
    with pytest.raises(click.UsageError, match="Unknown transform type"):
        build_transform_stream_from_config({"transform": {"type": "nonexistent"}})

    # Validation error
    with pytest.raises(click.UsageError, match="Transform configuration error"):
        build_transform_stream_from_config({"transform": 123})


def test_build_output_stream_from_config_variants() -> None:
    # Default (csv)
    out_default = build_output_stream_from_config({})
    assert isinstance(out_default, CsvWriteStream)
    assert out_default.get_path() == "output.csv"

    # Default sqlite via `to`
    out_sqlite_default = build_output_stream_from_config({"to": "sqlite"})
    assert isinstance(out_sqlite_default, SqliteOutputStream)
    assert out_sqlite_default.db_path == "records.db"

    # String shortcut converting .csv -> .db when to="sqlite"
    out_sqlite_str = build_output_stream_from_config(
        {"to": "sqlite", "output": "results.csv"}
    )
    assert isinstance(out_sqlite_str, SqliteOutputStream)
    assert out_sqlite_str.db_path == "results.db"

    # String shortcut for csv
    out_csv_str = build_output_stream_from_config({"output": "custom.csv"})
    assert isinstance(out_csv_str, CsvWriteStream)
    assert out_csv_str.get_path() == "custom.csv"

    # Single-item list returns output directly
    out_single = build_output_stream_from_config(
        {"output": [{"type": "sqlite-vector", "db_path": "vec.db", "table": "emb"}]}
    )
    assert isinstance(out_single, SqliteVectorOutputStream)
    assert out_single.db_path == "vec.db"
    assert out_single.table_name == "emb"

    # Multi-item list returns MultiOutputStream
    out_multi = build_output_stream_from_config(
        {
            "output": [
                {"type": "csv", "path": "a.csv"},
                {"type": "sqlite", "db_path": "b.db"},
            ]
        }
    )
    assert isinstance(out_multi, MultiOutputStream)
    assert len(out_multi.streams) == 2

    # Unknown output type errors (both via `to` and via dict)
    with pytest.raises(click.UsageError, match="Unknown output type"):
        build_output_stream_from_config({"to": "invalid"})

    with pytest.raises(click.UsageError, match="Unknown output type"):
        build_output_stream_from_config({"to": "invalid", "output": "out.bin"})

    with pytest.raises(click.UsageError, match="Unknown output type"):
        build_output_stream_from_config({"output": {"type": "invalid"}})

    # Validation error
    with pytest.raises(click.UsageError, match="Output configuration error"):
        build_output_stream_from_config({"output": 123})
