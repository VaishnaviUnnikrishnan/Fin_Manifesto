# ===============================================================
# 🔧 STEP 1: Install dependencies (run once)
# ===============================================================
# !pip install -q docling torch torchvision

# ===============================================================
# 📤 STEP 2: Upload all your PDFs to Colab, then run this script
# ===============================================================

import json
import re
import shutil
import torch
from pathlib import Path

from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    AcceleratorOptions,
    AcceleratorDevice,
)

# ===============================
# MOUNT GOOGLE DRIVE
# ===============================
from google.colab import drive
drive.mount("/content/drive")

# ===============================
# GPU CHECK
# ===============================
if torch.cuda.is_available():
    print(f"✅ GPU Detected: {torch.cuda.get_device_name(0)}")
    print(f"   VRAM: {round(torch.cuda.get_device_properties(0).total_memory / 1e9, 2)} GB")
    DEVICE = AcceleratorDevice.CUDA
else:
    print("⚠️ No GPU found — falling back to CPU")
    DEVICE = AcceleratorDevice.CPU

# ===============================================================
# ⚙️  CONFIG — Edit this section only
# ===============================================================
COMPANY_NAME = "BOSTON"   # Used for folder naming

PDF_FILES = [
    "/content/BOSTONPROPERTIES_2015_10K.pdf"
]
# ===============================================================

# ── Local scratch dir ─────────────────────────────────────────
local_base = Path(f"/content/{COMPANY_NAME}_batch")
local_base.mkdir(exist_ok=True)

# ── Google Drive destination ──────────────────────────────────
drive_out = Path(f"/content/drive/My Drive/{COMPANY_NAME}")
drive_out.mkdir(parents=True, exist_ok=True)
print(f"📁 Drive folder ready: {drive_out}\n")

# ===============================
# PIPELINE OPTIONS (shared)
# ===============================
accelerator_options = AcceleratorOptions(num_threads=4, device=DEVICE)

pipeline_options = PdfPipelineOptions()
pipeline_options.accelerator_options = accelerator_options
pipeline_options.do_ocr = False
pipeline_options.do_table_structure = True
pipeline_options.do_picture_classification = False
pipeline_options.do_picture_description = False
pipeline_options.generate_page_images = False
pipeline_options.generate_picture_images = False

converter = DocumentConverter(
    format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
)

