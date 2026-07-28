# CADence Scholar

RAG assistant for research papers: upload PDFs, ask questions and get cited answers. Mainly used for my CAD research.

## Tech stack

- **API:** FastAPI
- **Orchestration:** LangGraph
- **LLM / embeddings:** Google Gemini (`langchain-google-genai`, `google-genai`)
- **Vector DB:** Pinecone
- **PDF parsing:** PyMuPDF
- **UI:** React (Vite)

## Setup

1. Copy `.env` and set:

```env
GEMINI_API_KEY=...
PINECONE_API_KEY=...
PINECONE_INDEX=...
```

Pinecone index should be **768** dimensions.

2. Backend:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

3. Frontend (optional):

```powershell
cd web
npm install
npm run dev
```

- API: http://127.0.0.1:8000  
- UI: http://127.0.0.1:5173  
- Docs: http://127.0.0.1:8000/docs  
