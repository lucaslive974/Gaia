import importlib.util
import os
from collections.abc import Mapping
from typing import TypeVar

T_stream = TypeVar("T_stream")

_RESERVED_CONFIG_KEYS = frozenset({"type", "target"})


def _parse_target(target: str) -> tuple[str, str]:
    if ":" not in target:
        raise ValueError(
            f"Invalid custom plugin target '{target}'. Expected format 'path/to/file.py:SymbolName'."
        )
    file_path, symbol_name = target.rsplit(":", 1)
    file_path = file_path.strip()
    symbol_name = symbol_name.strip()
    if not file_path or not symbol_name:
        raise ValueError(
            f"Invalid custom plugin target '{target}'. Expected format 'path/to/file.py:SymbolName'."
        )
    return file_path, symbol_name


def load_custom_stream(
    target: str,
    expected_base: type[T_stream],
    config: Mapping[str, object] | None = None,
) -> T_stream:
    """
    Dynamically loads a custom stream class or factory function from a local .py file.

    Target format: ``path/to/module.py:ClassOrFactoryName``.
    """
    file_path, symbol_name = _parse_target(target)
    abs_path = os.path.abspath(file_path)

    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"Custom plugin file not found: '{file_path}'.")

    module_name = f"pyingestion_custom_{abs(hash(abs_path))}"
    spec = importlib.util.spec_from_file_location(module_name, abs_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load Python module from '{file_path}'.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    if not hasattr(module, symbol_name):
        raise AttributeError(
            f"Symbol '{symbol_name}' not found in plugin file '{file_path}'."
        )

    symbol = getattr(module, symbol_name)
    kwargs = {k: v for k, v in (config or {}).items() if k not in _RESERVED_CONFIG_KEYS}

    if isinstance(symbol, type):
        if not issubclass(symbol, expected_base):
            raise TypeError(
                f"Plugin class '{symbol_name}' must inherit from {expected_base.__name__}."
            )
        return symbol(**kwargs)

    if callable(symbol):
        instance = symbol(kwargs)
        if not isinstance(instance, expected_base):
            raise TypeError(
                f"Plugin factory '{symbol_name}' must return an instance of {expected_base.__name__}."
            )
        return instance

    raise TypeError(
        f"Plugin symbol '{symbol_name}' must be a subclass of {expected_base.__name__} or a factory callable."
    )
