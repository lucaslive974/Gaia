from abc import ABC, abstractmethod
from collections.abc import Generator
from typing import Generic, TypeVar, cast

from pyingestion.core.session import ExtractionSession
from pyingestion.core.types import T_in, T_out, T_source

T_transform_in = TypeVar("T_transform_in", contravariant=True)
T_transform_out = TypeVar("T_transform_out", covariant=True)


class InputStream(Generic[T_source, T_in], ABC):
    """
    Abstract Base Class representing a generic input stream.
    Its responsibility is to read from a source and yield text units.
    """

    current_unit_index: int = 0
    total_units: int = 0

    @abstractmethod
    def read(
        self, source: T_source, session: ExtractionSession | None = None
    ) -> Generator[T_in, None, None]:
        """
        Reads from the source, updates the session, and yields groups (units) of text.
        """


class TransformStream(Generic[T_transform_in, T_transform_out]):
    input_type: type[T_transform_in] = cast(type[T_transform_in], object)
    output_type: type[T_transform_out] = cast(type[T_transform_out], object)

    def transform(self, data: T_transform_in) -> T_transform_out:  # pyright: ignore[reportUnusedParameter]
        raise NotImplementedError


class ParallelTransformStream(TransformStream[T_transform_in, dict[str, object]]):
    input_type: type[T_transform_in] = cast(type[T_transform_in], object)
    output_type: type[dict[str, object]] = cast(type[dict[str, object]], dict)

    def __init__(
        self, transforms: list[TransformStream[T_transform_in, dict[str, object]]]
    ):
        self.transforms = transforms
        if transforms:
            self.input_type = transforms[0].input_type

    def transform(self, data: T_transform_in) -> dict[str, object]:
        result: dict[str, object] = {}
        for transform in self.transforms:
            res = transform.transform(data)
            if isinstance(res, dict):  # pyright: ignore[reportUnnecessaryIsInstance]
                result.update(res)
        return result


class ChainedTransformStream(TransformStream[object, object]):
    def __init__(self, transforms: list[TransformStream[object, object]]):
        self.transforms = transforms
        if transforms:
            self.input_type = transforms[0].input_type
            self.output_type = transforms[-1].output_type

    def transform(self, data: object) -> object:
        current = data
        for transform in self.transforms:
            current = transform.transform(current)
        return current


class RegexEngine(TransformStream[str, dict[str, str]], ABC):
    @abstractmethod
    def parse(self, text: str) -> dict[str, str]:
        """
        Parses text sequentially using compiled patterns.
        Raises ValueError if a required pattern is not matched.
        """

    @abstractmethod
    def parse_test(self, text: str) -> tuple[dict[str, str], dict[str, bool]]:
        """
        Parses text sequentially using compiled patterns for testing/debugging.
        Does not raise ValueError, returns parsed fields and matched status.
        """


class OutputStream(Generic[T_out]):
    input_type: type[T_out] = cast(type[T_out], object)

    def write(self, item: T_out) -> None:  # pyright: ignore[reportUnusedParameter]
        raise NotImplementedError


class MultiOutputStream(OutputStream[T_out]):
    input_type: type[T_out] = cast(type[T_out], object)

    def __init__(self, streams: list[OutputStream[T_out]]):
        self.streams = streams
        if streams:
            self.input_type = streams[0].input_type

    def write(self, item: T_out) -> None:
        for stream in self.streams:
            stream.write(item)
