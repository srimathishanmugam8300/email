import logging
import sys
import os
from typing import List, Dict, Any

try:
    from openpyxl import load_workbook
except Exception:
    load_workbook = None  # Graceful fallback if dependency missing

def setup_logging(log_level=logging.INFO):
    """Configure logging for the application."""
    
    # Create logs directory if it doesn't exist
    log_dir = "logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(os.path.join(log_dir, "app.log"))
        ]
    )
    logging.info("Logging initialized.")


def load_company_data_from_excel(path: str) -> str:
    """Load company/product details from an Excel sheet to enrich the AI prompt.

    Expected sheet format (row 1 as headers):
        Product, Category, Product ID, Price, Warranty, Delivery, Notes

    Returns a newline-joined summary string the prompt can embed. If the file
    is missing or openpyxl is not available, an empty string is returned so the
    caller can fall back to default knowledge.
    """
    if not path or not os.path.exists(path):
        return ""

    if load_workbook is None:
        return ""  # Dependency missing; avoid raising inside email loop

    try:
        workbook = load_workbook(path, data_only=True)
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            return ""

        headers = [str(h).strip() if h is not None else "" for h in rows[0]]
        data_rows: List[Dict[str, Any]] = []

        for row in rows[1:]:
            if not any(row):
                continue
            entry = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            data_rows.append(entry)

        if not data_rows:
            return ""

        summaries: List[str] = []
        for entry in data_rows:
            parts = []
            for key in ["Product", "Category", "Product ID", "Price", "Warranty", "Delivery", "Notes"]:
                val = entry.get(key)
                if val is None or str(val).strip() == "":
                    continue
                parts.append(f"{key}: {val}")
            if parts:
                summaries.append(" | ".join(parts))

        return "\n".join(summaries)

    except Exception:
        return ""