# ===============================
# EXTRACTION FUNCTION
# ===============================
def extract_financial_json(markdown_text):
    data = {
        "company": "",
        "year": "",
        "report_type": "",
        "currency": "",
        "financials": {
            "revenue": None,
            "net_income": None,
            "operating_income": None,
            "eps": None,
            "total_assets": None,
            "total_liabilities": None,
            "total_equity": None,
            "total_debt": None,
            "cash_and_equivalents": None,
            "operating_cash_flow": None,
            "free_cash_flow": None,
        },
        "risks": {"main_risks": []},
        "esg": {"employee_count": None},
        "management_tone": {"sentiment": "neutral", "justification": ""},
    }

    text_lower = markdown_text.lower()

    def find_int(pattern, text, flags=re.I):
        m = re.search(pattern, text, flags)
        if not m:
            return None
        try:
            return int(m.group(1).replace(",", "").replace("$", "").strip())
        except (ValueError, AttributeError):
            return None

    def find_float(pattern, text, flags=re.I):
        m = re.search(pattern, text, flags)
        if not m:
            return None
        try:
            return float(m.group(1).replace(",", "").strip())
        except (ValueError, AttributeError):
            return None

    def find_str(pattern, text, flags=re.I):
        m = re.search(pattern, text, flags)
        return m.group(1) if m else ""

    for pattern in [
        r"(the\s+coca[\-\s]cola\s+company)",
        r"(coca[\-\s]cola[^,\n]*)",
        r"(activision\s*blizzard[^,\n]*)",
        r"(3m\s+company|3m\s+co\.)",
    ]:
        val = find_str(pattern, markdown_text)
        if val:
            data["company"] = val.strip()
            break

    for pattern in [
        r"fiscal\s+year\s+ended[^\d]*(\d{4})",
        r"for\s+the\s+year\s+ended[^\d]*(\d{4})",
        r"annual\s+report[^\d]*(\d{4})",
        r"(\d{4})\s+annual\s+report",
        r"december\s+31,?\s+(\d{4})",
    ]:
        val = find_str(pattern, markdown_text)
        if val:
            data["year"] = val.strip()
            break

    data["report_type"] = "10-K" if "10-k" in text_lower else ("10-Q" if "10-q" in text_lower else "")
    if any(x in text_lower for x in ["usd", "u.s. dollars", "dollars in millions", "in millions"]):
        data["currency"] = "USD"

    data["financials"]["revenue"] = (
        find_int(r"net\s+revenues?\s*[\$\|]?\s*([\d,]+)", markdown_text)
        or find_int(r"total\s+net\s+revenues?\s*[\$\|]?\s*([\d,]+)", markdown_text)
        or find_int(r"net\s+sales\s*[\$\|]?\s*([\d,]+)", markdown_text)
    )
    data["financials"]["net_income"] = (
        find_int(r"net\s+income\s+attributable[^\n]*\s*[\$\|]?\s*([\d,]+)", markdown_text)
        or find_int(r"net\s+income\s*[\$\|]?\s*([\d,]+)", markdown_text)
    )
    data["financials"]["operating_income"] = find_int(
        r"(?:total\s+)?operating\s+income\s*[\$\|]?\s*([\d,]+)", markdown_text
    )
    data["financials"]["eps"] = (
        find_float(r"diluted\s+(?:net\s+)?(?:income|earnings)\s+per\s+(?:common\s+)?share\s*[\$\|]?\s*([\d.]+)", markdown_text)
        or find_float(r"earnings\s+per\s+(?:diluted\s+)?share\s*[\$\|]?\s*([\d.]+)", markdown_text)
        or find_float(r"diluted\s+eps\s*[\$\|]?\s*([\d.]+)", markdown_text)
    )
    data["financials"]["total_assets"] = find_int(r"total\s+assets\s*[\$\|]?\s*([\d,]+)", markdown_text)
    data["financials"]["total_liabilities"] = find_int(r"total\s+liabilities\s*[\$\|]?\s*([\d,]+)", markdown_text)
    data["financials"]["total_equity"] = (
        find_int(r"total\s+(?:shareholders?|stockholders?)[\'\s]*equity\s*[\$\|]?\s*([\d,]+)", markdown_text)
        or find_int(r"total\s+equity\s*[\$\|]?\s*([\d,]+)", markdown_text)
    )
    data["financials"]["cash_and_equivalents"] = find_int(
        r"cash\s+and\s+cash\s+equivalents\s*[\$\|]?\s*([\d,]+)", markdown_text
    )
    data["financials"]["operating_cash_flow"] = find_int(
        r"net\s+cash\s+(?:provided\s+by|from)\s+operating\s+activities\s*[\$\|]?\s*([\d,]+)", markdown_text
    )
    data["esg"]["employee_count"] = find_int(
        r"approximately\s*([\d,]+)\s*(?:full[\-\s]?time\s+)?employees", markdown_text
    )

    risk_section = re.search(
        r"Item\s+1A\.?\s*Risk\s+Factors(.*?)(?=Item\s+[23][\.\s])",
        markdown_text, re.S | re.I
    )
    if risk_section:
        lines = [l.strip() for l in risk_section.group(1).split("\n") if len(l.strip()) > 40]
        data["risks"]["main_risks"] = lines[:10]

    positive_words = ["pleased", "strong", "improved", "growth", "successfully", "record", "exceeded", "momentum", "opportunity"]
    negative_words = ["decline", "challenging", "difficult", "decreased", "loss", "headwinds", "uncertainty", "risk", "impairment"]
    pos_count = sum(1 for w in positive_words if w in text_lower)
    neg_count = sum(1 for w in negative_words if w in text_lower)

    if pos_count > neg_count:
        data["management_tone"] = {"sentiment": "positive", "justification": f"{pos_count} positive vs {neg_count} negative keywords."}
    elif neg_count > pos_count:
        data["management_tone"] = {"sentiment": "negative", "justification": f"{neg_count} negative vs {pos_count} positive keywords."}
    else:
        data["management_tone"] = {"sentiment": "neutral", "justification": "Balanced or inconclusive tone."}

    return data


