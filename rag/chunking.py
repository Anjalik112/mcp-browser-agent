"""Text loading and chunking for the RAG MCP server."""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

SUPPORTED_SUFFIXES = {".txt", ".md", ".pdf"}


def load_text(path: Path) -> str:
    """Return the plain text of a .txt, .md or .pdf file."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    return path.read_text(encoding="utf-8-sig", errors="ignore")


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    """Split text into overlapping chunks, preferring paragraph and sentence breaks.

    chunk_size and overlap are in characters. Overlap keeps context that
    spans a chunk boundary retrievable from either side.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size")

    text = " ".join(text.split())  # normalise whitespace
    if not text:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Prefer to cut at a sentence end inside the last 30% of the window.
            window = text[start:end]
            cut = max(window.rfind(". "), window.rfind("? "), window.rfind("! "))
            if cut > chunk_size * 0.7:
                end = start + cut + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = end - overlap
    return chunks


MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
# PDFs have no markdown, so their headings are recognised by numbering: "3. Counselling service"
NUMBERED_HEADING = re.compile(r"^(\d{1,2})\.\s+([A-Z][^.!?:]{2,60})$")
SECTION_SEPARATOR = " › "


def split_sections(text: str, numbered_headings: bool = False) -> list[tuple[str, str]]:
    """Split text into (section, body) pairs at its headings.

    The section is the heading path below the document title, e.g. "Leave policy › Sick leave".
    Text before the first heading belongs to the title (or to "" if there is none).
    """
    sections: list[tuple[str, str]] = []
    stack: list[tuple[int, str]] = []  # (level, heading)
    body: list[str] = []

    def current() -> str:
        below_title = [h for level, h in stack if level > 1]
        return SECTION_SEPARATOR.join(below_title) if below_title else (stack[0][1] if stack else "")

    def flush() -> None:
        joined = "\n".join(body).strip()
        if joined:
            sections.append((current(), joined))
        body.clear()

    for line in text.splitlines():
        stripped = line.strip()
        md = MD_HEADING.match(stripped)
        numbered = NUMBERED_HEADING.match(stripped) if numbered_headings and not md else None
        if md or numbered:
            flush()
            level, heading = (len(md.group(1)), md.group(2)) if md else (2, numbered.group(2))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, heading.strip()))
        else:
            body.append(line)
    flush()
    return sections


def chunk_document(text: str, chunk_size: int = 800, overlap: int = 120,
                   numbered_headings: bool = False) -> list[dict[str, str]]:
    """Chunk each section separately, so no chunk mixes two sections and every chunk knows
    its heading (used for citations like "company_handbook.md › Leave policy")."""
    return [
        {"text": chunk, "section": section}
        for section, body in split_sections(text, numbered_headings)
        for chunk in chunk_text(body, chunk_size, overlap)
    ]
