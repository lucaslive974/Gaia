import os
from enum import Enum

from pyingestion.core.ports import InputStream


class InputStreamType(Enum):
    PDF = "pdf"
    DOCX = "docx"
    OCR = "ocr"


class InputStreamFactory:
    @staticmethod
    def _create_pdf_parser(
        pages_per_unit: int = 1, recursive: bool = False
    ) -> InputStream[str, str]:
        from pyingestion.adapters.inputs.pdf import PdfInputStream

        return PdfInputStream(pages_per_unit=pages_per_unit, recursive=recursive)

    @staticmethod
    def _create_docx_parser(
        pages_per_unit: int = 1, recursive: bool = False
    ) -> InputStream[str, str]:
        from pyingestion.adapters.inputs.docx import DocxInputStream

        return DocxInputStream(pages_per_unit=pages_per_unit, recursive=recursive)

    @staticmethod
    def _create_ocr_parser(
        pages_per_unit: int = 1, recursive: bool = False
    ) -> InputStream[str, str]:
        from pyingestion.adapters.inputs.ocr import OcrInputStream

        return OcrInputStream(pages_per_unit=pages_per_unit, recursive=recursive)

    _CREATORS = {
        "pdf": _create_pdf_parser,
        "docx": _create_docx_parser,
        "ocr": _create_ocr_parser,
    }

    @staticmethod
    def create(
        parser_type: str | InputStreamType,
        pages_per_unit: int = 1,
        recursive: bool = False,
    ) -> InputStream[str, str]:
        """
        Lazily creates and returns an InputStream instance corresponding to the type.
        """
        pt = (
            parser_type.value
            if isinstance(parser_type, InputStreamType)
            else parser_type
        )
        creator = InputStreamFactory._CREATORS.get(pt)
        if not creator:
            raise ValueError(f"Unknown parser type: {pt}")
        return creator(pages_per_unit=pages_per_unit, recursive=recursive)

    @staticmethod
    def from_file_path(
        file_path: str,
        pages_per_unit: int = 1,
        recursive: bool = False,
    ) -> InputStream[str, str]:
        """
        Detects the correct InputStream parser based on the file extension.
        """
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".docx":
            return InputStreamFactory.create("docx", pages_per_unit, recursive)
        elif ext in (".png", ".jpg", ".jpeg", ".tiff", ".bmp"):
            return InputStreamFactory.create("ocr", pages_per_unit, recursive)
        else:
            return InputStreamFactory.create("pdf", pages_per_unit, recursive)
