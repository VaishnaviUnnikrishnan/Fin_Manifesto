"""
ingestion/loader.py
────────────────────────────────────────────────────────────────
Docling loader for 368 financial PDFs.
Sequential (MAX_WORKERS=1) with memory cleanup and resume logic.

Filename convention expected:  {COMPANY}_{YEAR}_{FORM}.pdf
  e.g.  3M_2021_10K.pdf  |  ACTIVISIONBLIZZARD_2023Q2_10Q.pdf

Output per document (one line in output JSONL):
{
  "doc_id":   "3M_2021_10K",
  "company":  "3M",
  "year":     2021,
  "quarter":  null,
  "form":     "10K",
  "pages":    42,
  "chunks": [
    {
      "chunk_id":  "3M_2021_10K_0",
      "text":      "...",
      "section":   "MD&A",
      "page":      12,
      "is_table":  false
    }, ...
  ]
}
────────────────────────────────────────────────────────────────
"""

import gc
import re
import json
import logging
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.datamodel.base_models import InputFormat

# ── logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ── config ───────────────────────────────────────────────────
PDF_DIR      = Path(os.getenv("PDF_DIR",      "data/raw"))
OUTPUT_JSONL = Path(os.getenv("OUTPUT_JSONL", "data/processed/extracted.jsonl"))
FAILED_LOG   = Path(os.getenv("FAILED_LOG",  "data/processed/failed.txt"))
CHUNK_CHARS  = int(os.getenv("CHUNK_CHARS",  "2000"))

# ── section patterns ─────────────────────────────────────────
SECTION_PATTERNS = [
    (re.compile(r"management.{0,10}discussion", re.I), "MD&A"),
    (re.compile(r"risk factor",                  re.I), "Risk Factors"),
    (re.compile(r"result[s]? of operation",      re.I), "Results of Operations"),
    (re.compile(r"liquidity",                    re.I), "Liquidity"),
    (re.compile(r"critical accounting",          re.I), "Critical Accounting"),
    (re.compile(r"business overview",            re.I), "Business Overview"),
    (re.compile(r"segment",                      re.I), "Segments"),
    (re.compile(r"revenue",                      re.I), "Revenue"),
    (re.compile(r"executive.{0,10}summary",      re.I), "Executive Summary"),
    (re.compile(r"forward.looking",              re.I), "Forward-Looking Statements"),
]

FILENAME_RE = re.compile(
    r"^(?P<company>[A-Z0-9]+(?:BLIZZARD|[A-Z0-9]*)*)_"
    r"(?P<year>\d{4})(?P<quarter>Q\d)?_"
    r"(?P<form>10K|10Q|10-K|10-Q|8K|8-K)$",
    re.IGNORECASE,
)


# ── data models ──────────────────────────────────────────────
@dataclass
class Chunk:
    chunk_id: str
    text:     str
    section:  str
    page:     int
    is_table: bool


@dataclass
class Document:
    doc_id:  str
    company: str
    year:    int
    quarter: Optional[str]
    form:    str
    pages:   int
    chunks:  list[Chunk] = field(default_factory=list)


# ── helpers ──────────────────────────────────────────────────
def parse_filename(stem: str) -> Optional[dict]:
    m = FILENAME_RE.match(stem)
    if not m:
        log.warning("Filename does not match convention: %s", stem)
        return None
    return {
        "company": m.group("company").upper(),
        "year":    int(m.group("year")),
        "quarter": m.group("quarter"),
        "form":    m.group("form").upper().replace("-", ""),
    }


def detect_section(text: str) -> str:
    snippet = text[:200]
    for pattern, label in SECTION_PATTERNS:
        if pattern.search(snippet):
            return label
    return "General"


def split_into_chunks(text: str, doc_id: str, page: int, is_table: bool) -> list[Chunk]:
    chunks = []
    text = text.strip()
    if not text:
        return chunks
    start = 0
    idx   = 0
    while start < len(text):
        end = start + CHUNK_CHARS
        if end < len(text):
            end = text.rfind(" ", start, end) or end
        block = text[start:end].strip()
        if block:
            chunks.append(Chunk(
                chunk_id = f"{doc_id}_{idx}",
                text     = block,
                section  = detect_section(block),
                page     = page,
                is_table = is_table,
            ))
        start = end + 1
        idx  += 1
    return chunks


