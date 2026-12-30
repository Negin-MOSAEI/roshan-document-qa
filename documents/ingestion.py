from zipfile import ZipFile, is_zipfile

from django.core.exceptions import ValidationError


def extract_docx(upload):
    """Read body paragraphs and table rows in order. Never persist the upload."""
    from docx import Document
    from docx.table import Table

    if not upload.name.lower().endswith(".docx") or upload.size > 5 * 1024**2:
        raise ValidationError("Upload a DOCX file of at most 5 MiB.")
    try:
        if not is_zipfile(upload):
            raise ValueError
        with ZipFile(upload) as archive:
            entries = archive.infolist()
            if len(entries) > 1000 or sum(e.file_size for e in entries) > 20 * 1024**2:
                raise ValueError
            if "word/document.xml" not in archive.namelist():
                raise ValueError
        upload.seek(0)
        lines = []
        for block in Document(upload).iter_inner_content():
            if isinstance(block, Table):
                for row in block.rows:
                    lines.append(" | ".join(c.text.strip() for c in row.cells if c.text.strip()))
            else:
                lines.append(block.text)
    except Exception as exc:
        # ZIP, OPC and XML parsers raise different errors on malformed uploads.
        raise ValidationError("Invalid, encrypted or oversized Word document.") from exc
    text = "\n".join(lines).strip()
    if not text:
        raise ValidationError("No readable text in the document.")
    return text
