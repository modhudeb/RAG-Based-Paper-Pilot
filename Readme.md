<div align="center">

<img src="app/static/images/logo.png" width="90" height="90" alt="Paper Pilot Logo">

# Paper Pilot

**AI-Powered Research Paper Assistant — Chat with any PDF using RAG**

[![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![FAISS](https://img.shields.io/badge/FAISS-Vector_Store-FF6F00?style=flat-square)](https://github.com/facebookresearch/faiss)
[![Groq](https://img.shields.io/badge/Groq-Cloud_Inference-F55036?style=flat-square)](https://groq.com)
[![Ollama](https://img.shields.io/badge/Ollama-Local_Inference-000000?style=flat-square)](https://ollama.com)
[![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

</div>

---

<p align="center">
  <img src="images/ui-home.png" alt="Paper Pilot UI" width="90%">
</p>

---

## What is Paper Pilot?

Paper Pilot is a full-stack **Retrieval-Augmented Generation (RAG)** web application that lets you upload any research paper (PDF) and have an intelligent conversation about it. It combines local embeddings, FAISS vector search, cross-encoder reranking, and dual LLM provider support (Groq Cloud + Ollama Local) to deliver precise, hallucination-free answers grounded in your document.

Unlike basic RAG demos, Paper Pilot features **intelligent query routing** — it automatically decides whether your question needs the paper's context, a web search, or both, and routes accordingly for the best answer quality.

---

## Features

### Core RAG Pipeline

| Feature | Detail |
|---|---|
| **PDF Upload & Extraction** | Upload any research PDF — text is extracted per-page using PyPDF2 |
| **Smart Chunking** | 500-word chunks with 10-word overlap to preserve context boundaries |
| **Local Embeddings** | `all-MiniLM-L6-v2` via sentence-transformers — fast, runs on CPU |
| **FAISS Vector Index** | L2-based index with disk persistence — instant reload on session restore |
| **Two-Stage Retrieval** | FAISS retrieves top-10 candidates, then a Cross-Encoder (`ms-marco-MiniLM-L-6-v2`) reranks to top-3 for maximum relevance |
| **Context-Grounded Generation** | LLM is explicitly instructed to use only provided context — no hallucination |

### Intelligent Query Routing

Paper Pilot doesn't just blindly search the document — it **understands what kind of answer you need** and routes accordingly:

```
User Question
     │
     ▼
┌─────────────┐    Contains "dataset link",
│  Keyword     │    "github repository", etc.
│  Router      │──────────────────────────► HYBRID ROUTE
│             │    (Paper + Web)
│             │
│             │    Contains "url", "doi",
│             │    "website", "download", etc.
│             │──────────────────────────► WEB ROUTE
│             │    (Web Search Only)
│             │
│             │    Everything else
│             │──────────────────────────► RAG ROUTE
└─────────────┘    (Paper Context Only)
```

- **RAG Route** — Answers purely from the uploaded paper's context. Best for methodology, results, and in-paper questions.
- **Web Route** — Answers from Tavily web search results. Best for external links, DOIs, and references outside the paper.
- **Hybrid Route** — Combines both paper context and web results. Best for "where's the dataset?" or "show me the GitHub repo" questions.

### Dual LLM Provider Support

| Provider | Type | Models | Speed |
|---|---|---|---|
| **Groq** | Cloud | All Groq-hosted models (auto-discovered via API) | Ultra-fast LPU inference |
| **Ollama** | Local | All locally installed models (auto-discovered) | Private, offline capable |

Switch between providers and models on-the-fly from the sidebar — no restart needed.

### gpt-oss-* Models — Works Perfectly

Paper Pilot seamlessly supports **`gpt-oss-*`** models through the Ollama provider. These open-source GPT-compatible models run entirely on your local machine and deliver excellent performance for research paper QA:

```bash
# Pull and run any gpt-oss model
ollama pull gpt-oss-7b
ollama pull gpt-oss-20b
```

Once pulled, they appear automatically in the model dropdown when Ollama is selected as the provider. No configuration changes needed — just select and chat.

### Conversational Memory

- **Follow-up question rewriting** — asks like "What about the second experiment?" are automatically converted into standalone questions using the last 3 chat turns
- **Persistent chat history** — SQLite-backed storage survives server restarts
- **Session restore** — reload any past session with full FAISS index and chat history

### Streaming Responses

Real-time token-by-token streaming for both Groq and Ollama providers via Server-Sent Events. See the answer build up word by word instead of waiting for the full response.

### Chat Session Management

- New session created per PDF upload
- Browse past 20 sessions with timestamps in the sidebar
- Restore any previous session (FAISS index + PDF re-loaded into memory)
- Delete sessions with full cleanup (DB records, FAISS index, uploaded PDF)
- Session ID persisted in browser localStorage

### Web Search Integration (Tavily)

- Toggle web search on/off per question with the **Web** button
- Production-grade search via Tavily API
- Results automatically formatted as LLM-friendly context with titles, URLs, and content

### Modern UI

- Clean Lavender + Blue themed chat interface
- Responsive design — sidebar collapses on mobile, full layout on desktop
- User and bot avatars for visual clarity
- Typing indicator animation while waiting for response
- Markdown rendering — **bold**, `code`, tables, and clickable links
- Custom modal dialogs — no native browser alerts
- Loading overlay with spinner during PDF processing
- **Retry button** on bot messages — regenerate a response with one click
- Auto-resizing text input that grows with your message

### Safety & Error Handling

- **Safety token generation** — gracefully handles Groq models that require org-level terms acceptance, showing a clear modal instead of crashing
- File type validation — only PDF files accepted
- Session validation — prevents chatting without an active document
- Network error handling with user-friendly messages

---

## Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   PDF Upload  │────►│  Extract Text │────►│    Chunk     │
│   (PyPDF2)    │     │  (Per Page)   │     │  (500 words) │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                  │
                                                  ▼
                                          ┌──────────────┐
                                          │   Embed       │
                                          │ (MiniLM-L6)   │
                                          └──────┬───────┘
                                                  │
                                                  ▼
                                          ┌──────────────┐
                                          │  FAISS Index  │
                                          │  (L2 + Disk)  │
                                          └──────┬───────┘
                                                  │
                    User Question                  │
                          │                        │
                          ▼                        │
                   ┌──────────────┐                │
                   │  Condense     │                │
                   │  Follow-up    │                │
                   │  Question     │                │
                   └──────┬───────┘                │
                          │                        │
                          ▼                        │
                   ┌──────────────┐                │
                   │  Route Query  │                │
                   │ (RAG/Web/     │                │
                   │  Hybrid)      │                │
                   └──┬─────┬─────┘                │
                      │     │                      │
            ┌─────────┘     └──────────┐           │
            ▼                          ▼           │
     ┌──────────────┐         ┌──────────────┐     │
     │  FAISS Top-10 │         │  Tavily Web  │     │
     │  Retrieve     │         │  Search      │     │
     └──────┬───────┘         └──────┬───────┘     │
            │                         │             │
            ▼                         │             │
     ┌──────────────┐                 │             │
     │  Cross-Encoder│                │             │
     │  Rerank → Top-3│               │             │
     └──────┬───────┘                 │             │
            │                         │             │
            └──────────┬──────────────┘             │
                       ▼                            │
                ┌──────────────┐                    │
                │  Build Prompt │◄───────────────────┘
                │  (Context +   │       (Paper chunks)
                │   History)    │
                └──────┬───────┘
                       │
                       ▼
              ┌────────────────┐
              │   LLM Provider  │
              │  ┌──────┐      │
              │  │ Groq │      │
              │  └──────┘      │
              │  ┌──────┐      │
              │  │Ollama│      │
              │  └──────┘      │
              └───────┬────────┘
                      │
                      ▼
               ┌──────────────┐
               │  Streamed      │
               │  Response      │
               └──────────────┘
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | Python, FastAPI, Uvicorn |
| **PDF Processing** | PyPDF2 |
| **Embeddings** | sentence-transformers (`all-MiniLM-L6-v2`) |
| **Reranker** | Cross-Encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) |
| **Vector Store** | FAISS (CPU) with disk persistence |
| **LLM Providers** | Groq (Cloud), Ollama (Local) |
| **Web Search** | Tavily API |
| **Database** | SQLite (chat history) |
| **Frontend** | Vanilla JavaScript, CSS, Jinja2 Templates |
| **Streaming** | FastAPI `StreamingResponse` (SSE) |

---

## Getting Started

### Prerequisites

- **Python 3.8+**
- **Ollama** (optional — required for local LLM inference)
- **Groq API Key** (required for cloud LLM inference)
- **Tavily API Key** (required for web search features)

### 1. Clone the Repository

```bash
git clone https://github.com/modhudeb/RAG-Based-Paper-Pilot.git
cd RAG-Based-Paper-Pilot
```

### 2. Create a Virtual Environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here
```

- Get a Groq API key from [console.groq.com](https://console.groq.com)
- Get a Tavily API key from [tavily.com](https://tavily.com)

### 5. Start Ollama (Optional — for Local Models)

```bash
# Install Ollama from https://ollama.com

# Start the Ollama server
ollama serve

# Pull a model (examples)
ollama pull llama3
ollama pull mistral
ollama pull gpt-oss-7b
```

### 6. Run the Application

**Web UI (Recommended):**

```bash
python -m app.main
```

The app starts at **http://localhost:8000**

**CLI Mode:**

```bash
python run.py
```

Interactive terminal-based chat — enter a PDF path and start asking questions.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | Yes (for Groq) | Your Groq API key for cloud LLM inference |
| `TAVILY_API_KEY` | Yes (for Web Search) | Your Tavily API key for web search features |

---

## Project Structure

```
RAG-Based-Paper-Pilot/
├── app/
│   ├── __init__.py
│   ├── main.py               # FastAPI application — all API endpoints
│   ├── streaming.py           # Streaming response generators (Groq + Ollama)
│   ├── templates/
│   │   └── index.html         # Main HTML template (Jinja2)
│   ├── static/
│   │   ├── css/style.css      # Lavender + Blue theme styles
│   │   ├── js/app.js          # Frontend logic — chat, sessions, streaming
│   │   └── images/
│   │       ├── logo.png       # Paper Pilot logo / bot avatar
│   │       └── penguin.png    # User avatar
│   └── uploads/               # Uploaded PDFs and FAISS indices (per session)
├── data/
│   └── chat_history.db        # SQLite database for chat history
├── rag_engine.py              # Core RAG pipeline — embedding, retrieval, generation
├── router.py                  # Query routing logic (RAG / Web / Hybrid)
├── web_search.py              # Tavily web search integration
├── run.py                     # CLI mode entry point
├── requirements.txt           # Python dependencies
├── .env                       # API keys (not committed)
├── .gitignore
└── Readme.md
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serve the web UI |
| `GET` | `/health` | Health check |
| `POST` | `/upload` | Upload a PDF and create a new session |
| `POST` | `/chat` | Send a question and get a complete answer |
| `POST` | `/chat/stream` | Send a question and receive a streamed answer |
| `GET` | `/sessions` | List past 20 chat sessions |
| `GET` | `/session/{id}` | Get all messages for a session |
| `POST` | `/session/{id}/restore` | Restore a session's FAISS index into memory |
| `DELETE` | `/session/{id}` | Delete a session and its files |
| `POST` | `/clear` | Clear the current active session |
| `GET` | `/models/{provider}` | List available models for a provider (groq/ollama) |

---

## gpt-oss-* Models

Paper Pilot fully supports **`gpt-oss-*`** model variants through the Ollama provider. These models run entirely on your local hardware with zero cloud dependency, and they perform excellently for research paper question-answering tasks.

**How to use:**

```bash
# Pull the model you want
ollama pull gpt-oss-7b

# Start the app, select "Ollama" as provider, choose "gpt-oss-7b" from the model dropdown
```

No additional configuration needed. Paper Pilot auto-discovers all installed Ollama models and makes them available in the UI instantly.

---

## License

This project is open source and available under the [MIT License](LICENSE).

---

<div align="center">

**Built with passion by [modhudeb](https://github.com/modhudeb)**

</div>
