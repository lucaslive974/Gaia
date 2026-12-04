from collections.abc import Callable
from typing import cast

from pyingestion.core.events import EventBus
from pyingestion.core.session import ExtractionSession, NoOpExtractionSession


class FileExtractionSession(ExtractionSession):
    def __init__(
        self,
        error_handler: Callable[..., object] | None = None,
        bus: EventBus | None = None,
        **data: object,
    ):
        super().__init__(error_handler=error_handler, bus=bus, **data)

    @classmethod
    def _get_paths(cls, source: str) -> list[str]:
        import os

        paths = [os.path.join(os.getcwd(), ".gaia_resume.json")]
        if os.path.exists(source):
            if os.path.isdir(source):
                paths.append(os.path.join(source, ".gaia_resume.json"))
            else:
                paths.append(
                    os.path.join(
                        os.path.dirname(os.path.abspath(source)),
                        ".gaia_resume.json",
                    )
                )
        return list(set(paths))

    @classmethod
    def load(cls, source: str) -> dict[str, object] | None:
        import json
        import os

        paths = cls._get_paths(source)
        for p in paths:
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        state_data = cast(dict[str, object], json.load(f))
                        # Validate using model validator and return serialized dict
                        validated = cls.model_validate(state_data)
                        res = validated.model_dump()

                        # Ensure compatibility keys
                        if "regex_file" in res and "config_file" not in res:
                            res["config_file"] = res["regex_file"]
                        elif "config_file" in res and "regex_file" not in res:
                            res["regex_file"] = res["config_file"]

                        if res.get("input_dir") == source:
                            return res
                except Exception:
                    pass
        return None

    def save(self, source: str) -> None:
        import json

        paths = self._get_paths(source)
        state_data = self.model_dump()
        state_data["input_dir"] = source
        state_data["output_file"] = self.output_file
        state_data["config_file"] = self.config_file
        state_data["regex_file"] = self.config_file

        for p in paths:
            try:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(state_data, f, indent=4)
            except Exception:
                pass

    def clear(self, source: str) -> None:
        import os

        paths = self._get_paths(source)
        for p in paths:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


__all__ = [
    "ExtractionSession",
    "FileExtractionSession",
    "NoOpExtractionSession",
]
