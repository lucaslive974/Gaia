import csv
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from pyingestion.adapters.inputs import (
    DocxInputStream,
    InputStreamFactory,
    OcrInputStream,
    PdfInputStream,
)
from pyingestion.adapters.outputs import (
    CsvWriteStream,
    JsonlOutputStream,
    MysqlOutputStream,
    OutputStreamFactory,
    SqliteOutputStream,
)
from pyingestion.adapters.transforms import (
    TransformStreamFactory,
)
from pyingestion.core.events import EventBus, PipelineEvents
from pyingestion.core.ports import TransformStream
from pyingestion.core.session import ExtractionSession

# --- CsvWriteStream ---


def test_csv_write_stream_writes_header_once_and_appends(tmp_path: Path) -> None:
    out_file = tmp_path / "results.csv"
    stream = CsvWriteStream(str(out_file))
    assert stream.get_path() == str(out_file)

    stream.write({"name": "Alice", "city": "SP"})
    stream.write({"name": "Bob", "city": "RJ"})

    with open(out_file, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert rows == [
        {"name": "Alice", "city": "SP"},
        {"name": "Bob", "city": "RJ"},
    ]


# --- JsonlOutputStream ---


def test_jsonl_output_stream_writes_to_stdout(
    capsys: pytest.CaptureFixture[str],
) -> None:
    stream = JsonlOutputStream()
    assert stream.is_stdout is True
    assert stream.get_path() is None

    stream.write({"name": "João", "code": "001"})
    stream.write({"name": "Maria", "code": "002"})

    captured = capsys.readouterr()
    lines = captured.out.strip().splitlines()
    assert len(lines) == 2
    assert '"João"' in lines[0]
    assert '"002"' in lines[1]


def test_jsonl_output_stream_writes_to_file(tmp_path: Path) -> None:
    import json

    out_file = tmp_path / "out.jsonl"
    stream = JsonlOutputStream(str(out_file))
    assert stream.is_stdout is False
    assert stream.get_path() == str(out_file)

    stream.write({"a": 1})
    stream.write({"b": 2})

    lines = out_file.read_text(encoding="utf-8").strip().splitlines()
    assert [json.loads(line) for line in lines] == [{"a": 1}, {"b": 2}]


# --- MysqlOutputStream ---


def test_mysql_output_stream_parses_connection_uri() -> None:
    stream = MysqlOutputStream(
        connection_uri="mysql+pymysql://admin:secret@db.local:3307/mydb",
        table_name="records",
    )
    assert stream.user == "admin"
    assert stream.password == "secret"
    assert stream.host == "db.local"
    assert stream.port == 3307
    assert stream.database == "mydb"

    default_port = MysqlOutputStream(
        connection_uri="mysql://user:pass@localhost/appdb",
    )
    assert default_port.port == 3306
    assert default_port.database == "appdb"


def test_mysql_output_stream_missing_pymysql_raises_import_error() -> None:
    stream = MysqlOutputStream(database="mydb")
    with patch.dict("sys.modules", {"pymysql": None}):
        with pytest.raises(ImportError, match="pymysql"):
            stream.write({"col": "val"})


def test_mysql_output_stream_initializes_and_inserts_with_mocked_pymysql() -> None:
    fake_pymysql = types.ModuleType("pymysql")
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_connect = MagicMock(return_value=mock_conn)
    setattr(fake_pymysql, "connect", mock_connect)

    stream = MysqlOutputStream(
        connection_uri="mysql://u:p@host:3306/db",
        table_name="my-table;DROP",
    )

    with patch.dict("sys.modules", {"pymysql": fake_pymysql}):
        # Empty dict is a no-op
        stream.write({})
        mock_connect.assert_not_called()

        stream.write({"field-1": "val1", "field_2": "val2"})

    executed_sql = [call.args[0] for call in mock_cursor.execute.call_args_list]
    assert any("CREATE TABLE IF NOT EXISTS mytableDROP" in sql for sql in executed_sql)
    assert any(
        "INSERT INTO mytableDROP (field1, field_2) VALUES (%s, %s)" in sql
        for sql in executed_sql
    )


# --- Factories ---


def test_output_stream_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    csv_out = OutputStreamFactory.create("csv", {"path": "custom.csv"})
    assert isinstance(csv_out, CsvWriteStream)
    assert csv_out.get_path() == "custom.csv"

    jsonl_stdout = OutputStreamFactory.create("jsonl", {})
    assert isinstance(jsonl_stdout, JsonlOutputStream)
    assert jsonl_stdout.is_stdout is True

    jsonl_file = OutputStreamFactory.create("jsonl", {"path": "out.jsonl"})
    assert isinstance(jsonl_file, JsonlOutputStream)
    assert jsonl_file.get_path() == "out.jsonl"

    sqlite_out = OutputStreamFactory.create(
        "sqlite", {"db_path": "a.db", "table": "tbl"}
    )
    assert isinstance(sqlite_out, SqliteOutputStream)
    assert sqlite_out.db_path == "a.db"
    assert sqlite_out.table_name == "tbl"

    monkeypatch.setenv("DATABASE_URL", "mysql://u:p@localhost/testdb")
    mysql_out = OutputStreamFactory.create("mysql", {"table_name": "items"})
    assert isinstance(mysql_out, MysqlOutputStream)
    assert mysql_out.database == "testdb"
    assert mysql_out.table_name == "items"

    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="DATABASE_URL"):
        OutputStreamFactory.create("mysql", {})

    with pytest.raises(ValueError, match="Unknown output type"):
        OutputStreamFactory.create("postgres", {})


