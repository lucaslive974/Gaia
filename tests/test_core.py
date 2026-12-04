from collections.abc import Generator

import pytest

from pyingestion.adapters.inputs import PdfInputStream
from pyingestion.adapters.outputs import DefaultOutputStream
from pyingestion.core.engine import PyIngestion
from pyingestion.core.events import EventBus, PipelineEvents
from pyingestion.core.ports import (
    BranchTransformStream,
    ChainedTransformStream,
    IdentityTransformStream,
    InputStream,
    MultiOutputStream,
    OutputStream,
    ParallelTransformStream,
    TransformStream,
)
from pyingestion.core.session import ExtractionSession, NoOpExtractionSession


class _ListInputStream(InputStream[list[str], str]):
    def read(
        self, source: list[str], session: ExtractionSession | None = None
    ) -> Generator[str, None, None]:
        self.total_units = len(source)
        for idx, item in enumerate(source, start=1):
            self.current_unit_index = idx
            yield item


class _UpperTransform(TransformStream[str, str]):
    input_type = str
    output_type = str

    def transform(self, data: str) -> str:
        return data.upper()


class _KeyTransform(TransformStream[str, dict[str, str]]):
    input_type = str
    output_type = dict

    def __init__(self, key: str):
        self.key = key

    def transform(self, data: str) -> dict[str, str]:
        return {self.key: data}


class _CountTransform(TransformStream[dict[str, str], int]):
    input_type = dict
    output_type = int

    def transform(self, data: dict[str, str]) -> int:
        return len(data)


# --- Ports & Composers ---


def test_base_stream_methods_raise_not_implemented() -> None:
    base_transform: TransformStream[str, str] = TransformStream()
    with pytest.raises(NotImplementedError):
        base_transform.transform("x")

    base_output: OutputStream[str] = OutputStream()
    with pytest.raises(NotImplementedError):
        base_output.write("x")


def test_parallel_transform_stream_merges_results() -> None:
    parallel = ParallelTransformStream([_KeyTransform("a"), _KeyTransform("b")])
    assert parallel.input_type is str
    assert parallel.transform("hello") == {"a": "hello", "b": "hello"}


def test_chained_transform_stream_list_and_compose() -> None:
    chain_two = ChainedTransformStream.compose(_UpperTransform(), _KeyTransform("val"))
    assert chain_two.input_type is str
    assert chain_two.output_type is dict
    assert chain_two.transform("abc") == {"val": "ABC"}

    chain_three = ChainedTransformStream.compose(
        _UpperTransform(), _KeyTransform("val"), _CountTransform()
    )
    assert chain_three.input_type is str
    assert chain_three.output_type is int
    assert chain_three.transform("abc") == 1

    chain_list: ChainedTransformStream[str, dict[str, str]] = ChainedTransformStream(
        [_UpperTransform(), _KeyTransform("val")]
    )
    assert chain_list.transform("xyz") == {"val": "XYZ"}


def test_multi_output_stream_writes_to_all_targets() -> None:
    out1 = DefaultOutputStream()
    out2 = DefaultOutputStream()
    multi = MultiOutputStream([out1, out2])

    multi.write({"k": "v1"})
    multi.write({"k": "v2"})

    assert list(out1) == [{"k": "v1"}, {"k": "v2"}]
    assert list(out2) == [{"k": "v1"}, {"k": "v2"}]


def test_branch_transform_stream_nested_decision_tree() -> None:
    def is_long(text: str) -> bool:
        return len(text) > 3

    def starts_with_g(text: str) -> bool:
        return text.startswith("g")

    # Tree:
    #   if len > 3:
    #       if starts with 'g': upper -> {"bucket": ...}
    #       else: identity -> {"bucket": ...}
    #   else:
    #       {"short": ...}
    left_subtree = BranchTransformStream(
        predicate=starts_with_g,
        left=ChainedTransformStream.compose(_UpperTransform(), _KeyTransform("bucket")),
        right=ChainedTransformStream.compose(
            IdentityTransformStream[str](), _KeyTransform("bucket")
        ),
    )
    root_branch = BranchTransformStream(
        predicate=is_long,
        left=left_subtree,
        right=_KeyTransform("short"),
    )

    out = DefaultOutputStream()
    runner = PyIngestion()
    ok = runner.process(
        source=["hi", "python", "ok", "gaia"],
        input_stream=_ListInputStream(),
        transform_stream=root_branch,
        output_stream=out,
    )

    assert ok is True
    assert list(out) == [
        {"short": "hi"},
        {"bucket": "python"},
        {"short": "ok"},
        {"bucket": "GAIA"},
    ]


# --- PyIngestion Engine ---


def test_engine_missing_source_without_session_raises() -> None:
    runner = PyIngestion()
    with pytest.raises(FileNotFoundError, match="does not exist"):
        runner.process(
            source="/nonexistent/path/gaia_missing_source",
            input_stream=PdfInputStream(),
            transform_stream=_KeyTransform("v"),
            output_stream=DefaultOutputStream(),
        )


