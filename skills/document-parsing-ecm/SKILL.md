---
name: document-parsing-ecm
description: Format-specific document parsing for ECM content — PDF subtypes, Office formats, EML/MSG email, and images; tradeoffs between Docling, MinerU, Marker, and PyMuPDF4LLM for RAG ingestion.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, parsing, pdf, office, email, ocr, rag, ingestion]
---

# Document Parsing for ECM Content

## Trigger

Load this skill when:
- Ingesting OTCS documents into a RAG pipeline or search index
- Choosing a parsing library for a specific document format
- Handling scanned PDFs or image-heavy documents
- Extracting structured text from email attachments (EML/MSG)
- Diagnosing poor extraction quality from a specific file type

## Overview

OpenText Content Management repositories typically contain a heterogeneous mix of document formats accumulated over years. Robust ingestion requires format detection before parsing — a scanned PDF and a text-native PDF look identical by filename but require different pipelines. This skill covers format-specific handling and provides an opinionated comparison of open-source parsers suited for ECM workloads.

## Key Concepts

### Format Detection First

Never assume format from extension. Use content sniffing:

```python
import magic  # python-magic

def detect_format(file_path: str) -> str:
    mime = magic.from_file(file_path, mime=True)
    return mime  # e.g., "application/pdf", "image/tiff", "message/rfc822"
```

### PDF Subtypes

The most important distinction in ECM repositories:

| Subtype | Characteristics | Parser approach |
|---|---|---|
| **Text-native PDF** | Selectable text, embedded fonts | Fast text extraction — no OCR needed |
| **Scanned PDF** | Pages are images; no text layer | OCR required; accuracy varies by scan quality |
| **Mixed PDF** | Some pages text-native, some scanned | Per-page detection; apply OCR only to image pages |
| **Form PDF** | AcroForm or XFA fields with values | Extract form fields separately; body text may be minimal |
| **Password-protected** | Encrypted | Must decrypt before parsing; log and skip if key unavailable |

Detect text-native vs scanned per page:

```python
import fitz  # PyMuPDF

def classify_pdf_pages(pdf_path: str) -> list[str]:
    doc = fitz.open(pdf_path)
    return [
        "text" if page.get_text().strip() else "image"
        for page in doc
    ]
```

### Parser Comparison

| Parser | Strengths | Weaknesses | Best for |
|---|---|---|---|
| **PyMuPDF4LLM** | Fast, accurate text-native PDFs, table extraction, markdown output | Poor on scanned PDFs (no OCR) | Text-native PDF at scale |
| **Marker** | Good layout preservation, open source, GPU-accelerated | Slower than PyMuPDF; struggles with complex tables | General-purpose PDF with moderate layout |
| **Docling** | Excellent table and figure handling, multi-format | Heavier dependency footprint | Documents with rich tables or embedded figures |
| **MinerU** | State-of-the-art layout analysis, academic benchmark leader | Resource-intensive, slower cold start | High-value documents where quality > speed |
| **pytesseract / easyocr** | Simple OCR for image pages | No layout understanding; raw text only | Individual scanned page images |

Recommended default pipeline:
1. Detect format and PDF subtype
2. Text-native PDF → PyMuPDF4LLM
3. Scanned PDF → MinerU (or Marker if latency matters)
4. Mixed PDF → per-page dispatch
5. Office → python-docx / openpyxl / python-pptx
6. EML/MSG → email stdlib + attachment recursion
7. Images → easyocr or pytesseract

### Office Format Handling

```python
# DOCX
from docx import Document

def parse_docx(path: str) -> str:
    doc = Document(path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    # Extract table content
    for table in doc.tables:
        for row in table.rows:
            paragraphs.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n\n".join(paragraphs)
```

```python
# XLSX — flatten to key-value pairs per sheet
import openpyxl

def parse_xlsx(path: str) -> str:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sections = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = [[str(c.value or "") for c in row] for row in ws.iter_rows()]
        sections.append(f"## Sheet: {sheet_name}\n" + "\n".join(" | ".join(r) for r in rows))
    return "\n\n".join(sections)
```

