"""Deterministic text extraction from uploaded files.

This exists to turn an owner's existing price list into a *draft* document.
It is deliberately NOT an LLM pass: a model asked to "clean up" a price list
is exactly where an invented number would enter, and the whole safety design
of the portal is that extraction never invents, the owner reviews, and only
publishing reaches the index.

Honest limits, stated here so the UI can state them too:

- **Arabic PDFs frequently extract reversed or with disconnected glyphs.**
  pypdf reads what the file's font tables say; many Arabic PDFs were produced
  by tools that wrote the glyphs in visual order or without proper shaping
  tables. The text that comes out is what the owner sees in the draft, so a
  broken extraction is visible before it can matter.
- **Images are not supported in v1.** Reading them needs OCR with Arabic
  language data installed on the server; the portal says so and points the
  owner at WhatsApp instead of pretending.
"""

import io
import logging
import zipfile
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)

TEXT_SUFFIXES = (".txt", ".md", ".csv")
SPREADSHEET_SUFFIXES = (".xlsx",)
WORD_SUFFIXES = (".docx",)
PDF_SUFFIXES = (".pdf",)
SUPPORTED_SUFFIXES = TEXT_SUFFIXES + SPREADSHEET_SUFFIXES + WORD_SUFFIXES + PDF_SUFFIXES


class ExtractionError(Exception):
    """A file could not be read as text, with a reason worth showing."""


class UnsupportedFileType(ExtractionError):
    """The file's type is not one extraction handles (e.g. an image)."""


def _extract_text(data: bytes) -> str:
    """Plain text, decoded as UTF-8.

    A legacy-codepage fallback was tried and removed: cp1256 is a full
    single-byte codepage, so every byte sequence decodes "successfully", and
    most high bytes map to Arabic letters — random binary noise scores 50%
    "Arabic" and no letter-frequency heuristic separates it from a real
    price list. Reinterpreting garbage as confident mojibake and putting it
    in front of the owner as a draft is worse than refusing, so this matches
    the CLI import's behaviour instead: not UTF-8 is a named error asking
    for the file to be re-saved.

    Args:
        data: Raw file bytes.

    Returns:
        The decoded text.

    Raises:
        ExtractionError: If the bytes are not UTF-8 text.
    """
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ExtractionError(
            "not UTF-8 text; re-save the file as UTF-8 and upload again"
        ) from exc


def _extract_xlsx(data: bytes) -> str:
    """Spreadsheet: every sheet as a heading plus tab-separated rows.

    openpyxl in read-only mode is enough — formatting and formulas are
    meaningless to a knowledge base, and skipping them keeps a large workbook
    from being materialised in memory.

    Args:
        data: Raw .xlsx bytes.

    Returns:
        The workbook's text content.

    Raises:
        ExtractionError: If the bytes are not a readable workbook.
    """
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractionError(f"unreadable workbook: {type(exc).__name__}") from exc
    try:
        parts: list[str] = []
        for sheet in workbook.worksheets:
            if parts:
                parts.append("")
            parts.append(f"# {sheet.title}")
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if c is None else str(c) for c in row]
                # Trailing empties are sheet furniture, not content.
                while cells and not cells[-1].strip():
                    cells.pop()
                if cells:
                    parts.append("\t".join(cells))
        return "\n".join(parts)
    finally:
        workbook.close()


# A .docx is a zip of XML. Only <w:t> elements carry text; <w:p> marks
# paragraphs. The WordprocessingML main namespace is fixed by the OOXML
# spec, so matching against it is safe across producers.
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _extract_docx(data: bytes) -> str:
    """Word document: paragraph text from the document part.

    Tables are lost — their cells arrive inline as one run-on paragraph, which
    is usually misleading for a price list. The honest outcome is that a
    table-heavy .docx extracts poorly and the owner sees it in the draft.

    Args:
        data: Raw .docx bytes.

    Returns:
        The document's paragraph text.

    Raises:
        ExtractionError: If the bytes are not a readable Word file.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            xml = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise ExtractionError("not a readable .docx") from exc

    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ExtractionError(f"unreadable document XML: {exc}") from exc

    paragraphs: list[str] = []
    for paragraph in root.iter(f"{_W_NS}p"):
        text = "".join(
            node.text or "" for node in paragraph.iter(f"{_W_NS}t")
        ).strip()
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _extract_pdf(data: bytes) -> str:
    """PDF: pypdf text layer, page by page.

    No OCR and no reordering — what comes out is the file's own text layer,
    which for many Arabic PDFs is reversed or glyph-broken. That outcome is a
    property of the file, and the draft review is where it is caught.

    Args:
        data: Raw PDF bytes.

    Returns:
        The PDF's text layer.

    Raises:
        ExtractionError: If the bytes are not a readable PDF or carry no text
            layer at all (a scanned document).
    """
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError) as exc:
        raise ExtractionError(f"unreadable PDF: {type(exc).__name__}") from exc

    text = "\n\n".join(page.strip() for page in pages if page.strip())
    if not text:
        # No text layer means a scan: extraction cannot read a picture, and
        # saying so by name beats returning an empty draft that looks like
        # success.
        raise ExtractionError(
            "the PDF has no text layer (probably a scan); OCR is not supported"
        )
    return text


def extract(data: bytes, filename: str) -> str:
    """Extract plain text from an uploaded file.

    Args:
        data: The file's bytes.
        filename: The uploaded name; only its suffix decides the format.

    Returns:
        Plain text suitable for a draft document.

    Raises:
        UnsupportedFileType: For a suffix extraction does not handle.
        ExtractionError: If the bytes could not be read as the type the name
            claims.
    """
    name = filename.lower()
    if name.endswith(TEXT_SUFFIXES):
        return _extract_text(data)
    if name.endswith(SPREADSHEET_SUFFIXES):
        return _extract_xlsx(data)
    if name.endswith(WORD_SUFFIXES):
        return _extract_docx(data)
    if name.endswith(PDF_SUFFIXES):
        return _extract_pdf(data)
    raise UnsupportedFileType(f".{name.rsplit('.', 1)[-1]} files are not supported")
