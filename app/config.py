import os

from dotenv import load_dotenv
from google import genai
from pinecone import Pinecone
from langchain_google_genai import GoogleGenerativeAI

load_dotenv()

GOOGLE_API_KEY = os.getenv("GEMINI_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_INDEX = os.getenv("PINECONE_INDEX")

gemini_client = genai.Client(api_key=GOOGLE_API_KEY)
llm = GoogleGenerativeAI(model="gemini-3.5-flash-lite", api_key=GOOGLE_API_KEY)

pinecone_client = Pinecone(api_key=PINECONE_API_KEY)
pinecone_index = pinecone_client.Index(PINECONE_INDEX)

PINECONE_NAMESPACE = "research-papers"
EMBEDDING_DIMENSION = 768







