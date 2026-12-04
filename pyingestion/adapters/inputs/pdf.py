import os
from collections.abc import Generator

from pypdf import PdfReader

from pyingestion.adapters.inputs.base import FileInputStream
from pyingestion.core.session import ExtractionSession


class PdfInputStream(FileInputStream):
    """
    PDF input stream using layout-based text extraction from pypdf.
    """

    def __init__(self, pages_per_unit: int = 1, recursive: bool = False):
        self.pages_per_unit = pages_per_unit
        self.recursive = recursive
        self.current_unit_index = 0
        self.total_units = 0

    def accepts(self, file_path: str) -> bool:
        return file_path.lower().endswith(".pdf")

    def get_page_count(self, pdf_path: str) -> int:
        """
        Returns the total number of pages in the PDF file.
        """
        reader = PdfReader(pdf_path)
        return len(reader.pages)

    def _extract_single_page(self, reader: PdfReader, page_num: int) -> str:
        if page_num < 1 or page_num > len(reader.pages):
            return ""
        page = reader.pages[page_num - 1]
        return page.extract_text(extraction_mode="layout") or ""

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
                reader = PdfReader(full_file_path)
                total_pages = len(reader.pages)
                if session:
                    session.total_pages += total_pages

                total_units = (
                    total_pages + self.pages_per_unit - 1
                ) // self.pages_per_unit
                self.total_units = total_units

                unit_pages = []
                unit_index = 1

                for page_num in range(1, total_pages + 1):
                    if session and session.is_cancelled:
                        break

                    self.current_unit_index = unit_index

                    page_text = self._extract_single_page(reader, page_num)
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
