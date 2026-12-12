import re
from dataclasses import dataclass
from typing import Protocol


class Tokenizer(Protocol):
    def __call__(
        self,
        text: str,
        *,
        add_special_tokens: bool,
        return_offsets_mapping: bool,
    ) -> dict[str, list]:
        ...

    def decode(self, token_ids: list[int], *, skip_special_tokens: bool) -> str:
        ...


@dataclass(frozen=True, slots=True)
class TextSegment:
    text: str
    section: str = "General"
    page: int | None = None


@dataclass(frozen=True, slots=True)
class ChunkData:
    chunk_index: int
    section: str
    page_start: int | None
    page_end: int | None
    text: str
    token_count: int


def _chunks_for_section(
    segments: list[TextSegment],
    tokenizer: Tokenizer,
    chunk_size: int,
    overlap: int,
) -> list[ChunkData]:
    text_parts: list[str] = []
    ranges: list[tuple[int, int, int | None]] = []
    position = 0
    for segment in segments:
        value = segment.text.strip()
        if not value:
            continue
        if text_parts:
            text_parts.append("\n\n")
            position += 2
        start = position
        text_parts.append(value)
        position += len(value)
        ranges.append((start, position, segment.page))

    full_text = "".join(text_parts)
    if not full_text:
        return []

    encoded = tokenizer(
        full_text, add_special_tokens=False, return_offsets_mapping=True
    )
    token_ids = encoded["input_ids"]
    offsets = encoded["offset_mapping"]
    if not token_ids:
        return []

    chunks: list[ChunkData] = []
    start = 0
    while start < len(token_ids):
        end = min(start + chunk_size, len(token_ids))
        char_start = offsets[start][0]
        char_end = offsets[end - 1][1]
        pages = [
            page
            for segment_start, segment_end, page in ranges
            if page is not None
            and segment_start < char_end
            and segment_end > char_start
        ]
        chunk_text = tokenizer.decode(
            token_ids[start:end], skip_special_tokens=True
        ).strip()
        if chunk_text:
            chunks.append(
                ChunkData(
                    chunk_index=len(chunks),
                    section=segments[0].section,
                    page_start=min(pages) if pages else None,
                    page_end=max(pages) if pages else None,
                    text=chunk_text,
                    token_count=end - start,
                )
            )
        if end == len(token_ids):
            break
        start = end - overlap

    return chunks


def chunk_segments(
    segments: list[TextSegment],
    tokenizer: Tokenizer,
    chunk_size: int = 380,
    overlap: int = 60,
    max_tokens: int = 512,
) -> list[ChunkData]:
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk size and overlap must be positive and overlap smaller.")
    if max_tokens <= 0 or chunk_size > max_tokens - 2:
        raise ValueError("Chunk size must leave room for tokenizer special tokens.")

    grouped: list[list[TextSegment]] = []
    for segment in segments:
        if not segment.text.strip():
            continue
        if not grouped or grouped[-1][0].section != segment.section:
            grouped.append([segment])
        else:
            grouped[-1].append(segment)

    chunks: list[ChunkData] = []
    for section_segments in grouped:
        section_chunks = _chunks_for_section(
            section_segments, tokenizer, chunk_size, overlap
        )
        section_offset = len(chunks)
        chunks.extend(
            ChunkData(
                chunk_index=section_offset + index,
                section=chunk.section,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text=chunk.text,
                token_count=chunk.token_count,
            )
            for index, chunk in enumerate(section_chunks)
        )
    return chunks


def normalize_pdf_lines(lines: list[str]) -> str:
    text = "\n".join(line.strip() for line in lines if line.strip())
    text = re.sub(r"(?<=[A-Za-z])-\s*\n\s*(?=[a-z])", "", text)
    return re.sub(r"(?<!\n)\n(?!\n)", " ", text).strip()
