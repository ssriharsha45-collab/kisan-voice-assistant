from __future__ import annotations

from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from services.assistant import AskRequest, AskResponse, handle_ask

# Load .env from backend directory if present
load_dotenv(Path(__file__).resolve().parent / ".env")

app = FastAPI(
    title="Kisan Voice Assistant API",
    description="PS 14: Multilingual Voice Assistant for Farmers (Grounded Weather, Mandi & Schemes)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "kisan-voice-assistant"}


@app.post("/api/ask", response_model=AskResponse)
async def ask_assistant(payload: AskRequest) -> AskResponse:
    return await handle_ask(payload)
