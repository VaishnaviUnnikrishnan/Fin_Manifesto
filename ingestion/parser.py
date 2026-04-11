"""
ingestion/parser.py
────────────────────────────────────────────────────────────────
Reads Docling output:
  - financial_intelligence.json  → structured metrics, segments, events
  - raw_markdown.md              → full text for chunking
────────────────────────────────────────────────────────────────
"""

import json
import re
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

log = logging.getLogger(__name__)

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
    r"^(?P<company>[A-Z0-9]+(?:_[A-Z0-9]+)*)_"
    r"(?P<year>\d{4})(?P<quarter>Q\d)?_"
    r"(?P<form>10K|10Q|10-K|10-Q|8K|8-K|EARNINGS|ANNUALREPORT|ANNUAL_REPORT)"
    r"(?:[_\-].*)?$",
    re.IGNORECASE,
)

# secondary pattern for edge cases like MCDONALDS_8K_dated-2023-01-06
FILENAME_RE_ALT = re.compile(
    r"^(?P<company>[A-Z0-9]+(?:_[A-Z0-9]+)*)_"
    r"(?P<form>8K|8-K)"
    r"_(?:dated[-_])?(?P<year>\d{4})(?:[_\-]\d{2}[_\-]\d{2})?$",
    re.IGNORECASE,
)

CHUNK_CHARS        = 2000
MAX_CHUNKS_PER_DOC = 200      # hard cap — prevents RAM blowout on huge files
MAX_TEXT_CHARS     = 400_000  # ~200 pages worth — truncate beyond this


@dataclass
class TextChunk:
    chunk_id: str
    text:     str
    section:  str
    page:     int
    is_table: bool
    source:   str  # "markdown" | "json"


@dataclass
class ParsedDocument:
    doc_id:   str
    company:  str
    year:     int
    quarter:  Optional[str]
    form:     str
    chunks:   list[TextChunk] = field(default_factory=list)
    metrics:  list[dict]      = field(default_factory=list)
    segments: list[dict]      = field(default_factory=list)
    events:   list[dict]      = field(default_factory=list)
    raw_json: Optional[dict]  = None


def detect_section(text: str) -> str:
    for pattern, label in SECTION_PATTERNS:
        if pattern.search(text[:300]):
            return label
    return "General"


def chunk_text_from_path(md_path: Path, doc_id: str) -> list[TextChunk]:
    """
    Stream a markdown file line by line — never loads the whole file into RAM.
    Builds chunks of ~CHUNK_CHARS characters respecting word boundaries.
    Stops at MAX_CHUNKS_PER_DOC regardless of file size.
    """
    chunks  = []
    buffer  = []
    buf_len = 0
    idx     = 0
    total   = 0

    with md_path.open(encoding="utf-8", errors="ignore") as f:
        for line in f:
            total += len(line)
            if total > MAX_TEXT_CHARS:
                break  # hard stop — don't read beyond limit

            buffer.append(line)
            buf_len += len(line)

            if buf_len >= CHUNK_CHARS:
                block = "".join(buffer).strip()
                if block:
                    chunks.append(TextChunk(
                        chunk_id = f"{doc_id}_md_{idx}",
                        text     = block[:CHUNK_CHARS],
                        section  = detect_section(block),
                        page     = 0,
                        is_table = False,
                        source   = "markdown",
                    ))
                    idx += 1
                buffer  = []
                buf_len = 0

                if idx >= MAX_CHUNKS_PER_DOC:
                    break

    # flush remaining buffer
    if buffer and idx < MAX_CHUNKS_PER_DOC:
        block = "".join(buffer).strip()
        if block:
            chunks.append(TextChunk(
                chunk_id = f"{doc_id}_md_{idx}",
                text     = block[:CHUNK_CHARS],
                section  = detect_section(block),
                page     = 0,
                is_table = False,
                source   = "markdown",
            ))

    return chunks


def chunk_text(text: str, doc_id: str, source: str) -> list[TextChunk]:
    """Chunk an in-memory string — used for JSON text fields only."""
    chunks = []
    text   = text.strip()
    if not text:
        return chunks
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
    start, idx = 0, 0
    while start < len(text) and idx < MAX_CHUNKS_PER_DOC:
        end = start + CHUNK_CHARS
        if end < len(text):
            end = text.rfind(" ", start, end) or end
        block = text[start:end].strip()
        if block:
            chunks.append(TextChunk(
                chunk_id = f"{doc_id}_{source}_{idx}",
                text     = block,
                section  = detect_section(block),
                page     = 0,
                is_table = False,
                source   = source,
            ))
        start = end + 1
        idx  += 1
    return chunks


