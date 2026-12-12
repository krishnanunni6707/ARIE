import html
import json
import re
from collections.abc import Iterator
from datetime import datetime
from io import BytesIO
from typing import Any, Literal
from uuid import UUID

from docx import Document as WordDocument
from docx.shared import Inches, Pt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Document, Project, ProjectDraft, SavedPaper

router = APIRouter()
EMPTY_CONTENT: dict[str, Any] = {"type": "doc", "content": [{"type": "paragraph"}]}


class DraftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: UUID
    title: str
    content: dict[str, Any]
    updated_at: datetime | None


class DraftWrite(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: dict[str, Any]

    @field_validator("title")
    @classmethod
    def title_is_not_blank(cls, value: str) -> str:
        title = value.strip()
        if not title:
            raise ValueError("A draft title is required.")
        return title

    @field_validator("content")
    @classmethod
    def content_is_bounded_json(cls, value: dict[str, Any]) -> dict[str, Any]:
        try:
            serialized = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError) as error:
            raise ValueError("Draft content must be valid JSON.") from error
        if len(serialized.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("Draft content cannot exceed 2 MiB.")
        if value.get("type") != "doc":
            raise ValueError("Draft content must be a TipTap document.")
        return value


class CitationReference(BaseModel):
    source_type: Literal["paper", "document"]
    source_id: UUID


def _citation_references(value: Any) -> Iterator[CitationReference]:
    if isinstance(value, dict):
        for mark in value.get("marks", []):
            if not isinstance(mark, dict) or mark.get("type") != "citation":
                continue
            attrs = mark.get("attrs")
            if not isinstance(attrs, dict):
                continue
            try:
                yield CitationReference(
                    source_type=attrs.get("sourceType"),
                    source_id=attrs.get("sourceId"),
                )
            except (ValueError, TypeError):
                continue
        for child in value.values():
            yield from _citation_references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _citation_references(child)


async def _resolved_references(
    session: AsyncSession, project_id: UUID, content: dict[str, Any]
) -> list[tuple[CitationReference, str]]:
    references: list[tuple[CitationReference, str]] = []
    seen: set[tuple[str, UUID]] = set()
    for reference in _citation_references(content):
        identity = (reference.source_type, reference.source_id)
        if identity in seen:
            continue
        seen.add(identity)
        if reference.source_type == "paper":
            record = await session.scalar(
                select(SavedPaper).where(
                    SavedPaper.id == reference.source_id,
                    SavedPaper.project_id == project_id,
                )
            )
            if record is None:
                continue
            author = ", ".join(record.authors or [])
            parts = [
                value
                for value in (
                    author,
                    str(record.year) if record.year is not None else None,
                    record.title,
                    record.venue,
                    f"DOI: {record.doi}" if record.doi else None,
                )
                if value
            ]
            references.append((reference, ". ".join(parts)))
        else:
            record = await session.scalar(
                select(Document).where(
                    Document.id == reference.source_id,
                    Document.project_id == project_id,
                )
            )
            if record is not None:
                references.append((reference, record.filename))
    return references


def _inline_nodes(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for child in node.get("content", []):
        if isinstance(child, dict):
            if child.get("type") == "text" or child.get("type") == "hardBreak":
                yield child
            else:
                yield from _inline_nodes(child)


def _iter_blocks(
    nodes: list[dict[str, Any]], list_style: str | None = None
) -> Iterator[tuple[str, int, dict[str, Any]]]:
    for node in nodes:
        node_type = node.get("type")
        if node_type == "heading":
            level = node.get("attrs", {}).get("level", 1)
            yield ("heading", int(level) if isinstance(level, int) else 1, node)
        elif node_type == "paragraph":
            yield (list_style or "paragraph", 0, node)
        elif node_type in {"bulletList", "orderedList"}:
            style = "bullet" if node_type == "bulletList" else "ordered"
            for item in node.get("content", []):
                if isinstance(item, dict):
                    yield from _iter_blocks(item.get("content", []), style)
        elif node_type == "listItem":
            yield from _iter_blocks(node.get("content", []), list_style)
        elif node_type == "codeBlock":
            yield ("code", 0, node)
        elif node_type == "table":
            yield ("table", 0, node)


def _append_docx_inline(paragraph: Any, node: dict[str, Any]) -> None:
    if node.get("type") == "hardBreak":
        paragraph.add_run().add_break()
        return
    text = str(node.get("text", ""))
    marks = {
        mark.get("type")
        for mark in node.get("marks", [])
        if isinstance(mark, dict)
    }
    run = paragraph.add_run(text)
    run.bold = "bold" in marks
    run.italic = "italic" in marks
    run.underline = "underline" in marks
    run.font.strike = "strike" in marks
    if "code" in marks:
        run.font.name = "Courier New"


def _build_docx(
    title: str,
    content: dict[str, Any],
    references: list[tuple[CitationReference, str]],
) -> bytes:
    document = WordDocument()
    document.core_properties.title = title
    document.sections[0].top_margin = Inches(0.75)
    document.sections[0].bottom_margin = Inches(0.75)
    for style_name in ("Normal", "Heading 1", "Heading 2", "Heading 3"):
        document.styles[style_name].font.name = "Arial"
        document.styles[style_name].font.size = Pt(11 if style_name == "Normal" else 16)

    for kind, level, block in _iter_blocks(content.get("content", [])):
        if kind == "table":
            rows = [
                row
                for row in block.get("content", [])
                if isinstance(row, dict) and row.get("type") == "tableRow"
            ]
            cell_rows = [
                [
                    cell
                    for cell in row.get("content", [])
                    if isinstance(cell, dict)
                    and cell.get("type") in {"tableCell", "tableHeader"}
                ]
                for row in rows
            ]
            width = max((len(row) for row in cell_rows), default=0)
            if width:
                table = document.add_table(rows=len(cell_rows), cols=width)
                table.style = "Table Grid"
                for row_index, cells in enumerate(cell_rows):
                    for column_index, cell in enumerate(cells):
                        paragraph = table.cell(row_index, column_index).paragraphs[0]
                        for item in _inline_nodes(cell):
                            _append_docx_inline(paragraph, item)
            continue
        style = (
            f"Heading {min(max(level, 1), 3)}"
            if kind == "heading"
            else "List Bullet"
            if kind == "bullet"
            else "List Number"
            if kind == "ordered"
            else "Normal"
        )
        paragraph = document.add_paragraph(style=style)
        if kind == "heading":
            paragraph.paragraph_format.keep_with_next = True
        for item in _inline_nodes(block):
            _append_docx_inline(paragraph, item)

    if references:
        document.add_heading("References", level=1)
        for index, (_, reference) in enumerate(references, 1):
            document.add_paragraph(f"[{index}] {reference}")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _reportlab_markup(node: dict[str, Any]) -> str:
    if node.get("type") == "hardBreak":
        return "<br/>"
    text = html.escape(str(node.get("text", ""))).replace("\n", "<br/>")
    marks = {
        mark.get("type")
        for mark in node.get("marks", [])
        if isinstance(mark, dict)
    }
    for mark, tag in (
        ("bold", "b"),
        ("italic", "i"),
        ("underline", "u"),
        ("strike", "strike"),
        ("code", "font name='Courier'"),
    ):
        if mark in marks:
            if mark == "code":
                text = f"<font name='Courier'>{text}</font>"
            else:
                text = f"<{tag}>{text}</{tag}>"
    return text


def _build_pdf(
    title: str,
    content: dict[str, Any],
    references: list[tuple[CitationReference, str]],
) -> bytes:
    styles = getSampleStyleSheet()
    styles["Normal"].fontName = "Helvetica"
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 14
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        title=title,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
    )
    story: list[Any] = []
    for kind, level, block in _iter_blocks(content.get("content", [])):
        if kind == "table":
            rows: list[list[str]] = []
            for row in block.get("content", []):
                if not isinstance(row, dict) or row.get("type") != "tableRow":
                    continue
                cells = [
                    cell
                    for cell in row.get("content", [])
                    if isinstance(cell, dict)
                ]
                rows.append(
                    [
                        "".join(_reportlab_markup(item) for item in _inline_nodes(cell))
                        for cell in cells
                    ]
                )
            if rows and max(map(len, rows)):
                table = Table(rows, repeatRows=1)
                table.setStyle(
                    TableStyle(
                        [
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    )
                )
                story.extend((table, Spacer(1, 8)))
            continue
        markup = "".join(_reportlab_markup(item) for item in _inline_nodes(block))
        if kind == "heading":
            style = styles[f"Heading{min(max(level, 1), 3)}"]
        else:
            style = styles["Code"] if kind == "code" else styles["Normal"]
        if kind in {"bullet", "ordered"}:
            prefix = "• " if kind == "bullet" else "1. "
            markup = prefix + markup
        story.extend((Paragraph(markup or " ", style), Spacer(1, 5)))
    if references:
        story.extend((Paragraph("References", styles["Heading1"]), Spacer(1, 5)))
        story.append(
            ListFlowable(
                [
                    ListItem(Paragraph(html.escape(reference), styles["Normal"]))
                    for _, reference in references
                ],
                bulletType="1",
                start="1",
            )
        )
    document.build(story)
    return output.getvalue()


@router.get("/projects/{project_id}/draft", response_model=DraftRead)
async def get_draft(
    project_id: UUID, session: AsyncSession = Depends(get_session)
) -> DraftRead:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    draft = await session.get(ProjectDraft, project_id)
    if draft is not None:
        return DraftRead.model_validate(draft)
    return DraftRead(
        project_id=project_id,
        title="Untitled paper",
        content=EMPTY_CONTENT,
        updated_at=None,
    )


@router.put("/projects/{project_id}/draft", response_model=DraftRead)
async def put_draft(
    project_id: UUID,
    request: DraftWrite,
    session: AsyncSession = Depends(get_session),
) -> ProjectDraft:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    draft = await session.get(ProjectDraft, project_id)
    if draft is None:
        draft = ProjectDraft(
            project_id=project_id,
            title=request.title,
            content=request.content,
        )
        session.add(draft)
    else:
        draft.title = request.title
        draft.content = request.content
    await session.commit()
    await session.refresh(draft)
    return draft


@router.post("/projects/{project_id}/draft/export/{file_format}")
async def export_draft(
    project_id: UUID,
    file_format: Literal["docx", "pdf"],
    session: AsyncSession = Depends(get_session),
) -> Response:
    if await session.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    draft = await session.get(ProjectDraft, project_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="No draft exists for this project.")
    references = await _resolved_references(session, project_id, draft.content)
    data = (
        _build_docx(draft.title, draft.content, references)
        if file_format == "docx"
        else _build_pdf(draft.title, draft.content, references)
    )
    content_type = (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if file_format == "docx"
        else "application/pdf"
    )
    filename = re.sub(r"[^A-Za-z0-9_-]+", "-", draft.title).strip("-_") or "draft"
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}.{file_format}"'
        },
    )
