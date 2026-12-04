from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from gaia.main import cli
from pyingestion.core.engine import PyIngestion


def test_main_execution_flow_to_ui(temp_file_factory):
    rules_file = temp_file_factory("rules.toml", '[invoice_title]\nregex = ".*"\n')
    runner = CliRunner()
    with patch("gaia.terminal_ui.run_with_ui") as mock_run:
        result = runner.invoke(
            cli,
            [
                "--source",
                "/dummy",
                "pdf-input",
                "regex-transform",
                "-g",
                rules_file,
            ],
        )
        assert result.exit_code == 0
        mock_run.assert_called_once()
        args, kwargs = mock_run.call_args
        assert args[0] == "/dummy"


def test_main_execution_flow_to_dump():
    runner = CliRunner()
    with patch("gaia.terminal_ui.run_dump_mode") as mock_run_dump:
        result = runner.invoke(cli, ["--dump", __file__, "pdf-input"])
        assert result.exit_code == 0
        mock_run_dump.assert_called_once()


def test_main_execution_flow_to_test(temp_file_factory):
    rules_file = temp_file_factory("rules.toml", '[invoice_title]\nregex = ".*"\n')
    runner = CliRunner()
    with patch("gaia.terminal_ui.run_test_mode") as mock_run_test:
        result = runner.invoke(
            cli, ["--test", __file__, "pdf-input", "regex-transform", "-g", rules_file]
        )
        assert result.exit_code == 0
        mock_run_test.assert_called_once()
        args, kwargs = mock_run_test.call_args
        assert args[0] == __file__


@patch("pyingestion.core.engine.os.path.exists")
def test_app_controller_validations_and_process(mock_exists):
    mock_exists.return_value = True

    controller = PyIngestion()
    input_stream = MagicMock()
    input_stream.read.return_value = iter([])
    transform_stream = MagicMock()
    output_stream = MagicMock()

    success = controller.process(
        source="/dummy/input",
        input_stream=input_stream,
        transform_stream=transform_stream,
        output_stream=output_stream,
    )
    assert success is True
    mock_exists.assert_any_call("/dummy/input")


@patch("gaia.terminal_ui.Console")
@patch("gaia.terminal_ui.Progress")
@patch("gaia.terminal_ui.Live")
@patch("gaia.terminal_ui.TerminalManager")
@patch("pyingestion.PyIngestion")
@patch("pyingestion.adapters.session.FileExtractionSession")
@patch("gaia.terminal_ui.os.path.exists")
@patch("gaia.terminal_ui.os.remove")
def test_cli_log_deletion(
    mock_remove,
    mock_exists,
    mock_session_store,
    mock_pyingestion,
    mock_terminal_manager,
    mock_live,
    mock_progress,
    mock_console,
):
    mock_exists.side_effect = lambda p: True if "gaia_errors.log" in p else False

    input_stream = MagicMock()
    transform_stream = MagicMock()
    output_stream = MagicMock()

    # Scenario 1: Resume is False -> Should remove gaia_errors.log if it exists
    from gaia.terminal_ui import run_with_ui

    run_with_ui(
        source="/dummy/input",
        input_stream=input_stream,
        transform_stream=transform_stream,
        output_stream=output_stream,
        resume=False,
    )
    mock_remove.assert_called_once()

    # Scenario 2: Resume is True -> Should NOT remove gaia_errors.log
    mock_remove.reset_mock()
    mock_session_store_instance = MagicMock()
    mock_session_store_instance.load.return_value = {
        "processed_files": ["file1.pdf"],
        "successful_pages": 10,
        "failed_pages": 2,
        "total_pages": 12,
    }
    mock_session_store.return_value = mock_session_store_instance
    mock_session_store.load.return_value = mock_session_store_instance.load.return_value

    run_with_ui(
        source="/dummy/input",
        input_stream=input_stream,
        transform_stream=transform_stream,
        output_stream=output_stream,
        resume=True,
    )
    mock_remove.assert_not_called()


@patch("pyingestion.core.engine.os.path.exists")
def test_gaia_process_with_direct_file(mock_exists):
    mock_exists.return_value = True

    input_stream = MagicMock()
    input_stream.read.return_value = iter(["page text"])
    input_stream.current_unit_index = 1
    input_stream.total_units = 1

    transform_stream = MagicMock()
    transform_stream.transform.return_value = {"field": "value"}
    output_stream = MagicMock()

    controller = PyIngestion()
    session = MagicMock()
    session.is_cancelled = False

    success = controller.process(
        source="/dummy/input/file.pdf",
        input_stream=input_stream,
        transform_stream=transform_stream,
        output_stream=output_stream,
        session=session,
    )
    assert success is True
    input_stream.read.assert_called_once_with("/dummy/input/file.pdf", session=session)
    transform_stream.transform.assert_called_once_with("page text")
    output_stream.write.assert_called_once_with({"field": "value"})