def build_converter() -> DocumentConverter:
    opts = PdfPipelineOptions()
    opts.do_ocr               = False   # text PDFs — no OCR needed
    opts.do_table_structure   = True
    opts.table_structure_options.do_cell_matching = False  # saves RAM
    opts.generate_page_images = False
    opts.images_scale         = 1.0
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


# ── core extraction ───────────────────────────────────────────
def extract_one(pdf_path: Path, converter: DocumentConverter) -> Optional[dict]:
    """
    Extract a single PDF using a shared converter instance.
    Cleans up memory via gc.collect() in the finally block.
    """
    stem = pdf_path.stem
    meta = parse_filename(stem)
    if meta is None:
        return None

    result  = None
    doc_obj = None

    try:
        result  = converter.convert(str(pdf_path))
        doc_obj = result.document

        doc = Document(
            doc_id  = stem,
            company = meta["company"],
            year    = meta["year"],
            quarter = meta["quarter"],
            form    = meta["form"],
            pages   = len(doc_obj.pages) if hasattr(doc_obj, "pages") else 0,
        )

        for element, _level in doc_obj.iterate_items():
            page_no  = element.prov[0].page_no if element.prov else 0
            is_table = element.__class__.__name__ == "TableItem"

            if is_table:
                # pass doc_obj to fix deprecation warning
                text = element.export_to_markdown(doc_obj)
            else:
                text = getattr(element, "text", "") or ""

            doc.chunks.extend(
                split_into_chunks(text, stem, page_no, is_table)
            )

        log.info("OK  %-45s  pages=%-4d  chunks=%d",
                 stem, doc.pages, len(doc.chunks))
        return asdict(doc)

    except Exception as exc:
        log.error("FAIL  %s  →  %s", stem, exc)
        return {"__failed__": str(pdf_path), "__error__": str(exc)}

    finally:
        # release memory after every single file
        del result, doc_obj
        gc.collect()


# ── batch runner ─────────────────────────────────────────────
def run(
    pdf_dir:      Path = PDF_DIR,
    output_jsonl: Path = OUTPUT_JSONL,
    failed_log:   Path = FAILED_LOG,
) -> None:

    pdf_files = sorted(pdf_dir.glob("*.pdf"))
    if not pdf_files:
        log.error("No PDFs found in %s", pdf_dir)
        return

    # ── resume: skip already-processed files ─────────────────
    done_ids: set[str] = set()
    if output_jsonl.exists():
        with output_jsonl.open(encoding="utf-8") as f:
            for line in f:
                try:
                    done_ids.add(json.loads(line)["doc_id"])
                except Exception:
                    pass
        log.info("Resuming — %d already done", len(done_ids))

    remaining = [p for p in pdf_files if p.stem not in done_ids]
    log.info("%d remaining out of %d total", len(remaining), len(pdf_files))

    if not remaining:
        log.info("All files already processed.")
        return

    output_jsonl.parent.mkdir(parents=True, exist_ok=True)

    # build converter once — reused across all files
    # (avoids reloading the TableFormer model weights on every file)
    log.info("Building Docling converter...")
    converter = build_converter()
    log.info("Converter ready. Starting extraction...")

    succeeded = len(done_ids)
    failed    = 0

    with (
        output_jsonl.open("a", encoding="utf-8") as out_f,
        failed_log.open("a",   encoding="utf-8") as fail_f,
    ):
        for i, pdf_path in enumerate(remaining, 1):
            log.info("[%d/%d]  %s", i, len(remaining), pdf_path.stem)

            result = extract_one(pdf_path, converter)

            if result is None:
                failed += 1
                fail_f.write(f"{pdf_path}  →  filename parse failed\n")
                fail_f.flush()

            elif "__failed__" in result:
                failed += 1
                fail_f.write(f"{result['__failed__']}  →  {result['__error__']}\n")
                fail_f.flush()

            else:
                out_f.write(json.dumps(result, ensure_ascii=False) + "\n")
                out_f.flush()   # write immediately — safe to interrupt anytime
                succeeded += 1

    log.info("Done.  succeeded=%d  failed=%d  →  %s",
             succeeded, failed, output_jsonl)


# ── entry point ──────────────────────────────────────────────
if __name__ == "__main__":
    run()