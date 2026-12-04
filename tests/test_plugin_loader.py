import json
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from gaia.builder import (
    build_input_stream_from_config,
    build_output_stream_from_config,
    build_transform_stream_from_config,
)
from gaia.cli import cli
from pyingestion.adapters.plugin_loader import load_custom_stream
from pyingestion.core.ports import InputStream, OutputStream, TransformStream

_SAMPLE_PLUGIN = """
from collections.abc import Generator
from pyingestion.core.ports import InputStream, OutputStream, TransformStream


class TxtLinesInput(InputStream[str, str]):
    def __init__(self, strip: bool = True):
        self.strip = strip

    def read(self, source: str, session=None) -> Generator[str, None, None]:
        with open(source, "r", encoding="utf-8") as f:
            lines = f.readlines()
        self.total_units = len(lines)
        for idx, line in enumerate(lines, start=1):
            self.current_unit_index = idx
            yield line.strip() if self.strip else line


class PrefixTransform(TransformStream[str, dict[str, str]]):
    def __init__(self, prefix: str = ""):
        self.prefix = prefix

    def transform(self, data: str) -> dict[str, str]:
        return {"value": f"{self.prefix}{data}"}


class UpperDictTransform(TransformStream[dict[str, str], dict[str, str]]):
    def transform(self, data: dict[str, str]) -> dict[str, str]:
        return {k: v.upper() for k, v in data.items()}


class MemoryCollectorOutput(OutputStream[dict[str, str]]):
    def __init__(self, tag: str = "default"):
        self.tag = tag
        self.items: list[dict[str, str]] = []

    def write(self, item: dict[str, str]) -> None:
        self.items.append({"tag": self.tag, **item})


def create_prefix_transform(cfg):
    return PrefixTransform(prefix=str(cfg.get("prefix", "")))


def bad_factory(cfg):
    return "not-a-stream"


class NotAStream:
    pass


NOT_CALLABLE = 42
"""


def test_load_custom_stream_classes_and_factory(tmp_path: Path) -> None:
    plugin_file = tmp_path / "my_plugins.py"
    plugin_file.write_text(_SAMPLE_PLUGIN, encoding="utf-8")

    inp = load_custom_stream(
        f"{plugin_file}:TxtLinesInput",
        InputStream,  # type: ignore[type-abstract]
        {"type": "custom", "target": "ignored", "strip": False},
    )
    assert isinstance(inp, InputStream)
    assert getattr(inp, "strip") is False

    tr = load_custom_stream(
        f"{plugin_file}:PrefixTransform",
        TransformStream,
        {"prefix": "ID:"},
    )
    assert isinstance(tr, TransformStream)
    assert tr.transform("123") == {"value": "ID:123"}

    tr_from_factory = load_custom_stream(
        f"{plugin_file}:create_prefix_transform",
        TransformStream,
        {"prefix": "F:"},
    )
    assert tr_from_factory.transform("abc") == {"value": "F:abc"}

    out = load_custom_stream(
        f"{plugin_file}:MemoryCollectorOutput",
        OutputStream,
        {"tag": "v1"},
    )
    assert isinstance(out, OutputStream)
    out.write({"k": "v"})
    assert getattr(out, "items") == [{"tag": "v1", "k": "v"}]


def test_load_custom_stream_error_cases(tmp_path: Path) -> None:
    plugin_file = tmp_path / "my_plugins.py"
    plugin_file.write_text(_SAMPLE_PLUGIN, encoding="utf-8")

    with pytest.raises(ValueError, match="Expected format"):
        load_custom_stream("missing_colon.py", TransformStream)

    with pytest.raises(ValueError, match="Expected format"):
        load_custom_stream(f"{plugin_file}:", TransformStream)

    with pytest.raises(FileNotFoundError, match="Custom plugin file not found"):
        load_custom_stream(f"{tmp_path / 'nope.py'}:Foo", TransformStream)

    with pytest.raises(AttributeError, match="not found in plugin file"):
        load_custom_stream(f"{plugin_file}:MissingClass", TransformStream)

    with pytest.raises(TypeError, match="must inherit from TransformStream"):
        load_custom_stream(f"{plugin_file}:NotAStream", TransformStream)

    with pytest.raises(TypeError, match="must return an instance of TransformStream"):
        load_custom_stream(f"{plugin_file}:bad_factory", TransformStream)

    with pytest.raises(TypeError, match="must be a subclass of TransformStream"):
        load_custom_stream(f"{plugin_file}:NOT_CALLABLE", TransformStream)


