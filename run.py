from rag_engine import load_pdf, chunk_text

text = load_pdf("data/MorphXNet.pdf")
chunks = chunk_text(text)
print(len(chunks))