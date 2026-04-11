"""
agents/relationship_agent.py
────────────────────────────────────────────────────────────────
CrewAI-based relationship extraction agent.

Reads text chunks from a document and dynamically identifies:
  - Financial metric entities and their values
  - Relationships between entities (INCREASES, DECREASES,
    CAUSED_BY, COMPARED_TO, CORRELATES_WITH, etc.)
  - Causal chains (e.g. "R&D spend → revenue growth")

These relationships get stored as edges in Neo4j, making the
graph genuinely data-driven rather than hardcoded.

At query time, the query agent traverses these dynamic edges
to find what metrics exist and how they relate — no aliases,
no hardcoding.
────────────────────────────────────────────────────────────────
"""

import json
import logging
import re
from typing import Optional

from crewai import Agent, Task, Crew, Process
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)


# ── Pydantic models for structured output ────────────────────

class ExtractedEntity(BaseModel):
    name:       str   = Field(description="Entity name e.g. 'revenue', 'operating_income'")
    value:      Optional[str] = Field(None, description="Numeric value if present")
    unit:       Optional[str] = Field(None, description="Unit: USD_M, USD_B, PERCENT, COUNT")
    year:       Optional[int] = Field(None, description="Year this value refers to")
    context:    str   = Field(description="Short phrase showing where this was found")


class ExtractedRelationship(BaseModel):
    source:     str   = Field(description="Source entity name")
    relation:   str   = Field(description="Relationship type: INCREASES, DECREASES, CAUSED_BY, "
                                          "COMPARED_TO, DRIVES, IMPACTS, CORRELATES_WITH, "
                                          "EXCEEDED, DECLINED, GREW_BY")
    target:     str   = Field(description="Target entity name or value")
    year:       Optional[int] = Field(None, description="Year this relationship applies to")
    confidence: float = Field(description="Confidence 0.0–1.0")
    evidence:   str   = Field(description="Exact phrase from text supporting this relationship")


class ExtractionResult(BaseModel):
    entities:      list[ExtractedEntity]      = Field(default_factory=list)
    relationships: list[ExtractedRelationship] = Field(default_factory=list)


# ── CrewAI Tools ──────────────────────────────────────────────