# ===============================
# BATCH PROCESSING LOOP
# ===============================
all_results   = {}   # combined summary across all docs
failed_pdfs   = []

print(f"📦 Processing {len(PDF_FILES)} PDFs for {COMPANY_NAME}...\n")
print("=" * 60)

for pdf_path_str in PDF_FILES:
    pdf_path = Path(pdf_path_str)
    print(f"\n📄 [{PDF_FILES.index(pdf_path_str)+1}/{len(PDF_FILES)}] {pdf_path.name}")

    if not pdf_path.exists():
        print(f"   ⚠️  Skipping — file not found: {pdf_path}")
        failed_pdfs.append(str(pdf_path))
        continue

    try:
        # ── Convert ──────────────────────────────────────────
        print("   🚀 Converting...")
        result       = converter.convert(str(pdf_path))
        doc          = result.document
        markdown_text = doc.export_to_markdown()
        full_dict    = doc.export_to_dict()
        print("   ✅ Conversion done")

        # ── Per-doc local output dir ──────────────────────────
        doc_dir = local_base / pdf_path.stem
        doc_dir.mkdir(exist_ok=True)

        (doc_dir / "raw_markdown.md").write_text(markdown_text, encoding="utf-8")
        (doc_dir / "raw_full.json").write_text(
            json.dumps(full_dict, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # ── Extract financials ────────────────────────────────
        structured = extract_financial_json(markdown_text)
        year_key   = structured.get("year") or pdf_path.stem   # fallback to filename

        fin_json_path = doc_dir / "financial_intelligence.json"
        with open(fin_json_path, "w", encoding="utf-8") as f:
            json.dump(structured, f, indent=2, ensure_ascii=False)

        all_results[year_key] = structured
        print(f"   📊 Extracted | Year: {structured['year']} | Revenue: {structured['financials']['revenue']}")

        # ── Copy to Drive (per-doc subfolder) ────────────────
        drive_doc_dir = drive_out / pdf_path.stem
        drive_doc_dir.mkdir(parents=True, exist_ok=True)

        for fname in ["raw_markdown.md", "financial_intelligence.json"]:
            shutil.copy2(doc_dir / fname, drive_doc_dir / fname)

        print(f"   ☁️  Saved to Drive: {drive_doc_dir}")

    except Exception as e:
        print(f"   ❌ Error processing {pdf_path.name}: {e}")
        failed_pdfs.append(str(pdf_path))

# ===============================
# SAVE COMBINED SUMMARY JSON
# ===============================
print("\n" + "=" * 60)
summary_path = local_base / f"{COMPANY_NAME}_all_years_summary.json"
with open(summary_path, "w", encoding="utf-8") as f:
    json.dump(all_results, f, indent=2, ensure_ascii=False)

shutil.copy2(summary_path, drive_out / summary_path.name)
print(f"📦 Combined summary saved → {drive_out / summary_path.name}")

if failed_pdfs:
    print(f"\n⚠️  {len(failed_pdfs)} file(s) failed or were skipped:")
    for f in failed_pdfs:
        print(f"   • {f}")

print(f"\n✅ Done! Processed {len(all_results)}/{len(PDF_FILES)} PDFs successfully.")
print(f"📁 Drive location: {drive_out}")