def test_default_output_stream_generator():
    from pyingestion.adapters.outputs import DefaultOutputStream

    stream = DefaultOutputStream()
    stream.write({"field": "val1"})
    stream.write({"field": "val2"})

    # Test that iterating over it returns a generator yielding items
    results = list(stream)
    assert results == [{"field": "val1"}, {"field": "val2"}]


def test_cli_jsonl_output_runs_headless_and_streams_stdout(tmp_path, temp_file_factory):
    import json

    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")
    rules_file = temp_file_factory(
        "rules.toml",
        "[title]\nregex = 'Title:\\s*(\\S+)'\nrequired = true\n",
    )

    mock_reader = MagicMock()
    page1 = MagicMock()
    page1.extract_text.return_value = "Title: Doc-01"
    page2 = MagicMock()
    page2.extract_text.return_value = "Title: Doc-02"
    mock_reader.pages = [page1, page2]

    runner = CliRunner()
    with (
        patch("pyingestion.adapters.inputs.pdf.PdfReader", return_value=mock_reader),
        patch("gaia.terminal_ui.run_with_ui") as mock_ui,
    ):
        result = runner.invoke(
            cli,
            [
                "--source",
                str(pdf_file),
                "pdf-input",
                "regex-transform",
                "-g",
                rules_file,
                "jsonl-output",
            ],
        )

    assert result.exit_code == 0
    mock_ui.assert_not_called()
    lines = result.output.strip().splitlines()
    assert [json.loads(line) for line in lines] == [
        {"title": "Doc-01"},
        {"title": "Doc-02"},
    ]


def test_cli_headless_dump_mode_outputs_raw_text(tmp_path):
    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")

    mock_reader = MagicMock()
    page1 = MagicMock()
    page1.extract_text.return_value = "Raw Page Content 123"
    mock_reader.pages = [page1]

    runner = CliRunner()
    with (
        patch("pyingestion.adapters.inputs.pdf.PdfReader", return_value=mock_reader),
        patch("gaia.terminal_ui.run_dump_mode") as mock_dump_ui,
    ):
        result = runner.invoke(cli, ["--headless", "-d", str(pdf_file)])

    assert result.exit_code == 0
    mock_dump_ui.assert_not_called()
    assert result.output == "Raw Page Content 123\n"


def test_cli_headless_test_mode_outputs_compact_json(tmp_path, temp_file_factory):
    import json

    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")
    rules_file = temp_file_factory(
        "rules.toml",
        "[title]\nregex = 'Title:\\s*(\\S+)'\nrequired = true\n"
        "[opt]\nregex = 'Opt:\\s*(\\S+)'\nrequired = false\n",
    )

    mock_reader = MagicMock()
    page1 = MagicMock()
    page1.extract_text.return_value = "Title: Doc-99"
    mock_reader.pages = [page1]

    runner = CliRunner()
    with (
        patch("pyingestion.adapters.inputs.pdf.PdfReader", return_value=mock_reader),
        patch("gaia.terminal_ui.run_test_mode") as mock_test_ui,
    ):
        result = runner.invoke(
            cli,
            [
                "--headless",
                "-t",
                str(pdf_file),
                "regex-transform",
                "-g",
                rules_file,
            ],
        )

    assert result.exit_code == 0
    mock_test_ui.assert_not_called()
    payload = json.loads(result.output)
    assert payload["ok"] is True
    assert payload["missing_required"] == []
    assert payload["fields"]["title"] == {
        "matched": True,
        "required": True,
        "value": "Doc-99",
    }
    assert payload["fields"]["opt"] == {
        "matched": False,
        "required": False,
        "value": "",
    }


def test_cli_headless_test_mode_missing_required_exits_nonzero(
    tmp_path, temp_file_factory
):
    import json

    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")
    rules_file = temp_file_factory(
        "rules.toml",
        "[title]\nregex = 'Title:\\s*(\\S+)'\nrequired = true\n",
    )

    mock_reader = MagicMock()
    page1 = MagicMock()
    page1.extract_text.return_value = "No matching fields here"
    mock_reader.pages = [page1]

    runner = CliRunner()
    with patch("pyingestion.adapters.inputs.pdf.PdfReader", return_value=mock_reader):
        result = runner.invoke(
            cli,
            [
                "--headless",
                "-t",
                str(pdf_file),
                "regex-transform",
                "-g",
                rules_file,
            ],
        )

    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert payload["ok"] is False
    assert payload["missing_required"] == ["title"]


def test_cli_docs_command_prints_full_and_short_guides():
    runner = CliRunner()
    with patch("gaia.terminal_ui.run_with_ui") as mock_ui:
        full_res = runner.invoke(cli, ["docs"])
        short_res = runner.invoke(cli, ["docs", "--short"])

    assert full_res.exit_code == 0
    assert "AI Agent Operational Guide" in full_res.output
    assert "gaia --headless -d" in full_res.output

    assert short_res.exit_code == 0
    assert "Quick Reference for LLMs" in short_res.output
    assert len(short_res.output) < len(full_res.output)
    mock_ui.assert_not_called()
