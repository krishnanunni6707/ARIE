import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urlsplit


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"br", "p", "div", "li"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"p", "div", "li"}:
            self.parts.append(" ")


def clean_provider_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    cleaned = " ".join("".join(parser.parts).split())
    return cleaned or None


def normalize_doi(value: str | None) -> str | None:
    cleaned = clean_provider_text(value)
    if cleaned is None:
        return None
    lowered = cleaned.casefold().strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if lowered.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    return cleaned.strip().rstrip(".,;")


def normalize_title(value: str | None) -> str | None:
    cleaned = clean_provider_text(value)
    if cleaned is None:
        return None
    normalized = unicodedata.normalize("NFKC", cleaned).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", normalized).split()) or None


def clean_provider_url(value: object, *, https_only: bool = False) -> str | None:
    cleaned = clean_provider_text(value)
    if cleaned is None:
        return None
    try:
        parsed = urlsplit(cleaned)
        port = parsed.port
    except ValueError:
        return None
    allowed_schemes = {"https"} if https_only else {"http", "https"}
    if (
        parsed.scheme.casefold() not in allowed_schemes
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or port is not None and not 1 <= port <= 65535
    ):
        return None
    return cleaned
