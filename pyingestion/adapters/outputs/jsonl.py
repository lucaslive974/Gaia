import json
import sys

from pyingestion.core.ports import OutputStream


class JsonlOutputStream(OutputStream[object]):
    """
    Streaming JSON Lines (NDJSON) output stream.
    Writes one JSON object per line to stdout (default) or a file path.
    """

    def __init__(self, output_path: str | None = None):
        self._path = output_path

    @property
    def is_stdout(self) -> bool:
        return self._path is None

    def get_path(self) -> str | None:
        return self._path

    def write(self, item: object) -> None:
        line = json.dumps(item, ensure_ascii=False) + "\n"
        if self._path is None:
            sys.stdout.write(line)
            sys.stdout.flush()
            return

        with open(self._path, mode="a", encoding="utf-8") as f:
            f.write(line)
