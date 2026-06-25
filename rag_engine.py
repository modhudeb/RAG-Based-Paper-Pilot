from pathlib import Path
from PyPDF2 import PdfReader
import requests
import numpy as np
import faiss
import os
from sentence_transformers import CrossEncoder, SentenceTransformer
from groq import Groq
from dotenv import load_dotenv
import os
import sqlite3
from groq import Groq
from dotenv import load_dotenv


# Load sentence-transformer model once at module level
EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")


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


# Embedding text using sentence-transformers (fast, local)
def get_embedding(text: str) -> list:
    return EMBED_MODEL.encode(text).tolist()


# Embedding chunks of text in a single batch
def embed_chunks(chunks: list) -> np.ndarray:
    print(f"Embedding {len(chunks)} chunks...")
    embeddings = EMBED_MODEL.encode(chunks, show_progress_bar=False)
    return np.array(embeddings, dtype="float32")


# Building and loading FAISS index
def build_faiss_index(embeddings: np.ndarray, index_path: str = "data/index.faiss"):
    dim = embeddings.shape[1]  # 768
    index = faiss.IndexFlatL2(dim)
    index.add(embeddings)
    faiss.write_index(index, index_path)
    print(f"Index saved to {index_path} with {index.ntotal} vectors")
    return index


# Loading FAISS index
def load_faiss_index(index_path: str = "data/index.faiss"):
    return faiss.read_index(index_path)



# load once at module level, not inside the function
reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

def retrieve(query: str, index, chunks: list, top_k: int = 3) -> list:
    # Stage 1: get top 10 candidates from FAISS
    query_embedding = np.array([get_embedding(query)], dtype="float32")
    distances, indices = index.search(query_embedding, 10)
    candidates = [chunks[i] for i in indices[0]]

    # Stage 2: rerank with cross-encoder
    pairs = [[query, chunk] for chunk in candidates]
    scores = reranker.predict(pairs)

    # sort by score, keep top_k
    ranked = sorted(zip(scores, candidates), reverse=True)
    return [chunk for _, chunk in ranked[:top_k]]




# ==========================================================
# STEP 7
# Conversational Memory + Generation
# ==========================================================

load_dotenv()

DB_PATH = str(Path(__file__).resolve().parent / "data" / "chat_history.db")

GROQ_CLIENT = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)


# ==========================================================
# SQLITE MEMORY
# ==========================================================

def init_chat_db():
    """
    Create chat history database.
    """

    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            user_message TEXT NOT NULL,
            assistant_message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    conn.commit()
    conn.close()


def save_chat_turn(
    session_id: str,
    user_message: str,
    assistant_message: str
):
    """
    Save one chat turn.
    """

    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        INSERT INTO chat_history(
            session_id,
            user_message,
            assistant_message
        )
        VALUES (?, ?, ?)
        """,
        (
            session_id,
            user_message,
            assistant_message
        )
    )

    conn.commit()
    conn.close()


def get_chat_history(
    session_id: str,
    limit: int = 3
):
    """
    Load recent chat history.
    """

    conn = sqlite3.connect(DB_PATH)

    rows = conn.execute(
        """
        SELECT
            user_message,
            assistant_message
        FROM chat_history
        WHERE session_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (
            session_id,
            limit
        )
    ).fetchall()

    conn.close()

    rows.reverse()

    return [
        {
            "user": row[0],
            "assistant": row[1]
        }
        for row in rows
    ]


# ==========================================================
# MODEL DISCOVERY
# ==========================================================

def get_groq_models():
    """
    Fetch all available Groq models.

    Later:
        Streamlit dropdown can use this directly.
    """

    response = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={
            "Authorization": f"Bearer {os.getenv('GROQ_API_KEY')}",
            "Content-Type": "application/json"
        },
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return sorted(
        [
            model["id"]
            for model in data["data"]
        ]
    )


def get_ollama_models():
    """
    Fetch installed Ollama models.
    """

    response = requests.get(
        "http://localhost:11434/api/tags",
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return [
        model["name"]
        for model in data["models"]
    ]


# ==========================================================
# FOLLOW-UP QUESTION REWRITING
# ==========================================================

def condense_question(
    question: str,
    session_id: str,
    provider: str,
    model: str
):
    """
    Convert follow-up questions
    into standalone questions.
    """

    history = get_chat_history(
        session_id=session_id,
        limit=3
    )

    if not history:
        return question

    history_text = "\n".join(
        [
            f"User: {item['user']}\nAssistant: {item['assistant']}"
            for item in history
        ]
    )

    prompt = f"""
Rewrite the follow-up question into a standalone question.

Conversation:
{history_text}

Question:
{question}

Standalone Question:
"""

    # --------------------------
    # GROQ
    # --------------------------

    if provider.lower() == "groq":

        response = GROQ_CLIENT.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0,
            max_tokens=100
        )

        return response.choices[0].message.content.strip()

    # --------------------------
    # OLLAMA
    # --------------------------

    elif provider.lower() == "ollama":

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False
            },
            timeout=120
        )

        response.raise_for_status()

        return response.json()["response"].strip()

    raise ValueError(
        f"Unsupported provider: {provider}"
    )


