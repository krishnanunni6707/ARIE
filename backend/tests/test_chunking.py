import re

import pytest

from app.services.chunking import TextSegment, chunk_segments


class WordTokenizer:
    def __init__(self) -> None:
        self.tokens: list[str] = []

    def __call__(
        self,
        text: str,
        *,
        add_special_tokens: bool,
        return_offsets_mapping: bool,
    ) -> dict[str, list]:
        matches = list(re.finditer(r"\S+", text))
        self.tokens = [match.group() for match in matches]
        return {
            "input_ids": list(range(len(matches))),
            "offset_mapping": [match.span() for match in matches],
        }

    def decode(self, token_ids: list[int], *, skip_special_tokens: bool) -> str:
        return " ".join(self.tokens[token_id] for token_id in token_ids)


def test_chunk_size_overlap_and_page_ranges() -> None:
    tokenizer = WordTokenizer()
    chunks = chunk_segments(
        [
            TextSegment(" ".join(f"word{i}" for i in range(300)), "Method", 1),
            TextSegment(" ".join(f"word{i}" for i in range(300, 900)), "Method", 2),
        ],
        tokenizer,
    )

    assert len(chunks) == 3
    assert all(chunk.token_count <= 512 for chunk in chunks)
    assert len(chunks[0].text.split()) == 380
    assert chunks[0].text.split()[-60:] == chunks[1].text.split()[:60]
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)
    assert (chunks[1].page_start, chunks[1].page_end) == (2, 2)


def test_chunker_does_not_mix_sections_and_keeps_null_pages() -> None:
    chunks = chunk_segments(
        [
            TextSegment("first section words", "Introduction"),
            TextSegment("second section words", "Results"),
        ],
        WordTokenizer(),
    )

    assert [chunk.section for chunk in chunks] == ["Introduction", "Results"]
    assert all(chunk.page_start is None and chunk.page_end is None for chunk in chunks)


def test_chunk_indices_are_unique_across_multi_chunk_sections() -> None:
    chunks = chunk_segments(
        [
            TextSegment(" ".join(f"intro{i}" for i in range(7)), "Introduction"),
            TextSegment(" ".join(f"result{i}" for i in range(7)), "Results"),
        ],
        WordTokenizer(),
        chunk_size=4,
        overlap=1,
        max_tokens=8,
    )

    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2, 3]


def test_chunker_rejects_configuration_over_model_limit() -> None:
    with pytest.raises(ValueError, match="special tokens"):
        chunk_segments([], WordTokenizer(), chunk_size=511, max_tokens=512)
