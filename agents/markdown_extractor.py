"""
agents/markdown_extractor.py
────────────────────────────────────────────────────────────────
Extracts structured financial metrics directly from raw_markdown.md.

Targets:
  - Income statement: revenue, net income, operating income,
    gross profit, EPS, EBITDA
  - Balance sheet: total assets, liabilities, equity, debt, cash
  - Cash flow: operating CF, free CF, capex
  - Ratios: operating margin, gross margin, net margin
  - KPIs: employee count, R&D spend, SG&A

Strategy:
  1. Find financial statement sections in markdown
  2. Parse tables and inline mentions
  3. Normalise units (B→USD_B, M→USD_M, %→PERCENT)
  4. Deduplicate — keep most specific value per metric per year
  5. Store as Metric nodes in Neo4j
────────────────────────────────────────────────────────────────
"""

import re
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


# ── Data model ────────────────────────────────────────────────

@dataclass
class ExtractedMetric:
    name:    str
    value:   float
    unit:    str          # USD_M | USD_B | PERCENT | COUNT | USD
    year:    int
    quarter: str
    context: str          # snippet where found


# ── Unit normalisation ────────────────────────────────────────

def normalise_value(raw: str, suffix: Optional[str]) -> tuple[float, str]:
    """Convert raw string + suffix → (float_value, unit_string)."""
    try:
        val = float(raw.replace(",", "").replace("$", "").strip())
    except ValueError:
        return 0.0, "UNKNOWN"

    if suffix:
        s = suffix.lower().strip()
        if s in ("billion", "b"):
            return val, "USD_B"
        if s in ("million", "m"):
            return val, "USD_M"
        if s in ("thousand", "k"):
            return val / 1000, "USD_M"
        if "%" in s:
            return val, "PERCENT"

    # heuristic: large numbers are already in millions
    if val > 1000:
        return val, "USD_M"
    if val > 1:
        return val, "USD_M"
    return val, "USD_M"


# ── Metric patterns ───────────────────────────────────────────