# ==========================================================
# ANSWER GENERATION
# ==========================================================

def build_rag_prompt(
    query: str,
    chunks: list,
    history_text: str
):
    context = "\n\n---\n\n".join(
        chunks
    )

    prompt = f"""
You are a research assistant.

Use ONLY the provided context.

CONTEXT:

{context}

CHAT HISTORY:

{history_text}

QUESTION:

{query}

ANSWER:
"""

    return prompt


def generate_answer(
    query: str,
    chunks: list,
    session_id: str,
    provider: str,
    model: str
):
    """
    Generate final answer from retrieved chunks.
    """

    history = get_chat_history(
        session_id=session_id,
        limit=3
    )

    context = "\n\n---\n\n".join(chunks)

    history_text = "\n".join(
        [
            f"User: {item['user']}\nAssistant: {item['assistant']}"
            for item in history
        ]
    )

    prompt = f"""
You are an expert research paper assistant.

Rules:
1. Use ONLY the provided context.
2. Do not hallucinate.
3. If the answer is not present, say:
   "I don't know based on the paper."
4. Keep answers concise and technical.

CONTEXT:
{context}

CONVERSATION HISTORY:
{history_text}

QUESTION:
{query}

ANSWER:
"""

    # --------------------------
    # GROQ
    # --------------------------

    if provider.lower() == "groq":

        try:
            response = GROQ_CLIENT.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,
                max_tokens=1024
            )

            return response.choices[0].message.content.strip()
        except Exception as e:
            if "terms" in str(e).lower():
                return "ERROR:MODEL_TERMS_REQUIRED"
            return f"ERROR:{e}"

    # --------------------------
    # OLLAMA
    # --------------------------

    elif provider.lower() == "ollama":

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False
            },
            timeout=300
        )

        response.raise_for_status()

        return response.json()["response"].strip()

    raise ValueError(
        f"Unsupported provider: {provider}"
    )


def _call_groq_safe(model: str, prompt: str):
    """
    Call Groq with error handling.
    Returns (answer_string, error_string_or_None).
    """

    try:
        response = GROQ_CLIENT.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.1,
            max_tokens=1024
        )

        return response.choices[0].message.content.strip(), None
    except Exception as e:
        return None, str(e)


def generate_hybrid_answer(
    query: str,
    rag_chunks: list,
    web_context: str,
    provider: str,
    model: str
):
    """
    Combine PDF and web knowledge.
    """

    rag_context = "\n\n".join(
        rag_chunks
    )

    prompt = f"""
You are a research assistant.

Use BOTH:

1. Paper Context
2. Web Search Results

If web results contain links,
include them in the answer.

PAPER CONTEXT:

{rag_context}

WEB RESULTS:

{web_context}

QUESTION:

{query}

ANSWER:
"""

    if provider.lower() == "groq":

        answer, error = _call_groq_safe(model, prompt)

        if error:
            if "terms" in error.lower():
                return "ERROR:MODEL_TERMS_REQUIRED"
            return f"ERROR:{error}"

        return answer

    elif provider.lower() == "ollama":

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False
            },
            timeout=300
        )

        response.raise_for_status()

        return response.json()["response"].strip()

    raise ValueError(
        f"Unsupported provider: {provider}"
    )


def generate_web_answer(
    query: str,
    web_context: str,
    provider: str,
    model: str
):
    """
    Answer using web search results.
    """

    prompt = f"""
You are a research assistant.

Use ONLY the web search results below.

If the answer is not available,
say you could not find it.

WEB RESULTS:

{web_context}

QUESTION:

{query}

ANSWER:
"""

    if provider.lower() == "groq":

        answer, error = _call_groq_safe(model, prompt)

        if error:
            if "terms" in error.lower():
                return "ERROR:MODEL_TERMS_REQUIRED"
            return f"ERROR:{error}"

        return answer

    elif provider.lower() == "ollama":

        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False
            },
            timeout=300
        )

        response.raise_for_status()

        return response.json()["response"].strip()

    raise ValueError(
        f"Unsupported provider: {provider}"
    )


