from pathlib import Path

import fitz
import pandas as pd

from pathlib import Path
from pypdf import PdfReader



"""

# for table format files
import pdfplumber
import pandas as pd


all_rows = []

with pdfplumber.open("input.pdf") as pdf:
    for page_no, page in enumerate(pdf.pages, start=1):
        tables = page.extract_tables()

        for table_no, table in enumerate(tables, start=1):
            if not table or len(table) < 2:
                continue

            headers = table[0]

            for row in table[1:]:
                record = dict(zip(headers, row))
                record["page_no"] = page_no
                record["table_no"] = table_no
                all_rows.append(record)

df = pd.DataFrame(all_rows)
df.to_csv("extracted_tables.csv", index=False, encoding="utf-8-sig")
"""




def extract_pdf_dir(folder_path: str) -> dict:
    # 1. Define the directory containing your PDFs
    pdf_dir = Path(folder_path)

    # 2. Find all PDF files in the directory
    pdf_files = pdf_dir.glob("*.pdf")

    # 3. Loop through each file and extract text
    for pdf_path in pdf_files:
        print(f"--- Reading: {pdf_path.name} ---")
        
        try:
            reader = PdfReader(pdf_path)
            
            # Loop through every page in the current PDF
            for page_num, page in enumerate(reader.pages, start=1):
                text = page.extract_text()
                if text:
                    print(f"[Page {page_num}]\n{text[:20]}...") # Prints first 20 characters
                    
        except Exception as e:
            print(f"Error reading {pdf_path.name}: {e}")




def extract_pages(pdf_path: str) -> pd.DataFrame:
    
    rows = []

    with fitz.open(pdf_path) as document:
        for page_index, page in enumerate(document):
            text = page.get_text("text").strip()

            rows.append(
                {
                    "page_no": page_index + 1,
                    "raw_text": text,
                    "review_required": not bool(text),
                }
            )

    return pd.DataFrame(rows)


pdf_path = "input.pdf"
output_path = "pages.csv"

df = extract_pages(pdf_path)
df.to_csv(output_path, index=False, encoding="utf-8-sig")

print(f"Saved {len(df)} pages to {output_path}")