METRIC_PATTERNS = [
    # revenue
    (r"(?:net\s+)?(?:sales|revenues?)\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "revenue"),
    (r"total\s+(?:net\s+)?revenues?\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "revenue"),

    # net income
    (r"net\s+(?:income|earnings|profit|loss)\s*(?:attributable[^$\d]*)?[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "net_income"),

    # operating income
    (r"(?:income|earnings|profit)\s+from\s+operations\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "operating_income"),
    (r"operating\s+(?:income|profit|earnings)\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "operating_income"),

    # gross profit
    (r"gross\s+profit\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "gross_profit"),

    # EBITDA
    (r"ebitda\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "ebitda"),

    # EPS
    (r"(?:diluted\s+)?(?:earnings|eps)\s+per\s+(?:diluted\s+)?share\s*[:\|]?\s*\$?\s*([\d,\.]+)",
     "eps"),
    (r"\$\s*([\d,\.]+)\s+(?:per\s+diluted\s+share|diluted\s+eps)",
     "eps"),

    # total assets
    (r"total\s+assets\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "total_assets"),

    # total liabilities
    (r"total\s+(?:liabilities|debt\s+and\s+liabilities)\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "total_liabilities"),

    # total equity
    (r"(?:total\s+)?(?:shareholders?|stockholders?)\s+equity\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "total_equity"),

    # cash
    (r"cash\s+(?:and\s+cash\s+equivalents?)\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "cash_and_equivalents"),

    # debt
    (r"(?:long.term\s+)?debt\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "total_debt"),

    # operating cash flow
    (r"(?:net\s+)?cash\s+(?:provided\s+by|from)\s+operating\s+activities\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "operating_cash_flow"),
    (r"operating\s+cash\s+flow\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "operating_cash_flow"),

    # free cash flow
    (r"free\s+cash\s+flow\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "free_cash_flow"),

    # capex
    (r"capital\s+expenditures?\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "capex"),

    # R&D
    (r"research\s+(?:and\s+)?development\s*(?:expense[s]?)?\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "rd_expense"),

    # SG&A
    (r"(?:selling[,\s]+general\s+(?:and\s+)?administrative|sg&a)\s*(?:expense[s]?)?\s*[:\|]?\s*\$?\s*([\d,\.]+)\s*(billion|million|B|M)?",
     "sga_expense"),

    # margins (%)
    (r"operating\s+(?:income\s+)?margin\s*[:\|]?\s*([\d\.]+)\s*%",
     "operating_margin"),
    (r"gross\s+(?:profit\s+)?margin\s*[:\|]?\s*([\d\.]+)\s*%",
     "gross_margin"),
    (r"net\s+(?:profit\s+)?margin\s*[:\|]?\s*([\d\.]+)\s*%",
     "net_margin"),

    # employee count
    (r"(?:approximately\s+)?([\d,]+)\s+(?:full.time\s+)?employees",
     "employee_count"),
]

YEAR_RE    = re.compile(r"\b(20\d{2})\b")
SECTION_RE = re.compile(
    r"(?:consolidated\s+statements?\s+of|"
    r"results\s+of\s+operations|"
    r"financial\s+highlights|"
    r"selected\s+financial\s+data|"
    r"management.{0,15}discussion)",
    re.IGNORECASE,
)


def extract_metrics_from_markdown(
    md_path:  Path,
    doc_year: int,
    quarter:  Optional[str],
    doc_id:   str,
) -> list[ExtractedMetric]:
    """
    Stream through a markdown file and extract all financial metrics.
    Returns a deduplicated list of ExtractedMetric objects.
    """
    metrics: dict[tuple, ExtractedMetric] = {}  # (name, year) → best metric

    in_financial_section = False
    buffer               = []
    buffer_size          = 0
    max_buffer           = 3000

    try:
        with md_path.open(encoding="utf-8", errors="ignore") as f:
            for line in f:
                # detect financial sections
                if SECTION_RE.search(line):
                    in_financial_section = True

                # reset section flag at major headers
                if re.match(r"^#{1,2}\s+", line) and in_financial_section:
                    if not SECTION_RE.search(line):
                        in_financial_section = False

                # accumulate text
                buffer.append(line)
                buffer_size += len(line)

                # process buffer when full or in key section
                if buffer_size >= max_buffer or in_financial_section:
                    text = "".join(buffer)
                    _extract_from_text(
                        text, doc_year, quarter, doc_id, metrics
                    )
                    # keep last 200 chars for context continuity
                    overlap = text[-200:]
                    buffer  = [overlap]
                    buffer_size = len(overlap)

        # process remaining buffer
        if buffer:
            text = "".join(buffer)
            _extract_from_text(text, doc_year, quarter, doc_id, metrics)

    except Exception as e:
        log.error("Markdown extraction error for %s: %s", doc_id, e)

    result = list(metrics.values())
    log.info("  MEXT %-50s  metrics=%d", doc_id, len(result))
    return result


def _extract_from_text(
    text:     str,
    doc_year: int,
    quarter:  Optional[str],
    doc_id:   str,
    metrics:  dict,
) -> None:
    """Extract metrics from a text block and add to metrics dict."""

    for pattern, metric_name in METRIC_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            try:
                raw_val = match.group(1)
                suffix  = match.group(2) if match.lastindex >= 2 else None

                # special handling for % patterns
                if metric_name.endswith("_margin"):
                    try:
                        val  = float(raw_val.replace(",", ""))
                        unit = "PERCENT"
                    except ValueError:
                        continue
                elif metric_name == "employee_count":
                    try:
                        val  = float(raw_val.replace(",", ""))
                        unit = "COUNT"
                    except ValueError:
                        continue
                elif metric_name == "eps":
                    try:
                        val  = float(raw_val.replace(",", ""))
                        unit = "USD"
                    except ValueError:
                        continue
                else:
                    val, unit = normalise_value(raw_val, suffix)

                if val <= 0:
                    continue

                # find year from surrounding context
                start   = max(0, match.start() - 150)
                context = text[start: match.end() + 100]
                years   = [int(y) for y in YEAR_RE.findall(context)
                           if 2010 <= int(y) <= 2025]
                year    = years[0] if years else doc_year

                # deduplicate — keep highest confidence value
                # preference: larger context match, year closer to doc_year
                key = (metric_name, year)
                if key not in metrics:
                    metrics[key] = ExtractedMetric(
                        name    = metric_name,
                        value   = val,
                        unit    = unit,
                        year    = year,
                        quarter = quarter or "",
                        context = context.strip()[:200],
                    )
                else:
                    # prefer value with year matching doc_year
                    existing = metrics[key]
                    if abs(year - doc_year) < abs(existing.year - doc_year):
                        metrics[key] = ExtractedMetric(
                            name    = metric_name,
                            value   = val,
                            unit    = unit,
                            year    = year,
                            quarter = quarter or "",
                            context = context.strip()[:200],
                        )

            except (IndexError, ValueError):
                continue
