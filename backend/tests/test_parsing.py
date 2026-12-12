from pathlib import Path

import fitz
import pytest
from docx import Document as WordDocument

from app.services.chunking import normalize_pdf_lines
from app.services.parsing import parse_docx, parse_pdf, parse_txt


def test_two_column_pdf_is_read_column_by_column(tmp_path: Path) -> None:
    path = tmp_path / "two-column.pdf"
    document = fitz.open()
    page = document.new_page(width=600, height=800)
    page.insert_text((72, 72), "INTRODUCTION")
    page.insert_text((72, 120), "LEFT COLUMN START")
    page.insert_text((72, 145), "LEFT COLUMN END")
    page.insert_text((320, 120), "RIGHT COLUMN START")
    page.insert_text((320, 145), "RIGHT COLUMN END")
    document.save(path)
    document.close()

    parsed = parse_pdf(path)
    text = " ".join(segment.text for segment in parsed.segments)

    assert parsed.page_count == 1
    assert text.index("LEFT COLUMN START") < text.index("LEFT COLUMN END")
    assert text.index("LEFT COLUMN END") < text.index("RIGHT COLUMN START")
    assert all(segment.page == 1 for segment in parsed.segments)


def test_pdf_without_text_layer_has_clear_failure(tmp_path: Path) -> None:
    path = tmp_path / "blank.pdf"
    document = fitz.open()
    document.new_page()
    document.save(path)
    document.close()

    with pytest.raises(ValueError, match="no extractable text layer"):
        parse_pdf(path)


def test_pdf_hyphenated_line_break_is_rejoined() -> None:
    assert normalize_pdf_lines(["inter-", "national"]) == "international"


def test_docx_heading_styles_define_sections_and_keep_pages_null(
    tmp_path: Path,
) -> None:
    path = tmp_path / "research.docx"
    document = WordDocument()
    document.add_heading("Methods", level=1)
    document.add_paragraph("The experiment used a controlled setup.")
    document.save(path)

    parsed = parse_docx(path)

    assert parsed.page_count is None
    assert [segment.section for segment in parsed.segments] == ["Methods", "Methods"]
    assert all(segment.page is None for segment in parsed.segments)


def test_txt_parser_keeps_page_numbers_null(tmp_path: Path) -> None:
    path = tmp_path / "research.txt"
    path.write_text("Introduction\nPlain text content.", encoding="utf-8")

    parsed = parse_txt(path)

    assert parsed.page_count is None
    assert all(segment.page is None for segment in parsed.segments)