### EML / MSG Email Parsing

```python
import email
from email import policy

def parse_eml(path: str) -> dict:
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)

    body_parts = []
    attachments = []

    for part in msg.walk():
        ct = part.get_content_type()
        cd = str(part.get("Content-Disposition", ""))
        if "attachment" in cd:
            attachments.append({
                "filename": part.get_filename(),
                "content_type": ct,
                "data": part.get_payload(decode=True),
            })
        elif ct == "text/plain":
            body_parts.append(part.get_content())
        elif ct == "text/html":
            # Strip HTML tags for plain text fallback
            import re
            body_parts.append(re.sub(r"<[^>]+>", " ", part.get_content()))

    return {
        "subject": msg["Subject"],
        "from": msg["From"],
        "date": msg["Date"],
        "body": "\n\n".join(body_parts),
        "attachments": attachments,
    }
```

For MSG (Outlook binary format), use `extract-msg`:
```python
import extract_msg

def parse_msg(path: str) -> dict:
    with extract_msg.openMsg(path) as msg:
        return {
            "subject": msg.subject,
            "from": msg.sender,
            "date": msg.date,
            "body": msg.body,
            "attachments": [{"filename": a.longFilename, "data": a.data} for a in msg.attachments],
        }
```

### Image Handling

```python
import easyocr

_reader = None

def ocr_image(image_path: str, languages: list[str] | None = None) -> str:
    global _reader
    if _reader is None:
        _reader = easyocr.Reader(languages or ["en"], gpu=False)
    results = _reader.readtext(image_path, detail=0, paragraph=True)
    return "\n".join(results)
```

## Patterns

### Pattern: Format-Dispatching Ingestion Pipeline

```python
def parse_document(file_path: str, file_extension: str) -> str:
    ext = file_extension.lower().lstrip(".")

    dispatch = {
        "pdf": parse_pdf,
        "docx": parse_docx,
        "xlsx": parse_xlsx,
        "pptx": parse_pptx,
        "eml": parse_eml,
        "msg": parse_msg,
        "png": ocr_image,
        "jpg": ocr_image,
        "jpeg": ocr_image,
        "tiff": ocr_image,
        "tif": ocr_image,
    }

    parser = dispatch.get(ext)
    if parser is None:
        raise ValueError(f"Unsupported format: .{ext}")
    return parser(file_path)


def parse_pdf(path: str) -> str:
    page_types = classify_pdf_pages(path)
    if all(t == "text" for t in page_types):
        return parse_pdf_text_native(path)   # PyMuPDF4LLM
    elif all(t == "image" for t in page_types):
        return parse_pdf_scanned(path)       # MinerU / OCR
    else:
        return parse_pdf_mixed(path, page_types)
```

## Common Pitfalls

- **Assuming all PDFs have text layers:** Always check per-page; hybrid documents are common in ECM repositories.
- **Ignoring table structure:** Flat text extraction destroys table semantics. Use parsers that produce Markdown tables or structured output, then preserve table markers in chunks.
- **MSG vs EML confusion:** MSG is a binary Outlook format; EML is RFC 2822 text. They need different parsers despite both being "email".
- **Nested attachments:** An EML may contain another EML as an attachment (forwarded email chains). Recursively parse attachments to avoid missing nested content.
- **Character encoding:** Legacy ECM documents often use Windows-1252 or Latin-1 encoding. Detect encoding before decoding, or use `chardet`/`charset-normalizer`.
- **Large XLSX files:** Loading a 100k-row spreadsheet into memory with openpyxl non-read-only mode can exhaust memory. Always use `read_only=True`.

## Related Skills

- [chunk-quality-metrics](../chunk-quality-metrics/SKILL.md) — evaluating the quality of parsed and chunked output
- [proposition-extraction](../proposition-extraction/SKILL.md) — converting parsed text into atomic propositions for dense retrieval
- [acl-aware-retrieval](../acl-aware-retrieval/SKILL.md) — enforcing permissions on retrieved chunks
