from pyingestion.core.ports import OutputStream


class DefaultOutputStream(OutputStream[dict[str, str]]):
    def __init__(self):
        self._data: list[dict[str, str]] = []

    def write(self, item: dict[str, str]):
        self._data.append(item)

    def __iter__(self):
        for item in self._data:
            yield item