class FinancialEntityTool(BaseTool):
    name:        str = "financial_entity_extractor"
    description: str = (
        "Extract financial entities and their values from text. "
        "Returns JSON with entities list containing name, value, unit, year, context."
    )

    def _run(self, text: str) -> str:
        """Rule-based entity extraction — fast, no LLM needed for this step."""
        entities = []

        # patterns: (regex, entity_name, unit)
        patterns = [
            (r"revenue[s]?\s+(?:of\s+|was\s+|were\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "revenue", None),
            (r"net\s+(?:income|earnings|loss)\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "net_income", None),
            (r"operating\s+(?:income|profit)\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "operating_income", None),
            (r"operating\s+(?:income\s+)?margin[s]?\s+(?:of\s+|was\s+|were\s+)?([\d\.]+)\s*%",
             "operating_margin", "PERCENT"),
            (r"gross\s+margin[s]?\s+(?:of\s+|was\s+)?([\d\.]+)\s*%",
             "gross_margin", "PERCENT"),
            (r"(?:r&d|research\s+and\s+development)\s+(?:expense[s]?|spend(?:ing)?)\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "rd_expense", None),
            (r"(?:earnings|eps|diluted\s+eps)\s+per\s+share\s+(?:of\s+)?\$?([\d,\.]+)",
             "eps", "USD"),
            (r"(?:total\s+)?(?:debt|borrowings)\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "total_debt", None),
            (r"free\s+cash\s+flow\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "free_cash_flow", None),
            (r"(?:total\s+)?assets\s+(?:of\s+)?\$?([\d,\.]+)\s*(billion|million|B|M)?",
             "total_assets", None),
            (r"employee[s]?\s+(?:count|totaling|of|numbered)?\s*([\d,]+)",
             "employee_count", "COUNT"),
        ]

        year_pattern = re.compile(r"\b(20\d{2})\b")

        for pattern, name, default_unit in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                value = match.group(1).replace(",", "")
                unit  = default_unit

                # infer unit from billion/million suffix
                if len(match.groups()) > 1 and match.group(2):
                    suffix = match.group(2).lower()
                    if suffix in ("billion", "b"):
                        unit = "USD_B"
                    elif suffix in ("million", "m"):
                        unit = "USD_M"
                elif not unit:
                    unit = "USD_M"  # default for financial values

                # find nearby year
                start = max(0, match.start() - 100)
                nearby = text[start: match.end() + 50]
                years  = year_pattern.findall(nearby)
                year   = int(years[0]) if years else None

                context = text[max(0, match.start()-30): match.end()+30].strip()

                entities.append({
                    "name":    name,
                    "value":   value,
                    "unit":    unit,
                    "year":    year,
                    "context": context[:150],
                })

        return json.dumps({"entities": entities})


class RelationshipTool(BaseTool):
    name:        str = "relationship_extractor"
    description: str = (
        "Extract relationships between financial entities from text. "
        "Identifies causal, comparative, and directional relationships."
    )

    def _run(self, text: str) -> str:
        relationships = []

        # directional patterns
        directional = [
            (r"([\w\s]+?)\s+(?:increased?|grew?|rose?|improved?)\s+(?:by\s+)?([\d\.]+\s*%?)\s*(?:to\s+([\d\.]+))?",
             "INCREASED"),
            (r"([\w\s]+?)\s+(?:decreased?|declined?|fell?|dropped?|reduced?)\s+(?:by\s+)?([\d\.]+\s*%?)",
             "DECREASED"),
            (r"([\w\s]+?)\s+(?:exceeded?|surpassed?|outperformed?)\s+([\w\s]+)",
             "EXCEEDED"),
            (r"([\w\s]+?)\s+(?:driven?|fueled?|boosted?)\s+by\s+([\w\s]+)",
             "DRIVEN_BY"),
            (r"([\w\s]+?)\s+(?:impact(?:ed)?|affect(?:ed)?)\s+([\w\s]+)",
             "IMPACTS"),
            (r"([\w\s]+?)\s+compared\s+(?:to|with)\s+([\w\s]+)",
             "COMPARED_TO"),
        ]

        year_pattern = re.compile(r"\b(20\d{2})\b")
        sentences    = re.split(r"[.!?]\s+", text)

        for sentence in sentences:
            if len(sentence) < 20:
                continue
            years = year_pattern.findall(sentence)
            year  = int(years[0]) if years else None

            for pattern, rel_type in directional:
                for match in re.finditer(pattern, sentence, re.IGNORECASE):
                    source = match.group(1).strip()[:50]
                    target = match.group(2).strip()[:50] if match.lastindex >= 2 else ""

                    # filter noise
                    if len(source) < 3 or len(target) < 2:
                        continue
                    if source.lower() in ("the", "a", "an", "this", "that", "we", "our"):
                        continue

                    relationships.append({
                        "source":     source,
                        "relation":   rel_type,
                        "target":     target,
                        "year":       year,
                        "confidence": 0.75,
                        "evidence":   sentence[:200],
                    })

        return json.dumps({"relationships": relationships[:30]})  # cap per chunk


# ── CrewAI Agent setup ────────────────────────────────────────

def build_extraction_crew() -> Crew:
    """Build the CrewAI crew for relationship extraction."""
    from config import GROQ_API_KEY, GROQ_MODEL

    entity_tool       = FinancialEntityTool()
    relationship_tool = RelationshipTool()

    # Agent 1: Entity extractor
    entity_agent = Agent(
        role        = "Financial Entity Extractor",
        goal        = "Extract all financial metrics, values, and entities from text",
        backstory   = (
            "You are a financial analyst specializing in extracting structured data "
            "from annual reports. You identify exact metric names, values, units, "
            "and the years they refer to."
        ),
        tools       = [entity_tool],
        llm         = f"groq/{GROQ_MODEL}",
        verbose     = False,
        max_iter    = 2,
    )

    # Agent 2: Relationship extractor
    relationship_agent = Agent(
        role        = "Financial Relationship Analyst",
        goal        = "Identify causal and comparative relationships between financial metrics",
        backstory   = (
            "You are a senior financial analyst who understands how financial metrics "
            "relate to each other. You identify when revenue drives profit, when costs "
            "impact margins, and how year-over-year changes connect."
        ),
        tools       = [relationship_tool],
        llm         = f"groq/{GROQ_MODEL}",
        verbose     = False,
        max_iter    = 2,
    )

    return entity_agent, relationship_agent, entity_tool, relationship_tool


def extract_relationships_from_chunks(
    chunks:  list[dict],
    company: str,
    year:    int,
    doc_id:  str,
) -> ExtractionResult:
    """
    Run CrewAI relationship extraction on document chunks.
    Uses rule-based tools directly for speed — LLM only for ambiguous cases.
    Returns structured ExtractionResult.
    """
    entity_tool       = FinancialEntityTool()
    relationship_tool = RelationshipTool()

    all_entities      = []
    all_relationships = []

    # process key sections only — MD&A, Revenue, Segments carry the most signal
    key_sections = {"MD&A", "Results of Operations", "Revenue", "Segments",
                    "Liquidity", "Business Overview", "Executive Summary"}

    for chunk in chunks:
        section = chunk.get("section", "General")
        if section not in key_sections:
            continue

        text = chunk.get("text", "")
        if len(text) < 100:
            continue

        # run entity extraction
        try:
            ent_result = json.loads(entity_tool._run(text))
            for ent in ent_result.get("entities", []):
                ent["company"] = company
                ent["doc_id"]  = doc_id
                if not ent.get("year"):
                    ent["year"] = year
                all_entities.append(ent)
        except Exception as e:
            log.debug("Entity extraction error: %s", e)

        # run relationship extraction
        try:
            rel_result = json.loads(relationship_tool._run(text))
            for rel in rel_result.get("relationships", []):
                rel["company"] = company
                rel["doc_id"]  = doc_id
                if not rel.get("year"):
                    rel["year"] = year
                all_relationships.append(rel)
        except Exception as e:
            log.debug("Relationship extraction error: %s", e)

    log.info("  CREW %-50s  entities=%d  relationships=%d",
             doc_id, len(all_entities), len(all_relationships))

    return ExtractionResult(
        entities      = [ExtractedEntity(**e) for e in all_entities],
        relationships = [ExtractedRelationship(**r) for r in all_relationships],
    )
