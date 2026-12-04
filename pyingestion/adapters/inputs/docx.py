import os
from collections.abc import Generator

from pyingestion.adapters.inputs.base import FileInputStream
from pyingestion.core.session import ExtractionSession


class DocxInputStream(FileInputStream):
    """
    DOCX input stream using python-docx to extract text.
    """

    def __init__(self, pages_per_unit: int = 1, recursive: bool = False):
        self.pages_per_unit = pages_per_unit
        self.recursive = recursive
        self.current_unit_index = 0
        self.total_units = 0

    def accepts(self, file_path: str) -> bool:
        return file_path.lower().endswith(".docx")

    def _parse_pages(self, docx_path: str) -> list[str]:
        import docx
        from docx.table import Table as DocxTable
        from docx.text.paragraph import Paragraph

        doc = docx.Document(docx_path)
        pages: list[str] = []
        current_page_text: list[str] = []

        def has_page_break(p: Paragraph) -> bool:
            if p.paragraph_format.page_break_before:
                return True
            p_xml = p._element.xml  # pyright: ignore[reportPrivateUsage]
            if "w:br" in p_xml and 'type="page"' in p_xml:
                return True
            return False

        def get_table_text(table: DocxTable) -> str:
            text_parts = []
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    cell_p_texts = [p.text for p in cell.paragraphs]
                    row_text.append(" ".join(cell_p_texts))
                text_parts.append(" | ".join(row_text))
            return "\n".join(text_parts)

        body_elm = doc.element.body
        for child in body_elm.iterchildren():
            if child.tag.endswith("p"):
                p = Paragraph(child, doc)
                p_text = p.text
                if has_page_break(p) and current_page_text:
                    pages.append("\n".join(current_page_text))
                    current_page_text = []
                current_page_text.append(p_text)
            elif child.tag.endswith("tbl"):
                tbl = DocxTable(child, doc)
                tbl_text = get_table_text(tbl)
                current_page_text.append(tbl_text)

        if current_page_text:
            pages.append("\n".join(current_page_text))

        if not pages:
            pages = [""]
        return pages

    def get_page_count(self, docx_path: str) -> int:
        """
        Returns the simulated/detected number of pages in the DOCX file.
        """
        pages = self._parse_pages(docx_path)
        return len(pages)

    def read(
        self, source: str, session: ExtractionSession | None = None
    ) -> Generator[str, None, None]:
        files = self._find_files(source)
        if session:
            session.start(len(files))
            processed_files_set = set(session.processed_files)
        else:
            processed_files_set = set()

        for idx, rel_file_path in enumerate(files, start=1):
            if rel_file_path in processed_files_set:
                continue

            if os.path.isdir(source):
                full_file_path = os.path.join(source, rel_file_path)
            else:
                full_file_path = source

            if session:
                if session.is_cancelled:
                    break
                session.start_file(idx, full_file_path)

            try:
                pages = self._parse_pages(full_file_path)
                total_pages = len(pages)
                if session:
                    session.total_pages += total_pages

                total_units = (
                    total_pages + self.pages_per_unit - 1
                ) // self.pages_per_unit
                self.total_units = total_units

                unit_pages = []
                unit_index = 1

                for page_text in pages:
                    if session and session.is_cancelled:
                        break

                    self.current_unit_index = unit_index
                    unit_pages.append(page_text)

                    if len(unit_pages) == self.pages_per_unit:
                        yield "\n".join(unit_pages)
                        unit_pages = []
                        unit_index += 1

                if unit_pages and not (session and session.is_cancelled):
                    self.current_unit_index = unit_index
                    yield "\n".join(unit_pages)

            except Exception as e:
                if session:
                    session.error(f"Error in file {rel_file_path}: {e}")
                else:
                    raise e
                continue

            if session:
                session.processed_files.append(rel_file_path)
                session.save(source)
                session.complete_file(idx)

        if session and not session.is_cancelled:
            session.clear(source)
