import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from uuid import uuid4
import shutil
import sqlite3
import os
from datetime import datetime

from pydantic import BaseModel

from fastapi import FastAPI
from fastapi import File
from fastapi import UploadFile
from fastapi import Request
from fastapi import HTTPException

from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse

from app.streaming import (
    stream_ollama_response,
    stream_groq_response
)

from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from router import route_question

from web_search import (
    web_search,
    format_search_results
)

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
    generate_web_answer,
    generate_hybrid_answer,
    build_rag_prompt,
    get_groq_models,
    get_ollama_models
)

# ==========================================================
# APP SETUP
# ==========================================================

app = FastAPI(
    title="Paper Pilot",
    version="1.0.0"
)

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

app.mount(
    "/static",
    StaticFiles(
        directory=str(BASE_DIR / "static")
    ),
    name="static"
)

# ==========================================================
# MEMORY
# ==========================================================

ACTIVE_DOCUMENTS = {}


class ChatRequest(BaseModel):
    session_id: str
    question: str
    provider: str
    model: str
    web_search: bool = False


init_chat_db()

# ==========================================================
# HOME
# ==========================================================

@app.get("/")
async def home(request: Request):

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request
        }
    )


@app.get("/health")
async def health():

    return {
        "status": "ok"
    }


@app.get("/sessions")
async def list_sessions():

    sessions = {}

    # Sessions from chat history
    conn = sqlite3.connect("data/chat_history.db")
    rows = conn.execute(
        """
        SELECT DISTINCT session_id,
               MIN(created_at) as created_at
        FROM chat_history
        GROUP BY session_id
        ORDER BY created_at DESC
        LIMIT 20
        """
    ).fetchall()
    conn.close()

    for row in rows:
        sessions[row[0]] = row[1]

    # Sessions from uploaded files (may not have chat yet)
    for session_id, doc in ACTIVE_DOCUMENTS.items():
        if session_id not in sessions:
            pdf_path = UPLOAD_DIR / f"{session_id}.pdf"
            if pdf_path.exists():
                mtime = os.path.getmtime(str(pdf_path))
                sessions[session_id] = datetime.fromtimestamp(mtime).isoformat()

    # Also check filesystem for faiss files of sessions not in memory
    for faiss_file in UPLOAD_DIR.glob("*.faiss"):
        session_id = faiss_file.stem
        if session_id not in sessions:
            mtime = os.path.getmtime(str(faiss_file))
            sessions[session_id] = datetime.fromtimestamp(mtime).isoformat()

    # Sort by date descending, limit 20
    sorted_sessions = sorted(sessions.items(), key=lambda x: x[1], reverse=True)[:20]

    return [
        {"session_id": s[0], "created_at": s[1]}
        for s in sorted_sessions
    ]


DB_PATH = str(BASE_DIR.parent / "data" / "chat_history.db")


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):

    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "DELETE FROM chat_history WHERE session_id = ?",
        (session_id,)
    )
    conn.commit()
    conn.close()

    if session_id in ACTIVE_DOCUMENTS:
        del ACTIVE_DOCUMENTS[session_id]

    # Remove uploaded files so the session stops appearing in /sessions
    for ext in (".faiss", ".pdf"):
        f = UPLOAD_DIR / f"{session_id}{ext}"
        if f.exists():
            f.unlink()

    return {"message": "Session deleted."}


@app.get("/session/{session_id}")
async def get_session(session_id: str):

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        """
        SELECT user_message, assistant_message
        FROM chat_history
        WHERE session_id = ?
        ORDER BY id ASC
        """,
        (session_id,)
    ).fetchall()
    conn.close()

    return [
        {"user": row[0], "assistant": row[1]}
        for row in rows
    ]


