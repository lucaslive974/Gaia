import os
from typing import cast

from pyingestion.core.ports import InputStream, OutputStream, TransformStream
from pyingestion.core.session import ExtractionSession
from pyingestion.core.types import T_in, T_out, T_source


class PyIngestion:
    """
    Stateless pipeline execution runner.
    """

    @staticmethod
    def _validate_source(source: object, session: ExtractionSession | None) -> bool:
        if isinstance(source, str) and not os.path.exists(source):
            msg = f"The input directory '{source}' does not exist."
            if session:
                session.error(msg)
                return False
            raise FileNotFoundError(msg)
        return True

    @staticmethod
    def _is_empty_unit(unit: object) -> bool:
        return isinstance(unit, str) and not unit.strip()

    @staticmethod
    def _extract_partial_results(
        transform_stream: TransformStream[T_in, T_out],
        unit: T_in,
    ) -> dict[str, str] | None:
        parse_test_fn = getattr(transform_stream, "parse_test", None)
        if not parse_test_fn:
            return None
        try:
            res = cast(tuple[dict[str, str], object], parse_test_fn(unit))
            return res[0]
        except Exception:
            return None

    def _handle_unit_error(
        self,
        unit: T_in,
        unit_index: int,
        total_units: int,
        error: ValueError,
        transform_stream: TransformStream[T_in, T_out],
        session: ExtractionSession | None,
    ) -> None:
        if not session:
            return
        partial_results = self._extract_partial_results(transform_stream, unit)
        session.log_failed_page(
            str(unit),
            unit_index,
            str(error),
            partial_results,
        )
        session.process_page_result(False, unit_index, total_units)

    def _process_unit(
        self,
        unit: T_in,
        unit_index: int,
        total_units: int,
        transform_stream: TransformStream[T_in, T_out],
        output_stream: OutputStream[T_out],
        session: ExtractionSession | None,
    ) -> None:
        if session:
            session.start_page(unit_index, total_units)

        try:
            transformed = transform_stream.transform(unit)
            if session:
                session.process_page_result(True, unit_index, total_units)
            output_stream.write(transformed)
        except ValueError as e:
            self._handle_unit_error(
                unit=unit,
                unit_index=unit_index,
                total_units=total_units,
                error=e,
                transform_stream=transform_stream,
                session=session,
            )

    def process(
        self,
        source: T_source,
        input_stream: InputStream[T_source, T_in],
        transform_stream: TransformStream[T_in, T_out],
        output_stream: OutputStream[T_out],
        session: ExtractionSession | None = None,
    ) -> bool:
        if not self._validate_source(source, session):
            return False

        try:
            for unit in input_stream.read(source, session=session):
                if session and session.is_cancelled:
                    break

                if self._is_empty_unit(unit):
                    continue

                self._process_unit(
                    unit=unit,
                    unit_index=input_stream.current_unit_index,
                    total_units=input_stream.total_units,
                    transform_stream=transform_stream,
                    output_stream=output_stream,
                    session=session,
                )

            if session and not session.is_cancelled:
                session.complete()
            return True

        except Exception as e:
            if session:
                session.error(str(e))
            return False
