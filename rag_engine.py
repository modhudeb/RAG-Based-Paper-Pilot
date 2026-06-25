from PyPDF2 import PdfReader



# Loading PDF and extracting text
def load_pdf(filepath: str) -> str:
    reader = PdfReader(filepath)
    text = ""
    for page in reader.pages:
        text += page.extract_text()
    return text


# Chunking text into smaller pieces
def chunk_text(text: str, chunk_size: int = 500, overlap: int = 10) -> list:
    words = text.split()
    chunks = []
    start = 0

    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        start += chunk_size - overlap
    return chunks





