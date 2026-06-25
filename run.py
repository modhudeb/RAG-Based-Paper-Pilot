import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rag_engine import (
    load_pdf,
    chunk_text,
    embed_chunks,
    build_faiss_index,
    load_faiss_index,
    retrieve,
    init_chat_db,
    save_chat_turn,
    condense_question,
    generate_answer,
    get_groq_models,
    get_ollama_models,
)

# ==========================================================
# CONFIG
# ==========================================================

SESSION_ID = "paper_chat"
PROVIDER = "groq"  # change to "ollama" if needed

# ==========================================================
# INIT DATABASE
# ==========================================================

init_chat_db()

# ==========================================================
# PROVIDER SELECTION
# ==========================================================

if PROVIDER == "groq":
    models = get_groq_models()
    print("\nAvailable Groq Models:")
    for i, model in enumerate(models):
        print(f"  {i + 1}. {model}")
    SELECTED_MODEL = models[0]

elif PROVIDER == "ollama":
    models = get_ollama_models()
    print("\nAvailable Ollama Models:")
    for i, model in enumerate(models):
        print(f"  {i + 1}. {model}")
    SELECTED_MODEL = models[0]

else:
    raise ValueError(f"Unsupported provider: {PROVIDER}")

print(f"\nProvider: {PROVIDER}")
print(f"Model: {SELECTED_MODEL}")

# ==========================================================
# LOAD PDF
# ==========================================================

pdf_path = input("\nEnter PDF path: ").strip()

print("\nLoading PDF...")
text = load_pdf(pdf_path)

print("Chunking...")
chunks = chunk_text(text)
print(f"Total Chunks: {len(chunks)}")

# ==========================================================
# BUILD OR LOAD FAISS INDEX
# ==========================================================

index_path = "data/index.faiss"

if Path(index_path).exists():
    print("\nLoading existing FAISS index...")
    index = load_faiss_index(index_path)
else:
    print("\nBuilding FAISS index...")
    embeddings = embed_chunks(chunks)
    index = build_faiss_index(embeddings, index_path)

# ==========================================================
# CHAT LOOP
# ==========================================================

print("\n" + "=" * 50)
print("Paper Pilot Ready")
print("Type 'exit' to quit.")
print("=" * 50)

while True:
    query = input("\nYou: ").strip()

    if query.lower() == "exit":
        break

    if not query:
        continue

    # Condense follow-up question
    standalone_query = condense_question(
        question=query,
        session_id=SESSION_ID,
        provider=PROVIDER,
        model=SELECTED_MODEL,
    )

    # Retrieve chunks
    retrieved_chunks = retrieve(
        standalone_query,
        index,
        chunks,
        top_k=3,
    )

    # Generate answer
    answer = generate_answer(
        query=query,
        chunks=retrieved_chunks,
        session_id=SESSION_ID,
        provider=PROVIDER,
        model=SELECTED_MODEL,
    )

    print(f"\nAssistant: {answer}")

    # Save memory
    save_chat_turn(
        session_id=SESSION_ID,
        user_message=query,
        assistant_message=answer,
    )

print("\nSession Ended.")
