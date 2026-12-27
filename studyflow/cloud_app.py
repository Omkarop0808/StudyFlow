"""Lightweight cloud FastAPI app for StudyFlow (frontend + backend in one deploy).

Serves the complete interactive StudyFlow web UI and all 9 live Sarvam AI products
without requiring heavy local ML dependencies (Whisper, Kokoro, FastEmbed).
Runs on Render, Railway, Fly.io, or any Python host with `SARVAM_API_KEY` set.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from . import sarvam
from .config import ROOT, settings

app = FastAPI(
    title="StudyFlow — Sarvam AI Cloud",
    description="Multilingual, source-grounded AI study companion powered by 9 Sarvam AI products.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(sarvam.SarvamError)
async def _sarvam_error(_, error: sarvam.SarvamError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


class TTSBody(BaseModel):
    text: str
    language: str = "en"
    speaker: str | None = None


class TranslateBody(BaseModel):
    text: str
    target_language: str = "hi"
    source_language: str = "auto"
    mode: str = "modern-colloquial"


class TutorAskBody(BaseModel):
    question: str
    context: str = ""
    language: str = "en"
    verify_with_prism: bool = True


class PrismVerifyBody(BaseModel):
    answer: str
    excerpt: str


class DocAIUploadBody(BaseModel):
    filename: str
    content_type: str = "application/pdf"


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "studyflow", "sarvam_configured": sarvam.configured()}


@app.get("/api/sarvam/status")
def sarvam_status() -> dict[str, Any]:
    return sarvam.status()


@app.post("/api/sarvam/tutor")
def sarvam_tutor(body: TutorAskBody) -> dict[str, Any]:
    """Answer a student question grounded in pasted course material using Sarvam 105B,
    optionally verifying grounding with Sarvam Prism."""
    question = body.question.strip()
    if not question:
        raise sarvam.SarvamError("question cannot be empty")
    lang_label = sarvam.language_prompt(body.language)
    context = body.context.strip()
    system = (
        f"You are StudyFlow, a strict source-grounded study tutor for Indian students. "
        f"Answer clearly and concisely in {lang_label}. "
        f"Keep math formulas in LaTeX between $...$. "
        + (
            "Answer ONLY using the provided course excerpt. If the excerpt does not cover the question, explicitly say so."
            if context
            else "No course excerpt was provided; give a clear, accurate beginner-friendly explanation."
        )
    )
    user_content = (
        f"Course excerpt:\n{context[:3500]}\n\nStudent question: {question}"
        if context
        else f"Student question: {question}"
    )
    result = sarvam.token_factory_chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user_content}],
        model=settings.sarvam_chat_model,
        temperature=0.2,
        max_tokens=600,
    )
    answer = result["text"].strip()
    verification: dict[str, Any] | None = None
    if body.verify_with_prism and context and answer:
        try:
            verification = sarvam.prism_verify_grounding(answer, context)
        except sarvam.SarvamError as err:
            verification = {"model": "sarvam-prism", "decision": "unavailable", "detail": str(err)}
    return {
        "answer": answer,
        "language": body.language,
        "model": result["model"],
        "grounded": bool(context),
        "prism": verification,
    }


@app.post("/api/sarvam/tts")
def sarvam_tts(body: TTSBody) -> Response:
    audio = sarvam.tts(body.text, language=body.language, speaker=body.speaker)
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "public, max-age=86400"})


@app.post("/api/sarvam/stt")
async def sarvam_stt(
    file: UploadFile = File(...),
    language_code: str = Form("unknown"),
    mode: str = Form("transcribe"),
) -> dict[str, Any]:
    audio_bytes = await file.read()
    return sarvam.stt(
        audio_bytes,
        filename=file.filename or "question.webm",
        content_type=file.content_type or "audio/webm",
        language_code=language_code,
        mode=mode,
    )


@app.post("/api/sarvam/translate")
def sarvam_translate(body: TranslateBody) -> dict[str, Any]:
    return sarvam.translate(
        body.text,
        target_language=body.target_language,
        source_language=body.source_language,
        mode=body.mode,
    )


@app.post("/api/sarvam/prism/verify")
def sarvam_prism_verify(body: PrismVerifyBody) -> dict[str, Any]:
    return sarvam.prism_verify_grounding(body.answer, body.excerpt)


@app.post("/api/sarvam/dictate")
async def sarvam_dictate(
    file: UploadFile = File(...),
    language_code: str = Form("unknown"),
) -> dict[str, Any]:
    audio_bytes = await file.read()
    return sarvam.dictate_notes(
        audio_bytes,
        filename=file.filename or "notes.webm",
        content_type=file.content_type or "audio/webm",
        language_code=language_code,
    )


@app.post("/api/sarvam/document-ai/upload")
def sarvam_document_ai_upload(body: DocAIUploadBody) -> dict[str, Any]:
    return sarvam.document_ai_create_upload(body.filename, body.content_type)


@app.get("/api/sarvam/document-ai/jobs/{job_id}")
def sarvam_document_ai_status(job_id: str) -> dict[str, Any]:
    return sarvam.document_ai_job_status(job_id)


@app.post("/api/sarvam/voice-agent/turn")
async def sarvam_voice_agent_turn(
    file: UploadFile = File(...),
    language: str = Form("en"),
    course_context: str = Form(""),
) -> dict[str, Any]:
    audio_bytes = await file.read()
    return sarvam.voice_agent_turn(
        audio_bytes,
        filename=file.filename or "turn.webm",
        content_type=file.content_type or "audio/webm",
        language=language,
        course_context=course_context,
    )


@app.get("/")
def index() -> FileResponse:
    cloud_html = ROOT / "web" / "cloud.html"
    return FileResponse(cloud_html, headers={"Cache-Control": "no-cache"})


@app.get("/web/{asset_path:path}")
def static_asset(asset_path: str) -> Response:
    root = (ROOT / "web").resolve()
    target = (root / asset_path).resolve()
    if root not in target.parents or not target.exists():
        return JSONResponse({"detail": "not found"}, status_code=404)
    return FileResponse(target)
