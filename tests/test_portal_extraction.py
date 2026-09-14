"""Extraction of uploaded price lists into drafts.

Deterministic text extraction only — no model in the loop, because a model
asked to tidy a price list is exactly where an invented number would enter.
The tests cover each supported type, the honest failure modes (a scan, a
legacy codepage, an unsupported image), and the route-level guarantees: an
upload always lands as a DRAFT, never straight into the index.
"""

import io
import zipfile
import xml.etree.ElementTree as ET

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from app.core.database import async_session_factory

from app.core.config import settings
from app.models.document import Document
from app.services.extraction import (
    ExtractionError,
    UnsupportedFileType,
    extract,
)


def test_plain_text_utf8() -> None:
    text = "التنظيف: ٦٠٠ جنيه\nالحشو: ٣٠٠ جنيه\n"
    assert extract(text.encode("utf-8"), "prices.txt") == text


def test_plain_text_markdown_suffix() -> None:
    text = "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه"
    assert extract(text.encode("utf-8"), "prices.md") == text


def test_legacy_codepage_is_refused_like_the_cli() -> None:
    # A price list saved by Windows tooling in the Arabic codepage is not
    # UTF-8, and a cp1256 fallback was tried and removed: the codepage maps
    # every byte (mostly to Arabic letters), so binary noise decodes to
    # confident mojibake that no heuristic separates from real content. The
    # portal matches the CLI import: refuse, and ask for a UTF-8 re-save.
    text = "التنظيف: 600 جنيه"
    with pytest.raises(ExtractionError, match="UTF-8"):
        extract(text.encode("cp1256"), "prices.txt")


def test_garbage_bytes_are_refused_by_name() -> None:
    # Deliberately not starting with a BOM: \xff\xfe is the UTF-16 BOM and
    # would decode "successfully". This is byte soup no codec accepts.
    with pytest.raises(ExtractionError):
        extract(b"\x81\xd8\xfa\xc1" + b"\x98\x8b" * 30, "prices.txt")


def test_csv() -> None:
    data = "الخدمة,السعر\nالتنظيف,600\n".encode("utf-8")
    assert "التنظيف" in extract(data, "prices.csv")


def test_xlsx() -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "الأسعار"
    sheet.append(["الخدمة", "السعر"])
    sheet.append(["التنظيف", 600])
    buffer = io.BytesIO()
    workbook.save(buffer)

    text = extract(buffer.getvalue(), "prices.xlsx")
    assert "# الأسعار" in text
    assert "التنظيف" in text
    assert "600" in text


def test_docx() -> None:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ET.register_namespace("w", ns)
    body = ET.Element(f"{{{ns}}}body")
    for line in ("التنظيف: 600 جنيه", "الحشو: 300 جنيه"):
        paragraph = ET.SubElement(body, f"{{{ns}}}p")
        run = ET.SubElement(paragraph, f"{{{ns}}}r")
        ET.SubElement(run, f"{{{ns}}}t").text = line

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "word/document.xml",
            ET.tostring(body, encoding="unicode", xml_declaration=True),
        )
        # [Content_Types].xml and rels are what makes it a .docx rather than
        # a zip with XML in it; a real Word file always carries both.
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/></Types>',
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )

    text = extract(buffer.getvalue(), "prices.docx")
    assert "التنظيف: 600 جنيه" in text
    assert "الحشو: 300 جنيه" in text


def test_pdf_without_a_text_layer_is_refused_by_name() -> None:
    # A scanned price list: a PDF whose pages carry no text at all. pypdf can
    # build that, and extraction must name the outcome rather than return an
    # empty draft that looks like success.
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buffer = io.BytesIO()
    writer.write(buffer)

    with pytest.raises(ExtractionError, match="no text layer"):
        extract(buffer.getvalue(), "scan.pdf")


def _pdf_with_text(text: bytes) -> bytes:
    """Hand-build a valid single-page PDF whose text layer says ``text``.

    pypdf has no text-writing API, so the file is assembled byte-by-byte with
    a correct xref table — offsets computed as it goes, because pypdf is not
    obligated to rebuild a broken one.
    """
    stream = b"BT /F1 12 Tf 72 720 Td (" + text + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n"
        + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref_position = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode())
    out.write(b"0000000000 65535 f \n")
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_position}\n%%EOF".encode()
    )
    return out.getvalue()


def test_pdf_extracts_the_text_layer_as_written() -> None:
    # The Arabic-PDF limitation, asserted as behaviour: extraction returns
    # the file's text layer exactly as stored — it does not reorder, reshape
    # or "fix" anything. If a producer wrote visual-order or broken glyphs,
    # that is what the owner sees in the draft, which is the point: the
    # breakage is visible before anything is published.
    text = extract(_pdf_with_text(b"600 EGP"), "prices.pdf")
    assert "600 EGP" in text


def test_unsupported_image_is_refused_by_name() -> None:
    with pytest.raises(UnsupportedFileType, match="not supported"):
        extract(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "photo.png")


def test_unknown_suffix_is_refused_by_name() -> None:
    with pytest.raises(UnsupportedFileType):
        extract(b"whatever", "prices.zip")


# --- Route level: upload always produces a draft ---------------------------


def _tenant_of(token: str):
    import base64
    from uuid import UUID

    payload = token.split(".")[0]
    decoded = base64.urlsafe_b64decode(
        (payload + "=" * (-len(payload) % 4)).encode("ascii")
    ).decode("utf-8")
    return UUID(decoded.split(".")[0])


async def test_upload_lands_as_a_draft(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    response = await client.post(
        "/portal/upload",
        params={"token": portal_token},
        files={"file": ("قائمة الأسعار.txt", "التنظيف: ٦٠٠ جنيه".encode("utf-8"), "text/plain")},
    )
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/portal/documents/")

    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()
        assert document.status == "draft"
        assert document.title == "قائمة الأسعار"
        assert document.content == "التنظيف: ٦٠٠ جنيه"

    # The draft editor page shows the draft banner.
    editor = await client.get(location, params={"token": portal_token})
    assert editor.status_code == 200
    assert "مسودة" in editor.text


async def test_oversized_upload_is_refused(
    client: AsyncClient, portal_token: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "portal_max_upload_bytes", 10)
    response = await client.post(
        "/portal/upload",
        params={"token": portal_token},
        files={"file": ("big.txt", b"x" * 200, "text/plain")},
    )
    assert response.status_code == 200
    # The documents page with the size-limit message, in the owner's language.
    assert "الملف كبير" in response.text


async def test_unreadable_upload_is_refused(
    client: AsyncClient, portal_token: str
) -> None:
    response = await client.post(
        "/portal/upload",
        params={"token": portal_token},
        files={"file": ("photo.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "image/png")},
    )
    assert response.status_code == 200
    assert "مقدرتش أقرا الملف" in response.text


async def test_upload_title_collision_is_suffixed(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    for _ in range(2):
        response = await client.post(
            "/portal/upload",
            params={"token": portal_token},
            files={"file": ("prices.txt", "data".encode("utf-8"), "text/plain")},
        )
        assert response.status_code == 303

    async with async_session_factory() as session:
        titles = {
            document.title
            for document in (
                await session.execute(
                    select(Document).where(Document.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        }
    assert titles == {"prices", "prices (2)"}
