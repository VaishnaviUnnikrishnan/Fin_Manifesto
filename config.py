"""config.py — loads .env and exposes typed settings."""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Groq ─────────────────────────────────────────────────────
GROQ_API_KEY  = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL    = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# ── Qdrant ───────────────────────────────────────────────────
QDRANT_HOST       = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT       = int(os.getenv("QDRANT_PORT", "6333"))
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "financial_chunks")

# ── Neo4j ────────────────────────────────────────────────────
NEO4J_URI      = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER     = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

# ── Embedding ────────────────────────────────────────────────
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-large-en-v1.5")
EMBEDDING_DIM   = int(os.getenv("EMBEDDING_DIM", "1024"))

# ── Paths ────────────────────────────────────────────────────
EXTRACTED_DATA_DIR = Path(os.getenv("EXTRACTED_DATA_DIR", "data/processed"))
