from pyingestion.core.ports import OutputStream


class SqliteOutputStream(OutputStream[dict[str, str]]):
    def __init__(self, db_path: str, table_name: str = "extracted_data"):
        self.db_path = db_path
        self.table_name = table_name
        self._initialized = False

    def _initialize(self, sample_dict: dict[str, str]):
        import sqlite3

        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            sanitized_table = "".join(
                c for c in self.table_name if c.isalnum() or c == "_"
            )
            columns = []
            for key in sample_dict:
                sanitized_col = "".join(c for c in key if c.isalnum() or c == "_")
                columns.append(f"{sanitized_col} TEXT")

            columns_str = ", ".join(columns)
            cursor.execute(
                f"CREATE TABLE IF NOT EXISTS {sanitized_table} ({columns_str})"
            )
            conn.commit()
        finally:
            conn.close()
        self._initialized = True

    def write(self, item: dict[str, str]) -> None:
        if not item:
            return
        if not self._initialized:
            self._initialize(item)

        import sqlite3

        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            sanitized_table = "".join(
                c for c in self.table_name if c.isalnum() or c == "_"
            )
            keys = []
            values = []
            for k, v in item.items():
                sanitized_key = "".join(c for c in k if c.isalnum() or c == "_")
                keys.append(sanitized_key)
                values.append(v)

            placeholders = ", ".join(["?"] * len(keys))
            columns_str = ", ".join(keys)
            cursor.execute(
                f"INSERT INTO {sanitized_table} ({columns_str}) VALUES ({placeholders})",
                values,
            )
            conn.commit()
        finally:
            conn.close()
