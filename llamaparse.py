# ===============================================================
# 🔧 LlamaParse Version for 3M 2015 10-K PDF
# ===============================================================
# Install dependencies (run once)
# !pip install -q llama-parse llama-index llama-index-llms-openai  # or use Groq/Llama3 if you prefer open models

import json
import re
import os
from pathlib import Path
from llama_parse import LlamaParse

# ===============================
# CONFIG
# ===============================
PDF_PATH = "/content/3M_2015_10K.pdf"   # <-- Update with your uploaded PDF name
output_dir = Path("/content/3M_2015_output")
output_dir.mkdir(exist_ok=True)

if not os.path.exists(PDF_PATH):
    raise FileNotFoundError(f"❌ PDF not found at {PDF_PATH}. Upload it first!")

print(f"📄 Processing: {PDF_PATH}")

# ===============================
# LLAMA PARSE SETUP
# ===============================
# Get your API key from https://cloud.llamaindex.ai/
# Set it as environment variable or paste here
os.environ["LLAMA_CLOUD_API_KEY"] = "your_llama_cloud_api_key_here"   # ← CHANGE THIS

parser = LlamaParse(
    result_type="markdown",           # or "text"
    parsing_instruction="This is a 2015 10-K annual report for 3M Company. Extract all financial tables, key metrics, risk factors, and management discussion accurately. Preserve tables in markdown format.",
    skip_diagonal_text=True,
    invalidate_cache=False,
    do_not_unroll_columns=False,
    # You can add more options like premium_mode=True for better accuracy (paid)
)

print("🚀 Starting LlamaParse conversion...")
documents = parser.load_data(PDF_PATH)

# Combine all parsed pages into one markdown string
markdown_text = "\n\n".join([doc.text for doc in documents])

print("✅ Parsing complete!")

# Save raw markdown
(output_dir / "raw_markdown.md").write_text(markdown_text, encoding="utf-8")
print(f"📄 Raw markdown saved to {output_dir / 'raw_markdown.md'}")

# ===============================
# FINANCIAL EXTRACTION (Improved Regex + Logic)
# ===============================
def extract_financial_json(markdown_text: str):
    data = {
        "company": "3M Company",
        "year": "2015",
        "report_type": "10-K",
        "currency": "USD (in millions)",
        "financials": {
            "revenue": None,           # Net Sales
            "net_income": None,
            "operating_income": None,
            "eps": None,
            "total_assets": None,
            "total_liabilities": None,
            "total_equity": None,
            "total_debt": None,
            "cash_and_equivalents": None,
            "operating_cash_flow": None,
            "free_cash_flow": None
        },
        "risks": {"main_risks": []},
        "esg": {"employee_count": None},
        "management_tone": {"sentiment": "neutral", "justification": ""}
    }

    text_lower = markdown_text.lower()

    # Revenue / Net Sales
    rev_match = re.search(r"net sales.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if rev_match:
        data["financials"]["revenue"] = int(rev_match.group(1).replace(",", ""))

    # Net Income
    ni_match = re.search(r"net income attributable to 3m.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if ni_match:
        data["financials"]["net_income"] = int(ni_match.group(1).replace(",", ""))

    # Operating Income
    op_match = re.search(r"operating income.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if op_match:
        data["financials"]["operating_income"] = int(op_match.group(1).replace(",", ""))

    # EPS (diluted)
    eps_match = re.search(r"earnings per (?:share|diluted).*?\$?([\d.]+)", markdown_text, re.I | re.S)
    if eps_match:
        data["financials"]["eps"] = float(eps_match.group(1))

    # Total Assets
    assets_match = re.search(r"total assets.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if assets_match:
        data["financials"]["total_assets"] = int(assets_match.group(1).replace(",", ""))

    # Total Liabilities (approximate)
    liab_match = re.search(r"total liabilities.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if liab_match:
        data["financials"]["total_liabilities"] = int(liab_match.group(1).replace(",", ""))

    # Cash & Equivalents
    cash_match = re.search(r"cash and cash equivalents.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if cash_match:
        data["financials"]["cash_and_equivalents"] = int(cash_match.group(1).replace(",", ""))

    # Operating Cash Flow
    ocf_match = re.search(r"net cash provided by operating activities.*?\$?([\d,]+)", markdown_text, re.I | re.S)
    if ocf_match:
        data["financials"]["operating_cash_flow"] = int(ocf_match.group(1).replace(",", ""))

    # Employee Count
    emp_match = re.search(r"employed approximately ([\d,]+) people|employees", markdown_text, re.I)
    if emp_match:
        data["esg"]["employee_count"] = int(emp_match.group(1).replace(",", ""))

    # Risk Factors (Item 1A)
    risk_section = re.search(r"Item 1A\.?\s*Risk Factors(.*?)(?=Item 2|Item 3|\Z)", markdown_text, re.S | re.I)
    if risk_section:
        risks_text = risk_section.group(1)
        # Take longer paragraphs as main risks
        lines = [line.strip() for line in risks_text.split("\n") if len(line.strip()) > 50]
        data["risks"]["main_risks"] = lines[:8]  # limit to top risks

    # Simple Tone Analysis
    positive = ["strong", "growth", "improved", "record", "exceeded", "pleased"]
    negative = ["decline", "challenging", "difficult", "decreased", "headwinds", "adverse"]
    pos_count = sum(1 for w in positive if w in text_lower)
    neg_count = sum(1 for w in negative if w in text_lower)

    if pos_count > neg_count + 2:
        data["management_tone"]["sentiment"] = "positive"
        data["management_tone"]["justification"] = f"More positive language detected ({pos_count} vs {neg_count})"
    elif neg_count > pos_count + 2:
        data["management_tone"]["sentiment"] = "negative"
        data["management_tone"]["justification"] = f"More cautious/negative language detected ({neg_count} vs {pos_count})"
    else:
        data["management_tone"]["sentiment"] = "neutral"
        data["management_tone"]["justification"] = "Balanced tone in MD&A"

    return data

# ===============================
# RUN EXTRACTION
# ===============================
structured_data = extract_financial_json(markdown_text)

with open(output_dir / "financial_intelligence.json", "w", encoding="utf-8") as f:
    json.dump(structured_data, f, indent=2, ensure_ascii=False)

print("✅ Financial intelligence extraction complete!")
print("📂 Outputs saved to:", output_dir)
print("\n📊 Preview of extracted data:")
print(json.dumps(structured_data, indent=2))

# ===============================
# DOWNLOAD (Colab only)
# ===============================
try:
    from google.colab import files
    files.download(str(output_dir / "financial_intelligence.json"))
    files.download(str(output_dir / "raw_markdown.md"))
except ImportError:
    print("✅ Files saved locally. Download manually if needed.")