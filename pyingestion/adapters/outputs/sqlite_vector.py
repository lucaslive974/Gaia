import json
import sqlite3

from pyingestion.core.ports import OutputStream


class SqliteVectorOutputStream(OutputStream[list[dict[str, object]]]):
    def __init__(
        self, db_path: str = "vector_store.db", table_name: str = "embeddings"
    ):
        self.db_path = db_path
        self.table_name = table_name
        self._initialized = False

    def _initialize(self):
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS {self.table_name} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    embedding TEXT NOT NULL,
                    metadata TEXT
                )
            """)
            conn.commit()
        finally:
            conn.close()
        self._initialized = True

    def write(self, item: list[dict[str, object]]) -> None:
        if not self._initialized:
            self._initialize()

        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            for chunk_data in item:
                text = chunk_data["text"]
                embedding_str = json.dumps(chunk_data["embedding"])
                metadata_str = json.dumps(chunk_data.get("metadata", {}))

                cursor.execute(
                    f"INSERT INTO {self.table_name} (text, embedding, metadata) VALUES (?, ?, ?)",
                    (text, embedding_str, metadata_str),
                )
            conn.commit()
        finally:
            conn.close()
