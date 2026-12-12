import asyncio
import json
import ipaddress
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from defusedxml.common import EntitiesForbidden

from app.models import Base, SavedPaper
from app.api.papers import citation_edges
from app.services.scholar import arxiv, openalex, semantic_scholar
from app.services.scholar.discovery import (
    ProviderStatus,
    _run_provider,
    deduplicate_papers,
    search_papers,
)
from app.services.scholar.http import RATE_LIMITERS, ProviderRateLimiter, request
from app.services.scholar.models import Paper, PaperSearchFilters
from app.services.scholar.papers import (
    InvalidPdf,
    PdfTooLarge,
    UnsafePdfUrl,
    build_bibtex,
    download_open_access_pdf,
    validate_pdf_url,
)

FIXTURES = Path(__file__).parent / "fixtures" / "scholar"


def _fixture(name: str) -> dict[str, object]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_openalex_fixture_normalizes_abstract_and_references() -> None:
    paper = openalex.normalize_work(_fixture("openalex.json"))

    assert paper.title == "Retrieval augmented generation"
    assert paper.doi == "10.5555/arie.2026.1"
    assert paper.abstract == "retrieval augmented generation methods"
    assert paper.referenced_ids == ["https://openalex.org/W987654321"]
    assert paper.oa_pdf_url == "https://example.org/paper.pdf"


def test_openalex_abstract_reconstruction_uses_word_positions() -> None:
    assert openalex.reconstruct_abstract(
        {"last": [3], "first": [0], "middle": [1, 2]}
    ) == "first middle middle last"
    assert openalex.reconstruct_abstract(None) is None


def test_arxiv_fixture_normalizes_atom_entry_safely() -> None:
    entry_xml = _fixture("arxiv.json")["entry_xml"]
    entry = arxiv.ElementTree.fromstring(entry_xml)
    paper = arxiv.normalize_entry(entry)

    assert paper.external_id == "2601.01234"
    assert paper.doi == "10.5555/arie.2026.2"
    assert paper.year == 2026
    assert paper.oa_pdf_url == "https://arxiv.org/pdf/2601.01234v2"
    assert paper.referenced_ids is None


def test_arxiv_rejects_entity_expansion() -> None:
    malicious_xml = (
        "<!DOCTYPE x [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]>"
        "<entry xmlns='http://www.w3.org/2005/Atom'>&xxe;</entry>"
    )
    with pytest.raises(EntitiesForbidden):
        arxiv.ElementTree.fromstring(malicious_xml)


def test_semantic_scholar_fixture_normalizes_fields() -> None:
    paper = semantic_scholar.normalize_paper(_fixture("semantic_scholar.json"))

    assert paper.external_id == "s2-paper-123"
    assert paper.authors == ["Ada Researcher"]
    assert paper.citation_count == 7
    assert paper.referenced_ids == ["s2-paper-456"]


def test_dedup_merges_by_doi_then_normalized_title_and_year() -> None:
    papers = [
        Paper(
            source="openalex",
            doi="10.5555/example",
            title="A Retrieval Paper",
            year=2025,
            referenced_ids=["W1"],
        ),
        Paper(
            source="semantic_scholar",
            doi="https://doi.org/10.5555/example",
            title="A Retrieval Paper",
            year=2025,
            abstract="An abstract",
        ),
        Paper(
            source="arxiv",
            title="A retrieval paper!",
            year=2025,
            authors=["Ada"],
        ),
    ]

    merged = deduplicate_papers(papers)

    assert len(merged) == 1
    assert merged[0].source == "openalex"
    assert merged[0].abstract == "An abstract"
    assert merged[0].authors == ["Ada"]
    assert merged[0].referenced_ids == ["W1"]


def test_rate_limiter_enforces_interval() -> None:
    now = [0.0]
    delays: list[float] = []

    async def sleep(delay: float) -> None:
        delays.append(delay)
        now[0] += delay

    limiter = ProviderRateLimiter(
        3.0, clock=lambda: now[0], sleep=sleep
    )

    async def acquire_twice() -> None:
        await limiter.acquire()
        await limiter.acquire()

    asyncio.run(acquire_twice())
    assert delays == [3.0]


def test_request_retries_429_and_5xx_with_exponential_backoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statuses = [429, 503, 200]
    delays: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        status = statuses.pop(0)
        return httpx.Response(status, request=request, json={"ok": True})

    async def no_wait(attempt: int) -> None:
        delays.append(attempt)

    monkeypatch.setattr("app.services.scholar.http._backoff", no_wait)
    monkeypatch.setitem(RATE_LIMITERS, "openalex", ProviderRateLimiter(0))

    async def fetch() -> httpx.Response:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await request(
                "openalex", "GET", "https://example.org", client=client
            )

    response = asyncio.run(fetch())

    assert response.status_code == 200
    assert delays == [0, 1]


