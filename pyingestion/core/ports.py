from abc import ABC, abstractmethod
from collections.abc import Callable, Generator, Mapping, Sequence
from typing import Any, Generic, overload

from pyingestion.core.session import ExtractionSession
from pyingestion.core.types import (
    T_a,
    T_b,
    T_c,
    T_d,
    T_in_co,
    T_in_contra,
    T_out_co,
    T_out_contra,
    T_src_contra,
    T_val,
)


class InputStream(Generic[T_src_contra, T_in_co], ABC):
    """
    Abstract Base Class representing a generic input stream.
    Its responsibility is to read from a source and yield units of data.
    """

    current_unit_index: int = 0
    total_units: int = 0

    @abstractmethod
    def read(
        self, source: T_src_contra, session: ExtractionSession | None = None
    ) -> Generator[T_in_co, None, None]:
        """
        Reads from the source, updates the session, and yields groups (units) of data.
        """


class TransformStream(Generic[T_in_contra, T_out_co]):
    input_type: type[object] = object
    output_type: type[object] = object

    def transform(self, data: T_in_contra) -> T_out_co:  # pyright: ignore[reportUnusedParameter]
        raise NotImplementedError


class IdentityTransformStream(TransformStream[T_a, T_a]):
    """Pass-through transform that forwards items unchanged."""

    def transform(self, data: T_a) -> T_a:
        return data


class BranchTransformStream(TransformStream[T_in_contra, T_out_co]):
    """
    Binary conditional transform node: evaluates ``predicate(data)`` and routes
    to ``left`` when True or ``right`` when False. Either side can be another
    BranchTransformStream or ChainedTransformStream to form a decision tree.
    """

    def __init__(
        self,
        predicate: Callable[[T_in_contra], bool],
        left: TransformStream[T_in_contra, T_out_co],
        right: TransformStream[T_in_contra, T_out_co],
    ):
        self.predicate = predicate
        self.left = left
        self.right = right
        self.input_type = left.input_type
        self.output_type = left.output_type

    def transform(self, data: T_in_contra) -> T_out_co:
        if self.predicate(data):
            return self.left.transform(data)
        return self.right.transform(data)


class ParallelTransformStream(TransformStream[T_in_contra, dict[str, T_val]]):
    output_type: type[object] = dict

    def __init__(
        self, transforms: Sequence[TransformStream[T_in_contra, Mapping[str, T_val]]]
    ):
        self.transforms = list(transforms)
        if self.transforms:
            self.input_type = self.transforms[0].input_type

    def transform(self, data: T_in_contra) -> dict[str, T_val]:
        result: dict[str, T_val] = {}
        for transform in self.transforms:
            res = transform.transform(data)
            if isinstance(res, Mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
                result.update(res)
        return result


class ChainedTransformStream(TransformStream[T_in_contra, T_out_co]):
    def __init__(self, transforms: Sequence[TransformStream[Any, Any]]):  # pyright: ignore[reportExplicitAny]
        self.transforms = list(transforms)
        if self.transforms:
            self.input_type = self.transforms[0].input_type
            self.output_type = self.transforms[-1].output_type

    @overload
    @classmethod
    def compose(
        cls,
        t1: TransformStream[T_a, T_b],
        t2: TransformStream[T_b, T_c],
        /,
    ) -> "ChainedTransformStream[T_a, T_c]": ...

    @overload
    @classmethod
    def compose(
        cls,
        t1: TransformStream[T_a, T_b],
        t2: TransformStream[T_b, T_c],
        t3: TransformStream[T_c, T_d],
        /,
    ) -> "ChainedTransformStream[T_a, T_d]": ...

    @classmethod
    def compose(
        cls,
        *transforms: TransformStream[Any, Any],  # pyright: ignore[reportExplicitAny]
    ) -> "ChainedTransformStream[Any, Any]":  # pyright: ignore[reportExplicitAny]
        """
        Type-safe constructor for chaining transforms where mypy verifies
        that each step's output matches the next step's input.
        """
        return cls(list(transforms))

    def transform(self, data: T_in_contra) -> T_out_co:
        current: Any = data  # pyright: ignore[reportExplicitAny]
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


class OutputStream(Generic[T_out_contra]):
    input_type: type[object] = object

    def write(self, item: T_out_contra) -> None:  # pyright: ignore[reportUnusedParameter]
        raise NotImplementedError


class MultiOutputStream(OutputStream[T_out_contra]):
    def __init__(self, streams: Sequence[OutputStream[T_out_contra]]):
        self.streams = list(streams)
        if self.streams:
            self.input_type = self.streams[0].input_type

    def write(self, item: T_out_contra) -> None:
        for stream in self.streams:
            stream.write(item)
