from collections.abc import Callable, Mapping
from enum import Enum
from typing import Any

from pyingestion.adapters.transforms.chunker import ChunkerTransformStream
from pyingestion.adapters.transforms.regex import NativeRegexEngine
from pyingestion.core.ports import TransformStream


def _create_chunker(cfg: Mapping[str, object]) -> TransformStream[Any, Any]:  # pyright: ignore[reportExplicitAny]
    val_size = cfg.get("chunk_size")
    chunk_size = int(val_size) if isinstance(val_size, (int, str)) else 500
    val_overlap = cfg.get("chunk_overlap")
    chunk_overlap = int(val_overlap) if isinstance(val_overlap, (int, str)) else 100
    device = cfg.get("device")
    device_str = str(device) if device is not None else None
    return ChunkerTransformStream(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        device=device_str,
    )


class TransformStreamType(Enum):
    REGEX = "regex"
    EMBED = "embed"
    EMBED_TRANSFORM = "embed-transform"


class TransformStreamFactory:
    _CREATORS: dict[
        str, Callable[[Mapping[str, object]], TransformStream[Any, Any]]  # pyright: ignore[reportExplicitAny]
    ] = {
        "embed": _create_chunker,
        "embed-transform": _create_chunker,
    }

    @classmethod
    def register(
        cls,
        type_name: str,
        creator: Callable[[Mapping[str, object]], TransformStream[Any, Any]],  # pyright: ignore[reportExplicitAny]
    ) -> None:
        cls._CREATORS[type_name] = creator

    @staticmethod
    def create(
        transform_type: str | TransformStreamType,
        config: Mapping[str, object] | None = None,
    ) -> TransformStream[Any, Any]:  # pyright: ignore[reportExplicitAny]
        pt = (
            transform_type.value
            if isinstance(transform_type, TransformStreamType)
            else transform_type.lower()
        )

        cfg = config or {}
        if pt == "regex":
            rules_file = str(cfg.get("config_file") or cfg.get("rules_file") or "")
            if not rules_file:
                raise ValueError(
                    "Transform of type 'regex' requires 'config_file' or 'rules_file'."
                )
            return NativeRegexEngine.from_file(rules_file)
        elif pt in TransformStreamFactory._CREATORS:
            creator = TransformStreamFactory._CREATORS[pt]
            return creator(cfg)
        else:
            raise ValueError(f"Unknown transform type: {pt}")
