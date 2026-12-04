import csv
from os import path

from pyingestion.core.ports import OutputStream


class CsvWriteStream(OutputStream[dict[str, str]]):
    def __init__(self, path_output: str = "output.csv"):
        self._path = path_output

    def get_path(self):
        return self._path

    def write(self, item: dict[str, str]):
        output_path = self._path
        file_exists = path.exists(output_path)

        with open(output_path, mode="a", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(
                csv_file, fieldnames=item.keys(), skipinitialspace=True
            )
            if not file_exists:
                writer.writeheader()
            writer.writerow(item)
