"""
indexing/pipeline.py
────────────────────────────────────────────────────────────────
Runs full indexing pipeline — one document at a time.
Parse → embed → upsert Qdrant → ingest Neo4j → release memory.
Never holds all 368 documents in RAM simultaneously.
────────────────────────────────────────────────────────────────
"""

import gc
import json
import logging
from pathlib import Path

from config import EXTRACTED_DATA_DIR
from ingestion.parser import parse_doc_folder, FILENAME_RE
from indexing.qdrant_store import upsert_documents, ensure_collection, get_client
from indexing.graph_store import (
    get_driver, create_constraints, ingest_document,
    build_temporal_chains, build_peer_relationships,
    get_graph_summary, store_dynamic_relationships,
)

logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt= "%H:%M:%S",
)
log = logging.getLogger(__name__)

PROGRESS_FILE = Path("data/processed/index_progress.json")


def load_progress() -> set:
    """Load set of already-indexed doc_ids — resume support."""
    if PROGRESS_FILE.exists():
        try:
            return set(json.loads(PROGRESS_FILE.read_text()))
        except Exception:
            pass
    return set()


def save_progress(done: set) -> None:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(list(done)))


def _store_markdown_metrics(
    driver:    object,
    metrics:   list,
    company:   str,
    doc_id:    str,
) -> None:
    """Write markdown-extracted metrics to Neo4j as Metric nodes."""
    if not metrics:
        return
    with driver.session() as s:
        for i, m in enumerate(metrics):
            metric_id = f"{doc_id}_md_metric_{i}"
            s.run("""
                MERGE (met:Metric {metric_id: $mid})
                SET met.name    = $name,
                    met.value   = $value,
                    met.unit    = $unit,
                    met.year    = $year,
                    met.quarter = $quarter,
                    met.company = $company,
                    met.source  = 'markdown'
            """, mid=metric_id,
                 name=m.name,
                 value=str(m.value),
                 unit=m.unit,
                 year=m.year,
                 quarter=m.quarter or "",
                 company=company.upper())

            # link to company
            s.run("""
                MATCH (c:Company {name: $company})
                MATCH (met:Metric {metric_id: $mid})
                MERGE (c)-[:HAS_METRIC {year: $year}]->(met)
            """, company=company.upper(),
                 mid=metric_id,
                 year=m.year)

    log.info("  → stored %d markdown metrics for %s", len(metrics), doc_id)


def find_doc_folders(base_dir: Path) -> list[Path]:
    """Find all valid document folders without loading any content."""
    from ingestion.parser import FILENAME_RE, FILENAME_RE_ALT
    folders = []
    for item in sorted(base_dir.rglob("*")):
        if not item.is_dir():
            continue
        has_json = (item / "financial_intelligence.json").exists()
        has_md   = (item / "raw_markdown.md").exists()
        if not (has_json or has_md):
            continue
        # accept if either pattern matches
        if FILENAME_RE.match(item.name) or FILENAME_RE_ALT.match(item.name):
            folders.append(item)
        else:
            log.warning("Skipping (name mismatch): %s", item.name)
    return folders


def run(data_dir: Path = EXTRACTED_DATA_DIR) -> None:
    log.info("═" * 60)
    log.info("GRAPH RAG INDEXING PIPELINE")
    log.info("═" * 60)

    # ── discover all folders first (no content loaded yet) ────
    log.info("Scanning for document folders in %s", data_dir)
    folders = find_doc_folders(data_dir)
    if not folders:
        log.error("No documents found. Check EXTRACTED_DATA_DIR in .env")
        return
    log.info("Found %d document folders.", len(folders))

    # ── resume support ────────────────────────────────────────
    done_ids = load_progress()
    remaining = [f for f in folders if f.name not in done_ids]
    if done_ids:
        log.info("Resuming — %d already indexed, %d remaining",
                 len(done_ids), len(remaining))

    # ── initialise connections once ───────────────────────────
    log.info("Pre-loading embedding model (once)...")
    from indexing.embedder import get_model
    get_model()  # loads and caches — never reloads again
    log.info("Embedding model ready.")

    qdrant = get_client()
    ensure_collection(qdrant)

    driver = get_driver()
    create_constraints(driver)

    succeeded = len(done_ids)
    failed    = 0
    total     = len(folders)

    # ── process ONE document at a time ────────────────────────
    for i, folder in enumerate(remaining, 1):
        abs_i = succeeded + i
        log.info("[%d/%d]  Indexing %s", abs_i, total, folder.name)

        try:
            # 1. parse (streams markdown — low RAM)
            doc = parse_doc_folder(folder)
            if doc is None:
                failed += 1
                continue

            # 2. embed + upsert into Qdrant
            upsert_documents([doc])

            # 3. ingest structured data into Neo4j
            ingest_document(driver, doc)

            # 4. markdown metric extraction — fills gaps from JSON nulls
            md_path = folder / "raw_markdown.md"
            if md_path.exists():
                try:
                    from agents.markdown_extractor import extract_metrics_from_markdown
                    md_metrics = extract_metrics_from_markdown(
                        md_path  = md_path,
                        doc_year = doc.year,
                        quarter  = doc.quarter,
                        doc_id   = doc.doc_id,
                    )
                    # write extracted metrics to Neo4j
                    _store_markdown_metrics(
                        driver, md_metrics, doc.company, doc.doc_id
                    )
                except Exception as md_err:
                    log.warning("Markdown extraction failed for %s: %s",
                                folder.name, md_err)

            # 5. CrewAI relationship extraction
            try:
                from agents.relationship_agent import extract_relationships_from_chunks
                chunks_as_dicts = [
                    {"text": c.text, "section": c.section}
                    for c in doc.chunks
                ]
                rel_result = extract_relationships_from_chunks(
                    chunks  = chunks_as_dicts,
                    company = doc.company,
                    year    = doc.year,
                    doc_id  = doc.doc_id,
                )
                store_dynamic_relationships(
                    driver, rel_result, doc.company, doc.doc_id
                )
            except Exception as rel_err:
                log.warning("Relationship extraction skipped for %s: %s",
                            folder.name, rel_err)

            # 6. release memory
            del doc
            gc.collect()

            done_ids.add(folder.name)
            succeeded += 1

            # save progress every 10 docs
            if succeeded % 10 == 0:
                save_progress(done_ids)
                log.info("Progress saved (%d/%d done)", succeeded, total)

        except MemoryError:
            log.error("MemoryError on %s — skipping", folder.name)
            failed += 1
            gc.collect()

        except Exception as exc:
            log.error("Failed %s → %s", folder.name, exc)
            failed += 1

    save_progress(done_ids)

    # ── wire graph relationships ──────────────────────────────
    log.info("Building temporal chains and peer relationships...")
    build_temporal_chains(driver)
    build_peer_relationships(driver)
    driver.close()

    # ── summary ───────────────────────────────────────────────
    driver  = get_driver()
    summary = get_graph_summary(driver)
    driver.close()

    log.info("═" * 60)
    log.info("INDEXING COMPLETE — succeeded=%d  failed=%d", succeeded, failed)
    log.info("Graph: %s", summary)
    log.info("═" * 60)


if __name__ == "__main__":
    run()

