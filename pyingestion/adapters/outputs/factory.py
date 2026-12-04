import os
from collections.abc import Mapping
from enum import Enum

from pyingestion.adapters.outputs.csv import CsvWriteStream
from pyingestion.adapters.outputs.jsonl import JsonlOutputStream
from pyingestion.adapters.outputs.mysql import MysqlOutputStream
from pyingestion.adapters.outputs.sqlite import SqliteOutputStream
from pyingestion.core.ports import OutputStream


class OutputStreamType(Enum):
    CSV = "csv"
    JSONL = "jsonl"
    SQLITE = "sqlite"
    MYSQL = "mysql"


class OutputStreamFactory:
    @staticmethod
    def create(
        output_type: str | OutputStreamType,
        config: Mapping[str, object] | None = None,
    ) -> OutputStream[dict[str, str]]:
        pt = (
            output_type.value
            if isinstance(output_type, OutputStreamType)
            else output_type.lower()
        )

        cfg = config or {}

        if pt == "csv":
            out_path = str(cfg.get("path") or cfg.get("output") or "output.csv")
            return CsvWriteStream(out_path)
        elif pt == "jsonl":
            raw_path = cfg.get("path") or cfg.get("output")
            return JsonlOutputStream(str(raw_path) if raw_path else None)
        elif pt == "sqlite":
            db_path = str(cfg.get("db_path") or cfg.get("path") or "records.db")
            table_name = str(
                cfg.get("table_name") or cfg.get("table") or "extracted_data"
            )
            return SqliteOutputStream(db_path, table_name)
        elif pt == "mysql":
            conn_uri = str(
                cfg.get("connection_uri")
                or cfg.get("connection")
                or os.environ.get("DATABASE_URL")
                or ""
            )
            if not conn_uri:
                raise ValueError(
                    "MySQL output requires 'connection_uri' or env var 'DATABASE_URL'."
                )
            table_name = str(
                cfg.get("table_name") or cfg.get("table") or "extracted_data"
            )
            return MysqlOutputStream(connection_uri=conn_uri, table_name=table_name)
        else:
            raise ValueError(f"Unknown output type: {pt}")