@app.post("/session/{session_id}/restore")
async def restore_session(session_id: str):

    if session_id in ACTIVE_DOCUMENTS:
        return {"message": "Already active."}

    faiss_path = str(UPLOAD_DIR / f"{session_id}.faiss")
    pdf_path = str(UPLOAD_DIR / f"{session_id}.pdf")

    if not os.path.exists(faiss_path):
        raise HTTPException(
            status_code=404,
            detail="Session files not found on disk."
        )

    index = load_faiss_index(faiss_path)

    text = load_pdf(pdf_path)
    chunks = chunk_text(text)

    ACTIVE_DOCUMENTS[session_id] = {
        "pdf_name": os.path.basename(pdf_path),
        "chunks": chunks,
        "index": index
    }

    return {"message": "Session restored.", "chunks": len(chunks)}


# ==========================================================
# MODELS
# ==========================================================

@app.get("/models/{provider}")
async def get_models(provider: str):

    provider = provider.lower()

    if provider == "groq":
        return get_groq_models()

    if provider == "ollama":
        return get_ollama_models()

    raise HTTPException(
        status_code=400,
        detail="Unsupported provider"
    )


# ==========================================================
# UPLOAD PDF
# ==========================================================

@app.post("/upload")
async def upload_pdf(
    file: UploadFile = File(...)
):

    if not file.filename.lower().endswith(".pdf"):

        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    session_id = str(uuid4())

    pdf_path = (
        UPLOAD_DIR /
        f"{session_id}.pdf"
    )

    with open(pdf_path, "wb") as buffer:
        shutil.copyfileobj(
            file.file,
            buffer
        )

    text = load_pdf(
        str(pdf_path)
    )

    chunks = chunk_text(text)

    embeddings = embed_chunks(
        chunks
    )

    index = build_faiss_index(
        embeddings,
        index_path=str(
            UPLOAD_DIR /
            f"{session_id}.faiss"
        )
    )

    ACTIVE_DOCUMENTS[session_id] = {
        "pdf_name": file.filename,
        "chunks": chunks,
        "index": index
    }

    return {
        "message": "PDF uploaded successfully.",
        "session_id": session_id,
        "chunks": len(chunks)
    }


# ==========================================================
# CHAT
# ==========================================================

@app.post("/chat")
async def chat(
    payload: ChatRequest
):

    session_id = payload.session_id
    question = payload.question
    provider = payload.provider
    model = payload.model

    if not session_id:

        raise HTTPException(
            status_code=400,
            detail="Missing session_id."
        )

    if session_id not in ACTIVE_DOCUMENTS:

        raise HTTPException(
            status_code=404,
            detail="Document session not found."
        )

    doc = ACTIVE_DOCUMENTS[
        session_id
    ]

    standalone_query = (
        condense_question(
            question=question,
            session_id=session_id,
            provider=provider,
            model=model
        )
    )

    if payload.web_search:
        route = "hybrid"
    else:
        route = route_question(standalone_query)

    # ==================================================
    # HYBRID ROUTE
    # ==================================================

    if route == "hybrid":

        retrieved_chunks = retrieve(
            standalone_query,
            doc["index"],
            doc["chunks"],
            top_k=3
        )

        search_results = web_search(
            standalone_query
        )

        web_context = format_search_results(
            search_results
        )

        answer = generate_hybrid_answer(
            query=question,
            rag_chunks=retrieved_chunks,
            web_context=web_context,
            provider=provider,
            model=model
        )

        if answer and answer.startswith("ERROR:MODEL_TERMS_REQUIRED"):
            raise HTTPException(
                status_code=400,
                detail="MODEL_TERMS_REQUIRED"
            )

        save_chat_turn(
            session_id=session_id,
            user_message=question,
            assistant_message=answer
        )

        return {
            "answer": answer,
            "chunks": retrieved_chunks,
            "route": "hybrid"
        }

    # ==================================================
    # WEB SEARCH ROUTE
    # ==================================================

    if route == "web":

        search_results = web_search(
            standalone_query
        )

        web_context = format_search_results(
            search_results
        )

        answer = generate_web_answer(
            query=question,
            web_context=web_context,
            provider=provider,
            model=model
        )

        if answer and answer.startswith("ERROR:MODEL_TERMS_REQUIRED"):
            raise HTTPException(
                status_code=400,
                detail="MODEL_TERMS_REQUIRED"
            )

        save_chat_turn(
            session_id=session_id,
            user_message=question,
            assistant_message=answer
        )

        return {
            "answer": answer,
            "chunks": [],
            "route": "web"
        }

    # ==================================================
    # RAG ROUTE
    # ==================================================

    retrieved_chunks = retrieve(
        standalone_query,
        doc["index"],
        doc["chunks"],
        top_k=3
    )

    answer = generate_answer(
        query=question,
        chunks=retrieved_chunks,
        session_id=session_id,
        provider=provider,
        model=model
    )

    if answer and answer.startswith("ERROR:MODEL_TERMS_REQUIRED"):
        raise HTTPException(
            status_code=400,
            detail="MODEL_TERMS_REQUIRED"
        )

    save_chat_turn(
        session_id=session_id,
        user_message=question,
        assistant_message=answer
    )

    return {
        "answer": answer,
        "chunks": retrieved_chunks,
        "route": "rag"
    }