def test_search_cache_hit_and_partial_provider_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'scholar.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    paper = Paper(source="arxiv", title="A paper", year=2025)
    calls = {"arxiv": 0, "semantic_scholar": 0}

    async def arxiv_search(query: str, filters: PaperSearchFilters) -> list[Paper]:
        calls["arxiv"] += 1
        return [paper]

    async def failed_search(query: str, filters: PaperSearchFilters) -> list[Paper]:
        calls["semantic_scholar"] += 1
        raise RuntimeError("offline")

    monkeypatch.setattr(
        "app.services.scholar.discovery.PROVIDER_SEARCHERS",
        {"arxiv": arxiv_search, "semantic_scholar": failed_search},
    )
    monkeypatch.setattr(
        "app.services.scholar.discovery.get_settings",
        lambda: SimpleNamespace(
            openalex_api_key=None,
            scholar_rerank_enabled=False,
            hf_home=tmp_path,
        ),
    )

    async def run() -> tuple[list[ProviderStatus], bool, int, int]:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with factory() as session:
            first = await search_papers(
                "retrieval augmented generation",
                PaperSearchFilters(),
                ("openalex", "arxiv", "semantic_scholar"),
                session,
            )
        async with factory() as session:
            second = await search_papers(
                "retrieval augmented generation",
                PaperSearchFilters(),
                ("openalex", "arxiv", "semantic_scholar"),
                session,
            )
        await engine.dispose()
        return (first.providers, second.cache_hit, calls["arxiv"], calls["semantic_scholar"])

    statuses, cache_hit, arxiv_calls, semantic_calls = asyncio.run(run())
    assert [status.status for status in statuses] == ["skipped", "ok", "failed"]
    assert "OPENALEX_API_KEY" in (statuses[0].message or "")
    assert cache_hit is True
    assert arxiv_calls == 1
    assert semantic_calls == 1


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/paper.pdf",
        "https://10.10.0.1/paper.pdf",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/paper.pdf",
        "https://[fe80::1]/paper.pdf",
    ],
)
def test_non_public_pdf_hosts_are_rejected(url: str) -> None:
    with pytest.raises(UnsafePdfUrl):
        asyncio.run(validate_pdf_url(url))


def test_redirect_to_localhost_is_rejected_before_second_request() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302,
            request=request,
            headers={"location": "https://localhost/admin"},
        )

    async def resolver(host: str) -> set[ipaddress.IPv4Address]:
        if host == "localhost":
            return {ipaddress.ip_address("127.0.0.1")}
        return {ipaddress.ip_address("93.184.216.34")}

    async def download() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await download_open_access_pdf(
                "https://papers.example/paper.pdf",
                client=client,
                resolver=resolver,
            )

    with pytest.raises(UnsafePdfUrl):
        asyncio.run(download())
    assert len(requests) == 1


def test_pdf_download_rejects_non_pdf_and_oversize() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/large.pdf":
            return httpx.Response(
                200,
                request=request,
                headers={"content-length": str(25 * 1024 * 1024 + 1)},
            )
        return httpx.Response(200, request=request, content=b"not a pdf")

    async def resolver(host: str) -> set[ipaddress.IPv4Address]:
        return {ipaddress.ip_address("93.184.216.34")}

    async def download(path: str) -> bytes:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await download_open_access_pdf(
                f"https://papers.example/{path}",
                client=client,
                resolver=resolver,
            )

    with pytest.raises(InvalidPdf):
        asyncio.run(download("not-pdf"))
    with pytest.raises(PdfTooLarge):
        asyncio.run(download("large.pdf"))


def test_bibtex_is_deterministic_and_escapes_special_characters() -> None:
    paper = Paper(
        source="openalex",
        title="RAG & retrieval: a 100% review",
        authors=["Ada Researcher"],
        year=2026,
        doi="10.5555/example",
    )

    bibtex = build_bibtex(paper)

    assert bibtex == build_bibtex(paper)
    assert bibtex.startswith("@misc{researcher2026ragretriev5example,")
    assert r"RAG \& retrieval: a 100\% review" in bibtex
    assert "doi = {10.5555/example}" in bibtex


def test_citation_graph_only_links_saved_reference_ids() -> None:
    project_id = uuid4()
    cited_id = uuid4()
    citing_id = uuid4()
    saved_cited = SavedPaper(
        id=cited_id,
        project_id=project_id,
        source="openalex",
        external_id="https://openalex.org/W1",
        doi="10.5555/cited",
        doi_key="10.5555/cited",
        title_year_key=None,
        title="Cited",
    )
    saved_citing = SavedPaper(
        id=citing_id,
        project_id=project_id,
        source="openalex",
        external_id="https://openalex.org/W2",
        doi_key=None,
        title_year_key=None,
        title="Citing",
        referenced_ids=["https://openalex.org/W1", "W999"],
    )

    edges = citation_edges([saved_cited, saved_citing])

    assert [(edge.source, edge.target) for edge in edges] == [(citing_id, cited_id)]


def test_missing_openalex_key_is_reported_as_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.scholar.discovery.get_settings",
        lambda: SimpleNamespace(
            openalex_api_key=None,
            scholar_rerank_enabled=False,
            hf_home=Path("."),
        ),
    )

    status, results = asyncio.run(
        _run_provider("openalex", "retrieval augmented generation", PaperSearchFilters())
    )

    assert status.status == "skipped"
    assert "OPENALEX_API_KEY" in (status.message or "")
    assert results == []