def test_engine_missing_source_with_session_emits_error() -> None:
    runner = PyIngestion()
    bus = EventBus()
    errors: list[str] = []
    bus.on(
        PipelineEvents.EXTRACTION_ERROR,
        lambda session, error_message: errors.append(error_message),
    )
    session = ExtractionSession(bus=bus)

    ok = runner.process(
        source="/nonexistent/path/gaia_missing_source",
        input_stream=PdfInputStream(),
        transform_stream=_KeyTransform("v"),
        output_stream=DefaultOutputStream(),
        session=session,
    )

    assert ok is False
    assert len(errors) == 1
    assert "does not exist" in errors[0]


def test_engine_skips_empty_units_and_processes_non_empty() -> None:
    runner = PyIngestion()
    out = DefaultOutputStream()

    ok = runner.process(
        source=["", "   ", "valid", "\n\t"],
        input_stream=_ListInputStream(),
        transform_stream=_KeyTransform("text"),
        output_stream=out,
    )

    assert ok is True
    assert list(out) == [{"text": "valid"}]


def test_engine_stops_on_cancellation_without_completing() -> None:
    runner = PyIngestion()
    bus = EventBus()
    completed: list[bool] = []
    bus.on(PipelineEvents.EXTRACTION_COMPLETED, lambda **kwargs: completed.append(True))
    session = ExtractionSession(bus=bus)

    def cancel_after_first(**kwargs: object) -> None:
        session.is_cancelled = True

    bus.on(PipelineEvents.PAGE_PROCESSED, cancel_after_first)
    out = DefaultOutputStream()

    ok = runner.process(
        source=["first", "second", "third"],
        input_stream=_ListInputStream(),
        transform_stream=_KeyTransform("text"),
        output_stream=out,
        session=session,
    )

    assert ok is True
    assert list(out) == [{"text": "first"}]
    assert completed == []


def test_engine_handles_value_error_with_and_without_session() -> None:
    class _FailingTransform(TransformStream[str, dict[str, str]]):
        def transform(self, data: str) -> dict[str, str]:
            raise ValueError("bad format")

        def parse_test(self, data: str) -> tuple[dict[str, str], dict[str, bool]]:
            raise RuntimeError("parse_test crashed")

    runner = PyIngestion()
    out = DefaultOutputStream()

    # Without session: should not raise and should not write
    assert (
        runner.process(
            source=["bad"],
            input_stream=_ListInputStream(),
            transform_stream=_FailingTransform(),
            output_stream=out,
        )
        is True
    )
    assert list(out) == []

    # With session: parse_test crash is swallowed and failure is logged
    failed_logs: list[tuple[str, int, str, dict[str, str] | None]] = []
    session = ExtractionSession(
        error_handler=lambda text, idx, msg, data: failed_logs.append(
            (text, idx, msg, data)
        )
    )
    assert (
        runner.process(
            source=["bad"],
            input_stream=_ListInputStream(),
            transform_stream=_FailingTransform(),
            output_stream=out,
            session=session,
        )
        is True
    )
    assert session.failed_pages == 1
    assert failed_logs == [("bad", 1, "bad format", None)]


def test_engine_handles_unexpected_exception_in_input_stream() -> None:
    class _BrokenInput(InputStream[list[str], str]):
        def read(
            self, source: list[str], session: ExtractionSession | None = None
        ) -> Generator[str, None, None]:
            raise RuntimeError("disk read failure")
            yield  # pragma: no cover

    runner = PyIngestion()
    bus = EventBus()
    errors: list[str] = []
    bus.on(
        PipelineEvents.EXTRACTION_ERROR,
        lambda session, error_message: errors.append(error_message),
    )
    session = ExtractionSession(bus=bus)

    ok = runner.process(
        source=["x"],
        input_stream=_BrokenInput(),
        transform_stream=_KeyTransform("v"),
        output_stream=DefaultOutputStream(),
        session=session,
    )

    assert ok is False
    assert errors == ["disk read failure"]


# --- Session ---


def test_noop_extraction_session_emits_no_events() -> None:
    bus = EventBus()
    called: list[str] = []
    for event in (
        PipelineEvents.EXTRACTION_STARTED,
        PipelineEvents.FILE_STARTED,
        PipelineEvents.PAGE_STARTED,
        PipelineEvents.PAGE_PROCESSED,
        PipelineEvents.FILE_COMPLETED,
        PipelineEvents.EXTRACTION_COMPLETED,
        PipelineEvents.EXTRACTION_ERROR,
    ):
        bus.on(event, lambda *a, **kw: called.append("hit"))

    session = NoOpExtractionSession(bus=bus)
    session.start(1)
    session.start_file(1, "a.pdf")
    session.start_page(1, 1)
    session.process_page_result(True, 1, 1)
    session.complete_file(1)
    session.complete()
    session.error("boom")
    session.save("src")
    session.clear("src")

    assert called == []
