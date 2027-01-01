"""Verbatim sentence boundaries for selecting evidence quotes."""
import re


def sentences(text):
    """Split prose at sentence boundaries; keep DOCX rows and decimals intact."""
    result = []
    for line in text.splitlines():
        if "|" in line:
            parts = [line]
        else:
            parts = re.split(r"(?<=[.!?؟。])\s+", line)
        result.extend(part.strip() for part in parts if part.strip())
    return result
