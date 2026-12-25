"""Valid PDF page labels must not break physical citation page numbering."""

import hashlib
from io import BytesIO

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.constants import PageLabelStyle
from reportlab.pdfgen import canvas

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant


@pytest.mark.parametrize(
    ("style", "start", "labels"),
    [
        (PageLabelStyle.LOWERCASE_ROMAN, 1, ["i", "ii"]),
        (PageLabelStyle.DECIMAL, 42, ["42", "43"]),
    ],
)
def test_pdf_custom_labels_use_physical_citation_pages(style, start, labels):
    original = BytesIO()
    pdf = canvas.Canvas(original)
    for number in range(1, 3):
        pdf.drawString(72, 720, f"Reimbursement policy physical page {number}")
        pdf.showPage()
    pdf.save()
    writer = PdfWriter(clone_from=PdfReader(BytesIO(original.getvalue())))
    writer.set_page_label(0, 1, style=style, start=start)
    output = BytesIO()
    writer.write(output)
    content = output.getvalue()
    assert PdfReader(BytesIO(content)).page_labels == labels
    grant = ObjectGrant(
        tenant_id=1,
        kb_id=3,
        doc_id=4,
        document_version=1,
        object_key="1/3/4/1",
        download_url="http://localhost:9000/documents/1/3/4/1",
        content_sha256=hashlib.sha256(content).hexdigest(),
        filename="custom-page-labels.pdf",
        visibility="TENANT",
    )
    engine = Engine(Settings())
    try:
        documents = engine.parse(content, grant)
        assert len(documents) == 2
        assert [document.metadata["page"] for document in documents] == [1, 2]
        assert all(document.metadata["source"] == grant.filename for document in documents)
    finally:
        engine.client.close()
