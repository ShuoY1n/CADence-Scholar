import hashlib
import re
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from google.genai import types

from app.config import (
    EMBEDDING_DIMENSION,
    PINECONE_NAMESPACE,
    gemini_client,
    llm,
    pinecone_index,
)


def extract_pdf_pages(file_path):

    pages = []

    with pymupdf.open(file_path) as document:
        for page_index, page in enumerate(document):
            text = page.get_text("text", sort=True).strip()

            if not text:
                continue

            pages.append(
                {
                    "page": page_index + 1,
                    "text": text,
                }
            )

    if not pages:
        raise ValueError(
            "No text was found, may require OCR."
        )

    return pages

def chunk_text(text, chunk_size=1000, overlap=200):
    if chunk_size < overlap:
        raise ValueError("overlap greater than chunk size. :c")

    cleaned = re.sub(r"\s+", " ", text).strip()

    if not cleaned:
        return []

    length = len(cleaned)
    chunks = []
    start = 0

    while start < length:
        end = min(start + chunk_size, length)
        chunk = cleaned[start:end]

        # handles edge case where it ends halfway through a sentence
        if end < length:
            last_period = chunk.rfind(".")
            if last_period > chunk_size // 2:
                end = start + last_period + 1
                chunk = cleaned[start:end]
        chunks.append(chunk)

        if end >= length:
            break
        start = end - overlap
    return chunks

def normalize_vector(values):
    vector = np.asarray(values, dtype=np.float32)
    magnitude = np.linalg.norm(vector)

    if magnitude == 0:
        raise ValueError("Cannot normalize zero vector")
    
    return (vector / magnitude).tolist()

def embed_documents(texts):
    results = gemini_client.models.embed_content(
        model="gemini-embedding-001",
        contents=texts,
        config=types.EmbedContentConfig(
            output_dimensionality=EMBEDDING_DIMENSION,
            task_type="RETRIEVAL_DOCUMENT"
        ),
    )

    out = []
    for embedding in results.embeddings:
        out.append(normalize_vector(embedding.values))
    return out

def embed_query(question):
    results = gemini_client.models.embed_content(
        model="gemini-embedding-001",
        contents=question,
        config=types.EmbedContentConfig(
            output_dimensionality=EMBEDDING_DIMENSION,
            task_type="RETRIEVAL_QUERY"
        ),
    )
    return normalize_vector(results.embeddings[0].values)

def create_id(file_path):
    file_bytes = Path(file_path).read_bytes()
    return hashlib.sha256(file_bytes).hexdigest()[:16]


def paper_exists(paper_id):
    result = pinecone_index.query(
        namespace=PINECONE_NAMESPACE,
        vector=[0.0] * EMBEDDING_DIMENSION,
        top_k=1,
        filter={"paper_id": {"$eq": paper_id}},
    )
    return bool(result.matches)


def ingest_pdf(file_path, title=None):
    id = create_id(file_path)
    title = title or Path(file_path).stem

    if paper_exists(id):
        return {
            "paper_id": id,
            "title": title,
            "duplicate": True,
            "pages_processed": 0,
            "chunks_stored": 0,
        }

    pages = extract_pdf_pages(file_path)

    records = []

    for page in pages:
        chunks = chunk_text(page["text"])

        for chunk_num, chunk in enumerate(chunks):
            records.append(
                {
                    "id": (
                        f"{id}-"
                        f"page-{page['page']}-"
                        f"chunk-{chunk_num}"
                    ),
                    "text": chunk,
                    "page": page["page"],
                    "chunk_number": chunk_num,
                }
            )
    
    batch_size = 100

    for start in range(0, len(records), batch_size):
        batch_records = records[start : start + batch_size]
        texts = [record["text"] for record in batch_records]
        embeddings = embed_documents(texts)

        vectors = []

        for record, embedding in zip(batch_records, embeddings):
            vectors.append(
                {
                    "id": record["id"],
                    "values": embedding,
                    "metadata": {
                        "paper_id": id,
                        "title": title,
                        "page": record["page"],
                        "chunk_number": record["chunk_number"],
                        "text": record["text"],
                    },
                }
            )

        pinecone_index.upsert(
            vectors=vectors,
            namespace=PINECONE_NAMESPACE,
        )

    return {
        "paper_id": id,
        "title": title,
        "duplicate": False,
        "pages_processed": len(pages),
        "chunks_stored": len(records),
    }

def retrieve_sources(question, paper_id = None, top_k = 10):
    query_embedding = embed_query(question)
    metadata_filter = None

    if paper_id:
        metadata_filter = {"paper_id": {"$eq": paper_id}}


    result = pinecone_index.query(
        namespace=PINECONE_NAMESPACE,
        vector=query_embedding,
        top_k=top_k,
        include_metadata=True,
        filter=metadata_filter,
    )

    sources = []

    for source_number, match in enumerate(result.matches, start=1):
        metadata = match.metadata or {}

        sources.append(
            {
                "source_id": f"S{source_number}",
                "vector_id": match.id,
                "score": float(match.score),
                "paper_id": metadata.get("paper_id"),
                "title": metadata.get("title", "Unknown paper"),
                "page": metadata.get("page"),
                "text": metadata.get("text", ""),
            }
        )

    return sources

def build_context(sources):
    context_parts = []

    for source in sources:
        context_parts.append(
            f"[{source['source_id']}]\n"
            f"Paper: {source['title']}\n"
            f"Page: {source['page']}\n"
            f"Passage: {source['text']}"
        )

    return "\n\n".join(context_parts)

def generate_answer(question, sources, retry = False,):

    if not sources:
        return "I could not find relevant evidence in the uploaded papers."

    context = build_context(sources)

    retry_instruction = ""

    if retry:
        retry_instruction = """
Your previous response had invalid or missing citations.
Be especially strict about citing the supplied source IDs.
"""

    prompt = f"""
You are a research-paper assistant.

Answer the user's question using ONLY the supplied passages.

Rules:
1. Do not use outside knowledge.
2. Cite factual statements using source IDs such as [S1] or [S2].
3. Only cite source IDs that appear below.
4. Do not claim that a paper says something unless its passage supports it.
5. When papers disagree, describe the disagreement.
6. If the passages do not contain enough evidence, say:
   "The retrieved passages do not contain enough evidence to answer this."
7. Do not invent authors, results, datasets, metrics, page numbers, or methods.
8. Give a direct answer before additional explanation.
9. Format the answer in Markdown (use **bold**, lists, and short headings when helpful).
10. Write math in KaTeX form with $...$ or $$...$$ (example: $d_E$, $e(C_i)$). Do not escape underscores as \\_.

{retry_instruction}

User question:
{question}

Retrieved sources:
{context}
"""

    response = llm.invoke(prompt)
    return str(response).strip()


def validate_citations(answer, sources):
    valid_source_ids = {source["source_id"] for source in sources}
    cited_source_ids = set(re.findall(r"\[(S\d+)\]", answer))
    
    insufficient_answer = "do not contain enough evidence" in answer.lower() or "could not find relevant evidence" in answer.lower()
    if insufficient_answer:
        return True
    if not cited_source_ids:
        return False

    return cited_source_ids.issubset(valid_source_ids)








