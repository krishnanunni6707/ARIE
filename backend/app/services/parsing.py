import io
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import fitz
from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.chunking import TextSegment, normalize_pdf_lines

SECTION_NAMES = {
    "abstract",
    "introduction",
    "background",
    "related work",
    "method",
    "methods",
    "materials and methods",
    "results",
    "discussion",
    "conclusion",
    "acknowledgments",
    "acknowledgements",
    "references",
    "appendix",
}


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    segments: list[TextSegment]
    page_count: int | None


@dataclass(frozen=True, slots=True)
class PDFLine:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


def _section_heading(text: str) -> str | None:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized or len(normalized) > 120:
        return None
    numbered = re.match(r"^\d+(?:\.\d+)*\.?\s+(.+)$", normalized)
    candidate = numbered.group(1).strip() if numbered else normalized
    if candidate.casefold().rstrip(":") in SECTION_NAMES:
        return candidate.rstrip(":").strip().title()
    if numbered and not re.search(r"[.!?]$", candidate):
        return candidate.rstrip(":").strip()
    letters = [character for character in candidate if character.isalpha()]
    if (
        len(letters) >= 3
        and candidate.upper() == candidate
        and not re.search(r"[.!?]$", candidate)
    ):
        return candidate.title()
    return None


def _pdf_page_lines(page: fitz.Page) -> list[PDFLine]:
    result: list[PDFLine] = []
    for block in page.get_text("dict", sort=False)["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", []))
            if text.strip():
                x0, y0, x1, y1 = line["bbox"]
                result.append(PDFLine(text.strip(), x0, y0, x1, y1))
    return result


def _repeated_margin_lines(
    pages: list[list[PDFLine]], page_height: float
) -> set[str]:
    occurrences: Counter[str] = Counter()
    for page in pages:
        occurrences.update(
            {
                re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.text).casefold()).strip()
                for line in page
                if (line.y1 <= page_height * 0.08 or line.y0 >= page_height * 0.92)
                and len(line.text.strip()) > 1
            }
        )
    threshold = max(2, math.ceil(len(pages) * 0.5))
    return {text for text, count in occurrences.items() if count >= threshold}


def _column_order(lines: list[PDFLine], page_width: float) -> list[PDFLine]:
    ordered = sorted(lines, key=lambda line: (line.y0, line.x0))
    spanning = [
        line for line in ordered if line.x1 - line.x0 >= page_width * 0.72
    ]

    def order_band(band: list[PDFLine]) -> list[PDFLine]:
        left = [line for line in band if line.x0 < page_width * 0.5]
        right = [line for line in band if line.x0 >= page_width * 0.5]
        if left and right:
            return sorted(left, key=lambda line: (line.y0, line.x0)) + sorted(
                right, key=lambda line: (line.y0, line.x0)
            )
        return sorted(band, key=lambda line: (line.y0, line.x0))

    result: list[PDFLine] = []
    previous_y = float("-inf")
    for line in spanning:
        band = [
            candidate
            for candidate in ordered
            if previous_y < candidate.y0 < line.y0 and candidate not in spanning
        ]
        result.extend(order_band(band))
        result.append(line)
        previous_y = line.y0
    result.extend(
        order_band(
            [
                candidate
                for candidate in ordered
                if candidate.y0 >= previous_y and candidate not in spanning
            ]
        )
    )
    return result


def parse_pdf(path: Path) -> ParsedDocument:
    try:
        document = fitz.open(path, filetype="pdf")
    except (fitz.FileDataError, OSError) as error:
        raise ValueError("The PDF could not be opened.") from error
    with document:
        pages = [_pdf_page_lines(page) for page in document]
        if not any(line.text.strip() for page in pages for line in page):
            raise ValueError(
                "This PDF has no extractable text layer. Scanned PDFs are "
                "unsupported because OCR is not available."
            )

        page_height = document[0].rect.height if len(document) else 0
        repeated = _repeated_margin_lines(pages, page_height)
        segments: list[TextSegment] = []
        section = "General"
        for page_number, (page, lines) in enumerate(zip(document, pages), start=1):
            visible = [
                line
                for line in lines
                if re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.text.casefold())).strip()
                not in repeated
            ]
            pending_lines: list[str] = []
            pending_section = section

            def flush_page_lines() -> None:
                if pending_lines:
                    segments.append(
                        TextSegment(
                            normalize_pdf_lines(pending_lines),
                            pending_section,
                            page_number,
                        )
                    )

            for line in _column_order(visible, page.rect.width):
                heading = _section_heading(line.text)
                if heading:
                    flush_page_lines()
                    pending_lines.clear()
                    section = heading
                    pending_section = section
                pending_lines.append(line.text)
            flush_page_lines()
        return ParsedDocument(segments, len(document))


def _iter_docx_content(document: DocxDocument) -> Iterable[Paragraph | Table]:
    return document.iter_inner_content()


def parse_docx(path: Path) -> ParsedDocument:
    document = DocxDocument(path)
    segments: list[TextSegment] = []
    section = "General"
    for item in _iter_docx_content(document):
        if isinstance(item, Paragraph):
            text = item.text.strip()
            if not text:
                continue
            style = item.style.name.casefold() if item.style else ""
            if style.startswith("heading"):
                section = text[:200]
            segments.append(TextSegment(text, section))
        elif isinstance(item, Table):
            for row in item.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    segments.append(TextSegment(" | ".join(cells), section))
    return ParsedDocument(segments, None)


def parse_txt(path: Path) -> ParsedDocument:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise ValueError("The TXT file must contain valid UTF-8 text.") from error
    section = "General"
    segments: list[TextSegment] = []
    for line in text.splitlines():
        value = line.strip()
        if not value:
            continue
        heading = _section_heading(value)
        if heading:
            section = heading
        segments.append(TextSegment(value, section))
    return ParsedDocument(segments, None)


def parse_document(path: Path, filename: str) -> ParsedDocument:
    extension = Path(filename).suffix.casefold()
    if extension == ".pdf":
        return parse_pdf(path)
    if extension == ".docx":
        return parse_docx(path)
    if extension == ".txt":
        return parse_txt(path)
    raise ValueError("Unsupported document extension.")


def validate_docx_archive(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = archive.infolist()
            names = {item.filename for item in files}
            total_size = sum(item.file_size for item in files)
            return (
                "[Content_Types].xml" in names
                and "word/document.xml" in names
                and len(files) <= 1000
                and total_size <= 100 * 1024 * 1024
            )
    except (OSError, zipfile.BadZipFile):
        return False


def validate_pdf(data: bytes) -> bool:
    try:
        document = fitz.open(stream=data, filetype="pdf")
        document.close()
        return True
    except (fitz.FileDataError, OSError):
        return False
