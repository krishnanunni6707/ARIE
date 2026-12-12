import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from typing import Protocol
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

MAX_PDF_BYTES = 25 * 1024 * 1024
PDF_TIMEOUT_SECONDS = 20.0
MAX_REDIRECTS = 5


class UnsafePdfUrl(ValueError):
    pass


class PdfTooLarge(ValueError):
    pass


class InvalidPdf(ValueError):
    pass


class PdfDownloadFailed(ValueError):
    pass


class CitablePaper(Protocol):
    authors: list[str] | None
    year: int | None
    title: str | None
    doi: str | None
    venue: str | None
    url: str | None
    abstract: str | None


async def resolve_public_host(host: str) -> set[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        try:
            records = await asyncio.to_thread(
                socket.getaddrinfo, host, None, type=socket.SOCK_STREAM
            )
        except OSError as error:
            raise UnsafePdfUrl("The PDF host could not be resolved.") from error
        try:
            addresses = {
                ipaddress.ip_address(record[4][0].split("%", 1)[0])
                for record in records
            }
        except ValueError as error:
            raise UnsafePdfUrl("The PDF host resolved to an invalid IP address.") from error
    else:
        addresses = {literal}
    if not addresses or any(not address.is_global for address in addresses):
        raise UnsafePdfUrl("The PDF host resolves to a non-public IP address.")
    return addresses


async def validate_pdf_url(
    url: str,
    resolver: Callable[
        [str], Awaitable[set[ipaddress.IPv4Address | ipaddress.IPv6Address]]
    ] = resolve_public_host,
) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise UnsafePdfUrl("Only public HTTPS PDF URLs are allowed.") from error
    if (
        parsed.scheme.casefold() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
    ):
        raise UnsafePdfUrl("Only public HTTPS PDF URLs are allowed.")
    addresses = await resolver(parsed.hostname)
    if not addresses or any(not address.is_global for address in addresses):
        raise UnsafePdfUrl("The PDF host resolves to a non-public IP address.")
    return urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, parsed.query, "")
    )


async def _download_pdf(
    url: str,
    client: httpx.AsyncClient,
    resolver: Callable[
        [str], Awaitable[set[ipaddress.IPv4Address | ipaddress.IPv6Address]]
    ],
) -> bytes:
    current_url = url
    for redirect_number in range(MAX_REDIRECTS + 1):
        current_url = await validate_pdf_url(current_url, resolver)
        async with client.stream(
            "GET",
            current_url,
            follow_redirects=False,
            timeout=httpx.Timeout(PDF_TIMEOUT_SECONDS),
        ) as response:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if location is None or redirect_number == MAX_REDIRECTS:
                    raise PdfDownloadFailed("The PDF URL redirected too many times.")
                current_url = urljoin(current_url, location)
                continue
            if response.status_code != 200:
                raise PdfDownloadFailed(
                    f"The PDF host returned HTTP {response.status_code}."
                )
            content_length = response.headers.get("content-length")
            try:
                declared_length = int(content_length) if content_length else None
            except ValueError:
                declared_length = None
            if declared_length is not None and declared_length > MAX_PDF_BYTES:
                raise PdfTooLarge("The PDF exceeds the 25 MiB limit.")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_PDF_BYTES:
                    raise PdfTooLarge("The PDF exceeds the 25 MiB limit.")
            if not body.startswith(b"%PDF-"):
                raise InvalidPdf("The downloaded file is not a PDF.")
            return bytes(body)
    raise PdfDownloadFailed("The PDF URL redirected too many times.")


async def download_open_access_pdf(
    url: str,
    *,
    client: httpx.AsyncClient | None = None,
    resolver: Callable[
        [str], Awaitable[set[ipaddress.IPv4Address | ipaddress.IPv6Address]]
    ] = resolve_public_host,
) -> bytes:
    owned_client = client is None
    request_client = client or httpx.AsyncClient(
        timeout=httpx.Timeout(PDF_TIMEOUT_SECONDS),
        follow_redirects=False,
        trust_env=False,
    )
    try:
        return await asyncio.wait_for(
            _download_pdf(url, request_client, resolver),
            timeout=PDF_TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException as error:
        raise PdfDownloadFailed("The PDF download timed out.") from error
    except TimeoutError as error:
        raise PdfDownloadFailed("The PDF download timed out.") from error
    except httpx.RequestError as error:
        raise PdfDownloadFailed("The PDF host could not be reached.") from error
    finally:
        if owned_client:
            await request_client.aclose()


def _bibtex_escape(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
    }
    return "".join(replacements.get(character, character) for character in value)


def _citation_key(
    authors: list[str] | None, year: int | None, title: str | None, doi: str | None
) -> str:
    first_author = authors[0].split()[-1] if authors and authors[0].split() else "paper"
    author_part = re.sub(r"[^A-Za-z0-9]", "", first_author).lower() or "paper"
    title_part = re.sub(r"[^A-Za-z0-9]", "", title or "").lower()[:10]
    doi_part = re.sub(r"[^A-Za-z0-9]", "", doi or "").lower()[-8:]
    return f"{author_part}{year or ''}{title_part or 'work'}{doi_part}"


def build_bibtex(paper: CitablePaper) -> str:
    values = {
        "authors": paper.authors,
        "year": paper.year,
        "title": paper.title,
        "doi": paper.doi,
    }
    fields: list[tuple[str, str]] = []
    title = values["title"]
    if title:
        fields.append(("title", title))
    authors = values["authors"]
    if authors:
        fields.append(("author", " and ".join(authors)))
    if values["year"] is not None:
        fields.append(("year", str(values["year"])))
    venue = paper.venue
    if venue:
        fields.append(("howpublished", venue))
    if values["doi"]:
        fields.append(("doi", values["doi"]))
    url = paper.url
    if url:
        fields.append(("url", url))
    abstract = paper.abstract
    if abstract:
        fields.append(("abstract", abstract))
    key = _citation_key(
        authors, values["year"], title, values["doi"]
    )
    output = [f"@misc{{{key},"]
    output.extend(
        f"  {field} = {{{_bibtex_escape(value)}}},"
        for field, value in fields
    )
    if fields:
        output[-1] = output[-1].rstrip(",")
    output.append("}")
    return "\n".join(output)
