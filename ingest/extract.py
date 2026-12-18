from pathlib import Path
import fitz  # PyMuPDF


def extract_pdfs(pdf_dir: str = "data/pdfs") -> list[dict]:
    """
    Read all PDF files from `pdf_dir` and extract text from every page.

    Returns a list of dictionaries with:
        - filename: Name of the PDF file
        - page_number: 1-based page number
        - text: Exact extracted text from the page
    """
    pdf_folder = Path(pdf_dir)
    if not pdf_folder.exists() or not pdf_folder.is_dir():
        print(f"Directory not found: {pdf_folder}")
        return []

    pdf_files = sorted(
        file for file in pdf_folder.iterdir()
        if file.is_file() and file.suffix.lower() == ".pdf"
    )

    extracted_pages = []
    processed_pdfs = 0
    failed_pdfs = 0
    total_pages = 0
    empty_pages = 0

    for pdf_path in pdf_files:
        try:
            with fitz.open(pdf_path) as doc:
                processed_pdfs += 1
                for page_number, page in enumerate(doc, start=1):
                    total_pages += 1
                    text = page.get_text("text")

                    if not text.strip():
                        empty_pages += 1
                        continue

                    extracted_pages.append(
                        {
                            "filename": pdf_path.name,
                            "page_number": page_number,
                            "text": text,
                        }
                    )
        except Exception as exc:
            failed_pdfs += 1
            print(f"Warning: Could not read '{pdf_path.name}' ({exc})")

    print("\n--- PDF Extraction Summary ---")
    print(f"PDFs found:      {len(pdf_files)}")
    print(f"PDFs processed:  {processed_pdfs}")
    print(f"PDFs failed:     {failed_pdfs}")
    print(f"Total pages:     {total_pages}")
    print(f"Empty pages:     {empty_pages}")
    print(f"Extracted pages: {len(extracted_pages)}")

    return extracted_pages


if __name__ == "__main__":
    extract_pdfs()
