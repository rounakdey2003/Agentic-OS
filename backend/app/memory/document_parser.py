from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any


def extract_text_from_document(filename: str, raw_bytes: bytes) -> tuple[str, str]:
    """
    Extract plain text from PDF, DOCX, TXT, CSV, or XLSX files.
    Uses optional third-party libraries if present and pure-Python stdlib parsers as reliable fallbacks.
    Returns (extracted_text, file_type).
    """
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "txt").lower().strip()

    if ext in {"txt", "md", "log", "json"}:
        return raw_bytes.decode("utf-8", errors="replace"), ext

    if ext == "csv":
        text = raw_bytes.decode("utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        formatted = "\n".join(" | ".join(cell.strip() for cell in row) for row in rows if any(c.strip() for c in row))
        return formatted or text, "csv"

    if ext == "docx":
        try:
            import docx  # type: ignore

            doc = docx.Document(io.BytesIO(raw_bytes))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip()), "docx"
        except Exception:
            pass
        # Pure-Python ZIP + XML fallback for DOCX
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
            return " ".join(texts), "docx"
        except Exception as exc:
            return f"[DOCX parse fallback error: {exc}]", "docx"

    if ext == "xlsx":
        try:
            import openpyxl  # type: ignore

            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
            lines: list[str] = []
            for sheet in wb.sheetnames:
                ws = wb[sheet]
                lines.append(f"Sheet: {sheet}")
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v) if v is not None else "" for v in row]
                    if any(vals):
                        lines.append(" | ".join(vals))
            return "\n".join(lines), "xlsx"
        except Exception:
            pass
        # Pure-Python ZIP + XML fallback for XLSX
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                shared: list[str] = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in sroot.iter():
                        if si.tag.endswith("}t") and si.text:
                            shared.append(si.text)
                lines = []
                for name in sorted(zf.namelist()):
                    if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                        wroot = ET.fromstring(zf.read(name))
                        row_vals: list[str] = []
                        for c in wroot.iter():
                            if c.tag.endswith("}v") and c.text:
                                row_vals.append(c.text)
                        if row_vals:
                            lines.append(" | ".join(row_vals))
                if shared:
                    lines.insert(0, "Strings: " + ", ".join(shared[:100]))
                return "\n".join(lines), "xlsx"
        except Exception as exc:
            return f"[XLSX parse fallback error: {exc}]", "xlsx"

    if ext == "pdf":
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(io.BytesIO(raw_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages), "pdf"
        except Exception:
            pass
        # Pure-Python PDF literal text stream fallback
        decoded = raw_bytes.decode("latin-1", errors="ignore")
        chunks = re.findall(r"\(([^()]{2,200})\)", decoded)
        printable = [re.sub(r"\\(.)", r"\1", c) for c in chunks if any(ch.isalpha() for ch in c)]
        return (" ".join(printable) if printable else decoded[:4000]), "pdf"

    return raw_bytes.decode("utf-8", errors="replace"), ext


def extract_receipt_fields(text: str, filename: str = "") -> dict[str, Any]:
    """
    Structured OCR/text extraction for uploaded receipts & vendor invoices.
    """
    cleaned = text or ""
    vendor = "Uploaded Vendor"
    for line in cleaned.splitlines():
        s = line.strip()
        if len(s) >= 3 and not re.match(r"^(invoice|receipt|date|total|amount|#)", s, flags=re.I):
            vendor = s[:120]
            break

    total_match = re.search(
        r"(?:grand\s+total|total\s+amount|amount\s+due|total)\s*[:\-]?\s*(?:\$|INR|USD|EUR)?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)",
        cleaned,
        flags=re.I,
    )
    if total_match:
        total_amount = float(total_match.group(1).replace(",", ""))
    else:
        amounts = [
            float(m.replace(",", ""))
            for tup in re.findall(r"(?:(?:\$|INR|USD|EUR)\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)|\b((?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})\b)", cleaned)
            for m in tup
            if m
        ]
        total_amount = max(amounts) if amounts else 0.0

    inv_match = re.search(r"(?:INV|RCP|PO)[-#:\s]*([A-Z0-9-]+)", cleaned, flags=re.I)
    ref_number = inv_match.group(0).strip() if inv_match else (filename or "UPLOADED-DOC")

    date_match = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b", cleaned)
    doc_date = date_match.group(1) if date_match else None

    line_items = []
    for line in cleaned.splitlines():
        m = re.search(r"(.{4,60}?)\s+(?:\$|INR|USD)?\s*(\d+(?:\.\d{2})?)$", line.strip())
        if m:
            line_items.append({"description": m.group(1).strip(), "amount": float(m.group(2))})

    return {
        "party_name": vendor,
        "reference_number": ref_number,
        "detected_date": doc_date,
        "total_amount": round(total_amount, 2),
        "line_items": line_items[:15] or [{"description": f"Extracted from {filename or 'receipt'}", "amount": round(total_amount, 2)}],
        "raw_preview": cleaned[:500],
    }
