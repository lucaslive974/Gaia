import os
from collections.abc import Generator

from pyingestion.adapters.inputs.base import FileInputStream
from pyingestion.core.session import ExtractionSession


class OcrInputStream(FileInputStream):
    """
    OCR input stream using pytesseract for text extraction from images and PDFs.
    """

    def __init__(self, pages_per_unit: int = 1, recursive: bool = False):
        self.pages_per_unit = pages_per_unit
        self.recursive = recursive
        self.current_unit_index = 0
        self.total_units = 0

    def accepts(self, file_path: str) -> bool:
        ext = os.path.splitext(file_path)[1].lower()
        return ext in (".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".bmp")

    def _check_tesseract(self):
        import shutil

        if not shutil.which("tesseract"):
            raise RuntimeError(
                "Tesseract OCR is not installed or not in system PATH. "
                + "Please install tesseract-ocr to use the OCR parser."
            )

    def _check_poppler(self):
        import shutil

        if not shutil.which("pdftoppm") or not shutil.which("pdfinfo"):
            raise RuntimeError(
                "Poppler (pdftoppm/pdfinfo) is not installed or not in system PATH. "
                + "Please install poppler-utils to parse PDF files using the OCR parser."
            )

    def get_page_count(self, file_path: str) -> int:
        """
        Returns the number of pages in the PDF file, or 1 for images.
        """
        if file_path.lower().endswith(".pdf"):
            self._check_poppler()
            import pdf2image

            try:
                info = pdf2image.pdfinfo_from_path(file_path)
                return info["Pages"]
            except Exception as e:
                raise RuntimeError(f"Error reading PDF info: {e}")
        return 1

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
                is_pdf = full_file_path.lower().endswith(".pdf")
                if is_pdf:
                    self._check_poppler()
                    self._check_tesseract()
                    import pdf2image
                    import pytesseract  # pyright: ignore[reportMissingTypeStubs]

                    total_pages = self.get_page_count(full_file_path)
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

                        try:
                            images = pdf2image.convert_from_path(
                                full_file_path,
                                first_page=page_num,
                                last_page=page_num,
                                dpi=150,
                            )
                            if not images:
                                raise ValueError(f"Failed to convert page {page_num}")
                            page_text = pytesseract.image_to_string(images[0])
                        except Exception as e:
                            page_text = ""
                            if session:
                                session.error(
                                    f"Error running OCR on PDF page {page_num}: {e}"
                                )
                            else:
                                raise e

                        unit_pages.append(page_text)

                        if len(unit_pages) == self.pages_per_unit:
                            yield "\n".join(unit_pages)
                            unit_pages = []
                            unit_index += 1

                    if unit_pages and not (session and session.is_cancelled):
                        self.current_unit_index = unit_index
                        yield "\n".join(unit_pages)

                else:
                    self._check_tesseract()
                    import pytesseract  # pyright: ignore[reportMissingTypeStubs]
                    from PIL import Image

                    if session:
                        session.total_pages += 1

                    self.total_units = 1
                    self.current_unit_index = 1

                    text = ""
                    try:
                        with Image.open(full_file_path) as img:
                            text = pytesseract.image_to_string(img)
                    except Exception as e:
                        if session:
                            session.error(f"Error running OCR on image file: {e}")
                        else:
                            raise e

                    yield str(text)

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
