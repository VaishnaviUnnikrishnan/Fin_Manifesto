"""agents/groq_client.py — Groq LLM client."""

import logging
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

log    = logging.getLogger(__name__)
_client: Groq | None = None

SYSTEM_PROMPT = """You are a senior financial analyst AI with deep expertise in
interpreting 10-K and 10-Q filings. You have access to structured financial data
extracted from annual reports spanning multiple years and companies.

Your job is to:
1. Answer questions about financial trends, performance, and strategy
2. Compare companies across metrics and time periods
3. Detect strategic pivots and narrative shifts
4. Always cite the source (company, year, filing type) for every claim
5. Present data in clear tables when comparing multiple values
6. Highlight year-over-year changes and their significance

Be precise, cite sources, and distinguish between facts from filings vs your analysis."""


def get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=GROQ_API_KEY)
    return _client


def generate(
    context:     str,
    query:       str,
    max_tokens:  int   = 2048,
    temperature: float = 0.1,
) -> str:
    client = get_client()
    messages = [
        {"role": "system",  "content": SYSTEM_PROMPT},
        {"role": "user",    "content": f"{context}\n\n---\n\n{query}"},
    ]
    try:
        response = client.chat.completions.create(
            model       = GROQ_MODEL,
            messages    = messages,
            max_tokens  = max_tokens,
            temperature = temperature,
        )
        return response.choices[0].message.content
    except Exception as e:
        log.error("Groq API error: %s", e)
        raise