def test_builder_custom_streams_with_extra_kwargs(tmp_path: Path) -> None:
    plugin_file = tmp_path / "my_plugins.py"
    plugin_file.write_text(_SAMPLE_PLUGIN, encoding="utf-8")

    inp = build_input_stream_from_config(
        {
            "input": {
                "type": "custom",
                "target": f"{plugin_file}:TxtLinesInput",
                "strip": False,
            }
        }
    )
    assert isinstance(inp, InputStream)
    assert getattr(inp, "strip") is False

    tr = build_transform_stream_from_config(
        {
            "transform": {
                "type": "custom",
                "target": f"{plugin_file}:PrefixTransform",
                "prefix": "BH-",
            }
        }
    )
    assert tr.transform("01") == {"value": "BH-01"}

    out = build_output_stream_from_config(
        {
            "output": {
                "type": "custom",
                "target": f"{plugin_file}:MemoryCollectorOutput",
                "tag": "poc",
            }
        }
    )
    assert isinstance(out, OutputStream)
    assert getattr(out, "tag") == "poc"

    # Missing target errors
    with pytest.raises(click.UsageError, match="Custom input requires 'target'"):
        build_input_stream_from_config({"input": {"type": "custom"}})

    with pytest.raises(click.UsageError, match="Custom transform requires 'target'"):
        build_transform_stream_from_config({"transform": {"type": "custom"}})

    with pytest.raises(click.UsageError, match="Custom output requires 'target'"):
        build_output_stream_from_config({"output": {"type": "custom"}})


def test_cli_custom_input_and_transform_end_to_end(tmp_path: Path) -> None:
    plugin_file = tmp_path / "my_plugins.py"
    plugin_file.write_text(_SAMPLE_PLUGIN, encoding="utf-8")

    data_file = tmp_path / "items.txt"
    data_file.write_text("alpha\nbeta\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "--source",
            str(data_file),
            "custom-input",
            "--target",
            f"{plugin_file}:TxtLinesInput",
            "custom-transform",
            "--target",
            f"{plugin_file}:PrefixTransform",
            "--arg",
            "prefix=ITEM:",
            "jsonl-output",
        ],
    )

    assert result.exit_code == 0, result.output
    lines = result.output.strip().splitlines()
    assert [json.loads(line) for line in lines] == [
        {"value": "ITEM:alpha"},
        {"value": "ITEM:beta"},
    ]


def test_cli_chains_multiple_transforms_and_multiple_outputs(tmp_path: Path) -> None:
    plugin_file = tmp_path / "my_plugins.py"
    plugin_file.write_text(_SAMPLE_PLUGIN, encoding="utf-8")

    data_file = tmp_path / "items.txt"
    data_file.write_text("alpha\nbeta\n", encoding="utf-8")
    csv_file = tmp_path / "backup.csv"

    runner = CliRunner()
    result = runner.invoke(
        cli,
        [
            "--source",
            str(data_file),
            "custom-input",
            "--target",
            f"{plugin_file}:TxtLinesInput",
            "custom-transform",
            "--target",
            f"{plugin_file}:PrefixTransform",
            "--arg",
            "prefix=item:",
            "custom-transform",
            "--target",
            f"{plugin_file}:UpperDictTransform",
            "jsonl-output",
            "csv-output",
            "-o",
            str(csv_file),
        ],
    )

    assert result.exit_code == 0, result.output
    lines = result.output.strip().splitlines()
    assert [json.loads(line) for line in lines] == [
        {"value": "ITEM:ALPHA"},
        {"value": "ITEM:BETA"},
    ]
    assert "ITEM:ALPHA" in csv_file.read_text(encoding="utf-8")
    assert "ITEM:BETA" in csv_file.read_text(encoding="utf-8")