def test_input_stream_factory_create_and_from_file_path() -> None:
    assert isinstance(InputStreamFactory.create("pdf"), PdfInputStream)
    assert isinstance(InputStreamFactory.create("docx"), DocxInputStream)
    assert isinstance(InputStreamFactory.create("ocr"), OcrInputStream)

    with pytest.raises(ValueError, match="Unknown parser type"):
        InputStreamFactory.create("xml")

    assert isinstance(InputStreamFactory.from_file_path("report.docx"), DocxInputStream)
    assert isinstance(InputStreamFactory.from_file_path("scan.png"), OcrInputStream)
    assert isinstance(InputStreamFactory.from_file_path("doc.pdf"), PdfInputStream)


def test_transform_stream_factory_register_and_errors() -> None:
    class _EchoTransform(TransformStream[str, str]):
        def transform(self, data: str) -> str:
            return data

    TransformStreamFactory.register("echo-test", lambda cfg: _EchoTransform())
    try:
        t = TransformStreamFactory.create("echo-test", {})
        assert isinstance(t, _EchoTransform)
    finally:
        TransformStreamFactory._CREATORS.pop("echo-test", None)

    with pytest.raises(ValueError, match="requires 'config_file' or 'rules_file'"):
        TransformStreamFactory.create("regex", {})

    with pytest.raises(ValueError, match="Unknown transform type"):
        TransformStreamFactory.create("unknown-transform", {})


# --- FileInputStream recursive & edge cases ---


def test_file_input_stream_recursive_discovery(tmp_path: Path) -> None:
    sub = tmp_path / "nested"
    sub.mkdir()
    (tmp_path / "a.pdf").write_text("x", encoding="utf-8")
    (sub / "b.pdf").write_text("y", encoding="utf-8")
    (sub / "ignore.txt").write_text("z", encoding="utf-8")

    non_recursive = PdfInputStream(recursive=False)
    assert non_recursive._find_files(str(tmp_path)) == ["a.pdf"]

    recursive = PdfInputStream(recursive=True)
    found = recursive._find_files(str(tmp_path))
    assert found == ["a.pdf", str(Path("nested") / "b.pdf")]

    # Single non-matching file returns empty list
    assert non_recursive._find_files(str(sub / "ignore.txt")) == []

    # Non-existent dir gracefully returns empty list
    assert non_recursive._find_files(str(tmp_path / "does_not_exist")) == []


# --- OcrInputStream session.error regression test ---


def test_ocr_input_stream_emits_session_error_on_image_failure(tmp_path: Path) -> None:
    img_path = tmp_path / "broken.png"
    img_path.write_bytes(b"not-a-valid-image")

    bus = EventBus()
    errors: list[str] = []
    bus.on(
        PipelineEvents.EXTRACTION_ERROR,
        lambda session, error_message: errors.append(error_message),
    )
    session = ExtractionSession(bus=bus)

    ocr = OcrInputStream()
    with patch("shutil.which", return_value="/usr/bin/tesseract"):
        results = list(ocr.read(str(img_path), session=session))

    assert results == [""]
    assert len(errors) == 1
    assert "Error running OCR on image file" in errors[0]