def parse_doc_folder(folder: Path) -> Optional[ParsedDocument]:
    doc_id = folder.name
    m      = FILENAME_RE.match(doc_id)
    if not m:
        m = FILENAME_RE_ALT.match(doc_id)
    if not m:
        log.warning("Folder name does not match convention: %s", doc_id)
        return None

    # always use year from filename — JSON year field is unreliable
    company = m.group("company").upper().replace("_", "")
    year    = int(m.group("year"))
    quarter = m.group("quarter") if "quarter" in m.groupdict() else None
    form    = m.group("form").upper().replace("-", "")

    doc = ParsedDocument(
        doc_id  = doc_id,
        company = company,
        year    = year,
        quarter = quarter,
        form    = form,
    )

    # ── 1. Parse raw_markdown.md (streamed) ──────────────────
    md_path = folder / "raw_markdown.md"
    if md_path.exists():
        doc.chunks.extend(chunk_text_from_path(md_path, doc_id))
        log.info("  MD   %-50s  chunks=%d", doc_id, len(doc.chunks))
    else:
        log.warning("  No raw_markdown.md found in %s", folder)

    # ── 2. Parse financial_intelligence.json ─────────────────
    json_path = folder / "financial_intelligence.json"
    if json_path.exists():
        try:
            data         = json.loads(json_path.read_text(encoding="utf-8"))
            doc.raw_json = data

            # ── financials block ─────────────────────────────
            # Structure: {"financials": {"revenue": 32.1, "net_income": 3, ...}}
            financials = data.get("financials", {})
            if isinstance(financials, dict):
                for key, val in financials.items():
                    if val is not None and val != "" and val != "null":
                        try:
                            numeric_val = float(str(val).replace(",", "").replace("$", ""))
                            doc.metrics.append({
                                "name":    key,               # e.g. "revenue", "net_income"
                                "value":   str(numeric_val),
                                "year":    year,              # from filename — always correct
                                "quarter": quarter or "",
                                "unit":    _infer_unit(key, str(val)),
                            })
                        except (ValueError, TypeError):
                            # non-numeric value — skip
                            pass

            # ── management tone as event ──────────────────────
            # Structure: {"management_tone": {"sentiment": "positive", "justification": "..."}}
            tone = data.get("management_tone", {})
            if isinstance(tone, dict) and tone.get("sentiment"):
                doc.events.append({
                    "type":        "management_tone",
                    "description": tone.get("justification", ""),
                    "sentiment":   tone.get("sentiment", "neutral"),
                    "year":        year,
                    "quarter":     quarter or "",
                })

            # ── ESG ───────────────────────────────────────────
            esg = data.get("esg", {})
            if isinstance(esg, dict):
                emp = esg.get("employee_count")
                if emp is not None and emp != "null" and emp != "":
                    try:
                        doc.metrics.append({
                            "name":    "employee_count",
                            "value":   str(float(str(emp).replace(",", ""))),
                            "year":    year,
                            "quarter": quarter or "",
                            "unit":    "COUNT",
                        })
                    except (ValueError, TypeError):
                        pass

            # ── risks as events ───────────────────────────────
            risks = data.get("risks", {})
            main_risks = risks.get("main_risks", []) if isinstance(risks, dict) else []
            for risk in main_risks:
                if risk and isinstance(risk, str):
                    doc.events.append({
                        "type":        "risk",
                        "description": risk[:500],
                        "sentiment":   "negative",
                        "year":        year,
                        "quarter":     quarter or "",
                    })

            log.info("  JSON %-50s  metrics=%d  events=%d",
                     doc_id, len(doc.metrics), len(doc.events))

        except json.JSONDecodeError as e:
            log.error("  JSON parse error in %s: %s", json_path, e)
    else:
        log.warning("  No financial_intelligence.json found in %s", folder)

    return doc


def _infer_unit(key: str, value: str) -> str:
    key_lower = key.lower()
    if any(x in key_lower for x in ["margin", "rate", "yield", "ratio", "pct", "percent"]):
        return "PERCENT"
    if any(x in key_lower for x in ["revenue", "income", "expense", "profit", "loss",
                                     "cash", "debt", "asset", "liability", "equity",
                                     "spend", "cost", "capex", "ebitda", "earnings"]):
        return "USD_M"
    if any(x in key_lower for x in ["eps", "per_share", "dividend"]):
        return "USD"
    return "UNKNOWN"


def load_all_documents(base_dir: Path) -> list[ParsedDocument]:
    docs = []
    folders_checked = 0
    for item in sorted(base_dir.rglob("*")):
        if not item.is_dir():
            continue
        has_json = (item / "financial_intelligence.json").exists()
        has_md   = (item / "raw_markdown.md").exists()
        if not (has_json or has_md):
            continue
        folders_checked += 1
        log.info("Parsing [%d] %s", folders_checked, item)
        doc = parse_doc_folder(item)
        if doc:
            docs.append(doc)
    log.info("Loaded %d documents from %s", len(docs), base_dir)
    return docs
