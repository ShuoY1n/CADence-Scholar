import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.graph import research_graph
from app.rag import ingest_pdf

app = FastAPI(
    title="CADence Scholar",
    description="A RAG assistant for research papers.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIRECTORY = Path("uploaded_papers")
UPLOAD_DIRECTORY.mkdir(exist_ok=True)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    paper_id: str | None = None


@app.get("/health")
def health_check():
    return {"status": "healthy"}


def _ingest_upload(file: UploadFile):
    if not file.filename:
        return {
            "filename": None,
            "error": "The uploaded file has no filename.",
        }

    if not file.filename.lower().endswith(".pdf"):
        return {
            "filename": file.filename,
            "error": "Only PDF files are supported.",
        }

    destination = UPLOAD_DIRECTORY / f"{uuid4().hex}.pdf"

    try:
        with destination.open("wb") as output_file:
            shutil.copyfileobj(file.file, output_file)

        result = ingest_pdf(
            file_path=str(destination),
            title=Path(file.filename).stem,
        )
        return {
            "filename": file.filename,
            **result,
        }

    except ValueError as exc:
        return {
            "filename": file.filename,
            "error": str(exc),
        }

    except Exception as exc:
        return {
            "filename": file.filename,
            "error": f"Paper ingestion failed: {exc}",
        }


@app.post("/papers")
async def upload_papers(files: list[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files were uploaded.")

    results = []
    for file in files:
        try:
            results.append(_ingest_upload(file))
        finally:
            await file.close()

    return {"results": results}


@app.post("/questions")
def ask_question(request: QuestionRequest):
    try:
        result = research_graph.invoke(
            {
                "question": request.question,
                "paper_id": request.paper_id,
                "sources": [],
                "answer": "",
                "citations_valid": False,
                "retry_count": 0,
            }
        )

        return {
            "answer": result["answer"],
            "citations_valid": result["citations_valid"],
            "sources": result["sources"],
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Question processing failed: {exc}",
        ) from exc