# ==========================================================
# STREAMING CHAT
# ==========================================================

@app.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest
):

    session_id = payload.session_id

    if not session_id:
        raise HTTPException(
            status_code=400,
            detail="Missing session_id."
        )

    if session_id not in ACTIVE_DOCUMENTS:
        raise HTTPException(
            status_code=404,
            detail="Document session not found."
        )

    doc = ACTIVE_DOCUMENTS[
        session_id
    ]

    standalone_query = (
        condense_question(
            question=payload.question,
            session_id=session_id,
            provider=payload.provider,
            model=payload.model
        )
    )

    if payload.web_search:
        route = "hybrid"
    else:
        route = route_question(standalone_query)

    if route == "web":
        search_results = web_search(
            standalone_query
        )
        web_context = format_search_results(
            search_results
        )
        prompt = f"""
You are a research assistant.

Use ONLY the web search results below.

WEB RESULTS:

{web_context}

QUESTION:

{payload.question}

ANSWER:
"""
    elif route == "hybrid":
        retrieved_chunks = retrieve(
            standalone_query,
            doc["index"],
            doc["chunks"],
            top_k=3
        )
        search_results = web_search(
            standalone_query
        )
        web_context = format_search_results(
            search_results
        )
        rag_context = "\n\n".join(
            retrieved_chunks
        )
        prompt = f"""
You are a research assistant.

Use BOTH:

1. Paper Context
2. Web Search Results

PAPER CONTEXT:

{rag_context}

WEB RESULTS:

{web_context}

QUESTION:

{payload.question}

ANSWER:
"""
    else:
        retrieved_chunks = retrieve(
            standalone_query,
            doc["index"],
            doc["chunks"],
            top_k=3
        )
        prompt = build_rag_prompt(
            payload.question,
            retrieved_chunks,
            ""
        )

    if payload.provider.lower() == "groq":
        stream = stream_groq_response(
            prompt=prompt,
            model=payload.model
        )
    else:
        stream = stream_ollama_response(
            prompt=prompt,
            model=payload.model
        )

    return StreamingResponse(
        stream,
        media_type="text/plain"
    )


# ==========================================================
# CLEAR CHAT
# ==========================================================

@app.post("/clear")
async def clear_chat(
    payload: dict
):

    session_id = payload.get(
        "session_id"
    )

    if (
        session_id
        and
        session_id in ACTIVE_DOCUMENTS
    ):
        del ACTIVE_DOCUMENTS[
            session_id
        ]

    return {
        "message": "Chat cleared."
    }


# ==========================================================
# RUN
# ==========================================================

if __name__ == "__main__":
    import sys

    sys.path.insert(
        0,
        str(
            Path(__file__)
            .resolve()
            .parent
            .parent
        )
    )

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
    