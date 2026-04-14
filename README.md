# Graph RAG — Financial Intelligence Engine

Longitudinal & Comparative Intelligence Engine using:
- **Neo4j** — knowledge graph (temporal chains, peer relationships)
- **Qdrant** — vector store (semantic chunk retrieval)
- **Groq llama-3.3-70b** — LLM generation
- **all-MiniLM-L6-v2** — embeddings
- **networkx + Plotly** — graph visualization

---

## Prerequisites

### 1. Install Neo4j Desktop (Windows)
- Download: https://neo4j.com/download/
- Create a new project → Add database → Local DBMS
- Set password → Start the database
- Default URI: `bolt://localhost:7687`

### 2. Install Qdrant (Windows)
```powershell
# Option A — Docker (recommended)
docker pull qdrant/qdrant
docker run -p 6333:6333 qdrant/qdrant

# Option B — download binary from https://github.com/qdrant/qdrant/releases
# Run: qdrant.exe
```

### 3. Get a Groq API key
- Sign up at https://console.groq.com
- Create an API key (free tier is sufficient)

---

## Setup

```powershell
# 1. Create virtual environment
python -m venv venv
.\venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
copy .env .env.local
# Edit .env with your keys:
#   GROQ_API_KEY=your_key
#   NEO4J_PASSWORD=your_password
#   EXTRACTED_DATA_DIR=path/to/your/extracted_data
```

---

## Data Layout

Place your Docling-extracted data in `EXTRACTED_DATA_DIR`:

```
data/processed/
  COCACOLA/
    COCACOLA_2022_10K/
      financial_intelligence.json
      raw_markdown.md
    COCACOLA_2021_10K/
      ...
  APPLE/
    APPLE_2022_10K/
      ...
```

---

## Usage

### Step 1 — Index everything
```powershell
python run.py index
```
This parses all documents, embeds chunks into Qdrant, builds the
Neo4j knowledge graph, and wires temporal + peer relationships.
Run once. Resume-safe if interrupted.

### Step 2 — Query (interactive CLI)
```powershell
python run.py query
```

Example queries:
```
Query > Trace Coca-Cola's operating margin from 2015 to 2022
Query > Compare Apple and Amazon R&D spending over the last 5 years
Query > Identify the year 3M shifted its primary business focus
Query > summary      ← prints graph node counts
Query > viz          ← opens full graph in browser
Query > quit
```

### Step 3 — Visualize graph
```powershell
# Full knowledge graph (all companies)
python run.py visualize

# Single company subgraph
python run.py visualize COCACOLA
python run.py visualize APPLE
```
Opens an interactive HTML graph in your browser.
- Green nodes = Company
- Purple nodes = Metric / Segment
- Coral nodes = Event
- Gray nodes = Chunk / Filing

### Step 4 — REST API (optional)
```powershell
python run.py api
# Swagger UI: http://localhost:8000/docs
```

API endpoints:
```
POST /api/v1/query                          → run a query
GET  /api/v1/graph/summary                  → node counts
GET  /api/v1/graph/temporal?company=APPLE&metric=revenue&year_from=2018&year_to=2023
GET  /api/v1/graph/peers?companies=APPLE,AMAZON&metric=revenue
GET  /api/v1/graph/segments?company=3M
GET  /api/v1/visualize/full                 → generate full graph HTML
GET  /api/v1/visualize/company?company=APPLE
```

---

## Project Structure

```
graph_rag/
├── config.py                   ← settings from .env
├── run.py                      ← single entry point
├── requirements.txt
├── .env                        ← your keys go here
│
├── ingestion/
│   └── parser.py               ← reads .json + .md per document
│
├── indexing/
│   ├── embedder.py             ← BAAI/bge-large-en-v1.5
│   ├── qdrant_store.py         ← vector upsert + hybrid search
│   ├── graph_store.py          ← Neo4j builder + Cypher queries
│   └── pipeline.py             ← orchestrates full indexing
│
├── retrieval/
│   └── context_builder.py      ← merges graph + vector into prompt
│
├── agents/
│   ├── router.py               ← intent classifier
│   ├── groq_client.py          ← Groq LLM wrapper
│   └── graph_rag_agent.py      ← main agent (temporal/peer/hybrid)
│
├── visualization/
│   └── graph_viz.py            ← PyVis HTML + Plotly charts
│
└── api/
    ├── main.py                 ← FastAPI app
    └── routes.py               ← all endpoints
```

---

## Graph Schema

```
(:Company)-[:FILED]->(:Filing)
(:Company)-[:HAS_METRIC {year}]->(:Metric)
(:Company)-[:HAS_SEGMENT {year}]->(:Segment)
(:Company)-[:COMPETES_WITH]->(:Company)
(:Filing)-[:CONTAINS]->(:Metric)
(:Filing)-[:REPORTS]->(:Segment)
(:Filing)-[:MENTIONS]->(:Event)
(:Filing)-[:HAS_CHUNK]->(:Chunk)
(:Metric)-[:NEXT_PERIOD]->(:Metric)    ← temporal chain
(:Metric)-[:SOURCED_FROM]->(:Chunk)
```
## Output Screenshots

<img width="1365" height="598" alt="image" src="https://github.com/user-attachments/assets/6969e2d2-6470-40e4-be2c-24a3bebfadd3" />
<img width="1365" height="599" alt="image" src="https://github.com/user-attachments/assets/1a284276-35ea-445a-98bf-a024bc3a3dfb" />
<img width="1363" height="607" alt="image" src="https://github.com/user-attachments/assets/177dc4fe-11de-478f-9e88-ca330fda516a" />
<img width="1365" height="599" alt="image" src="https://github.com/user-attachments/assets/17d840a5-c327-4fdd-ae7d-c5017145ebc7" />
<img width="1360" height="602" alt="image" src="https://github.com/user-attachments/assets/babb9351-78a6-4868-b692-659a2badb1a4" />






