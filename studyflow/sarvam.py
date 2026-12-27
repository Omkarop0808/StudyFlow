"""Sarvam AI multi-model client for StudyFlow.

Integrates Sarvam's current production models into one clean module:

* **Chat / Reasoning (`sarvam-105b`, `sarvam-105b-conversations`)**: routed through the
  OpenAI-compatible client in `studyflow/llm.py` with `api-subscription-key` authentication.
* **Text-to-Speech (`bulbul:v4-flash`, fallback `bulbul:v3`)**: natural Indian-language
  narration for tutor read-aloud and lesson films, with local WAV caching.
* **Speech-to-Text (`saaras:v4`)**: code-mixed voice questions and lecture audio
  transcription (`mode="transcribe"`) or direct English translation (`mode="translate"`).
* **Text Translation (`mayura:v1`, `sarvam-translate:v1`)**: formula-preserving translation
  across 11 Indian languages + English + Hinglish.
"""
from __future__ import annotations

import base64
import hashlib
import io
import re
import wave
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from .config import settings

SARVAM_API_BASE = "https://api.sarvam.ai"

# Languages supported across Tutor, Bulbul TTS, Saaras STT, and Mayura/Sarvam Translate.
LANGUAGES: dict[str, dict[str, Any]] = {
    "en": {"label": "English", "native": "English", "bcp47": "en-IN", "prompt": "English (Indian academic style)", "mayura": True},
    "hi": {"label": "Hindi", "native": "हिंदी", "bcp47": "hi-IN", "prompt": "Hindi (Devanagari script)", "mayura": True},
    "hinglish": {"label": "Hinglish", "native": "Hinglish", "bcp47": "hi-IN", "prompt": "Hinglish (Hindi in Latin script mixed with English technical terms)", "mayura": True},
    "mr": {"label": "Marathi", "native": "मराठी", "bcp47": "mr-IN", "prompt": "Marathi (Devanagari script)", "mayura": True},
    "ta": {"label": "Tamil", "native": "தமிழ்", "bcp47": "ta-IN", "prompt": "Tamil", "mayura": True},
    "te": {"label": "Telugu", "native": "తెలుగు", "bcp47": "te-IN", "prompt": "Telugu", "mayura": True},
    "kn": {"label": "Kannada", "native": "ಕನ್ನಡ", "bcp47": "kn-IN", "prompt": "Kannada", "mayura": True},
    "bn": {"label": "Bengali", "native": "বাংলা", "bcp47": "bn-IN", "prompt": "Bengali", "mayura": True},
    "gu": {"label": "Gujarati", "native": "ગુજરાતી", "bcp47": "gu-IN", "prompt": "Gujarati", "mayura": True},
    "ml": {"label": "Malayalam", "native": "മലയാളം", "bcp47": "ml-IN", "prompt": "Malayalam", "mayura": True},
    "pa": {"label": "Punjabi", "native": "ਪੰਜਾਬੀ", "bcp47": "pa-IN", "prompt": "Punjabi (Gurmukhi script)", "mayura": True},
    "od": {"label": "Odia", "native": "ଓଡ଼ିଆ", "bcp47": "od-IN", "prompt": "Odia", "mayura": True},
}

_MATH_BLOCK = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$")


class SarvamError(RuntimeError):
    """Raised when a Sarvam AI API call fails or no API key is configured."""


def is_sarvam_url(url: str) -> bool:
    return "api.sarvam.ai" in (url or "").lower()


def configured() -> bool:
    return bool(settings.sarvam_api_key)


def status() -> dict[str, Any]:
    return {
        "configured": configured(),
        "provider": "sarvam" if is_sarvam_url(settings.llm_base_url) or configured() else "openai-compatible",
        "models": {
            "llm": settings.sarvam_chat_model,
            "tts": settings.sarvam_tts_model,
            "stt": settings.sarvam_stt_model,
            "translate": settings.sarvam_translate_model,
            "prism": "sarvam-prism",
            "document_ai": "doc-ai/v1",
            "token_factory": "v2/chat/completions",
            "dictate": settings.sarvam_stt_model,
            "voice_agent": f"{settings.sarvam_stt_model}->{settings.sarvam_chat_model}->{settings.sarvam_tts_model}",
        },
        "languages": [
            {"id": code, "label": info["label"], "native": info["native"], "bcp47": info["bcp47"]}
            for code, info in LANGUAGES.items()
        ],
    }


def _headers(json_content: bool = True) -> dict[str, str]:
    if not settings.sarvam_api_key:
        raise SarvamError(
            "SARVAM_API_KEY is not set. Add your Sarvam AI Indus dashboard key to .env as SARVAM_API_KEY."
        )
    out = {"api-subscription-key": settings.sarvam_api_key}
    if json_content:
        out["content-type"] = "application/json"
    return out


def language_bcp47(code: str) -> str:
    return LANGUAGES.get(code, LANGUAGES["en"])["bcp47"]


def language_prompt(code: str) -> str:
    return LANGUAGES.get(code, LANGUAGES["en"])["prompt"]


def clean_for_speech(text: str) -> str:
    """Strip markdown and LaTeX delimiters so Bulbul reads explanations naturally."""
    text = re.sub(r"\$\$[\s\S]+?\$\$", " (equation) ", text)
    text = re.sub(r"\$+", "", text)
    text = re.sub(r"[*_#`]+", "", text)
    text = (
        text.replace("&", " and ")
        .replace("≈", " approximately ")
        .replace("=", " equals ")
        .replace("≥", " at least ")
        .replace("≤", " at most ")
    )
    return " ".join(text.split())


def tts_cache_path(text: str, target_language: str, speaker: str, model: str) -> Path:
    import tempfile

    cache_dir = settings.data_dir / "tts_cache"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        cache_dir = Path(tempfile.gettempdir()) / "studyflow_tts_cache"
        cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(f"{model}|{speaker}|{target_language}|{text}".encode("utf-8")).hexdigest()[:16]
    return cache_dir / f"sarvam_{digest}.wav"


def tts(
    text: str,
    language: str = "en",
    speaker: str | None = None,
    model: str | None = None,
    pace: float = 1.0,
) -> bytes:
    """Synthesize speech with Sarvam Bulbul (`bulbul:v4-flash` with fallback to `bulbul:v3`).

    Returns raw WAV bytes and caches results locally in `data/tts_cache/`.
    """
    spoken = clean_for_speech(text)[:2400]
    if not spoken:
        raise SarvamError("nothing to synthesize")

    target_lang = language_bcp47(language)
    chosen_speaker = speaker or settings.sarvam_tts_speaker
    chosen_model = model or settings.sarvam_tts_model
    path = tts_cache_path(spoken, target_lang, chosen_speaker, chosen_model)
    if path.exists():
        return path.read_bytes()

    models_to_try = [chosen_model]
    if chosen_model != "bulbul:v3":
        models_to_try.append("bulbul:v3")

    last_error = "no attempt made"
    for candidate in models_to_try:
        payload: dict[str, Any] = {
            "inputs": [spoken],
            "target_language_code": target_lang,
            "speaker": chosen_speaker,
            "model": candidate,
            "pace": pace,
        }
        try:
            with httpx.Client(timeout=60) as client:
                response = client.post(
                    f"{settings.sarvam_api_base.rstrip('/')}/text-to-speech",
                    headers=_headers(),
                    json=payload,
                )
        except httpx.HTTPError as error:
            last_error = f"{candidate}: {type(error).__name__}"
            continue
        if response.status_code != 200:
            last_error = f"{candidate}: HTTP {response.status_code} {response.text[:240]}"
            continue
        audios = response.json().get("audios") or []
        if not audios:
            last_error = f"{candidate}: empty audio response"
            continue
        wav_bytes = base64.b64decode(audios[0])
        path.write_bytes(wav_bytes)
        return wav_bytes
    raise SarvamError(f"Bulbul TTS failed ({last_error})")


def tts_samples(
    text: str,
    language: str = "en",
    speaker: str | None = None,
    model: str | None = None,
) -> tuple[np.ndarray, int]:
    """Return mono float32 samples and sample rate from Sarvam Bulbul WAV bytes."""
    wav_bytes = tts(text, language=language, speaker=speaker, model=model)
    with wave.open(io.BytesIO(wav_bytes), "rb") as handle:
        sr = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32767.0
    if samples.size == 0:
        return samples, sr
    peak = float(np.abs(samples).max())
    if peak > 0:
        samples = samples * (0.85 / peak)
    return samples, sr


def stt(
    audio_bytes: bytes,
    filename: str = "question.webm",
    content_type: str = "audio/webm",
    language_code: str = "unknown",
    mode: str = "transcribe",
    model: str | None = None,
) -> dict[str, Any]:
    """Transcribe (or translate to English) audio using Sarvam Saaras (`saaras:v4`)."""
    if not audio_bytes:
        raise SarvamError("empty audio upload")
    chosen_model = model or settings.sarvam_stt_model
    data: dict[str, str] = {"model": chosen_model, "mode": mode}
    if language_code and language_code != "unknown":
        data["language_code"] = language_code
    files = {"file": (filename, audio_bytes, content_type or "audio/webm")}
    try:
        with httpx.Client(timeout=90) as client:
            response = client.post(
                f"{settings.sarvam_api_base.rstrip('/')}/speech-to-text",
                headers=_headers(json_content=False),
                data=data,
                files=files,
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Saaras STT network error: {type(error).__name__}") from error
    if response.status_code != 200:
        raise SarvamError(f"Saaras STT failed: HTTP {response.status_code} {response.text[:240]}")
    body = response.json()
    return {
        "transcript": (body.get("transcript") or "").strip(),
        "language_code": body.get("language_code") or language_code,
        "model": chosen_model,
        "mode": mode,
    }


def _mask_math(text: str) -> tuple[str, list[str]]:
    """Replace LaTeX formulas with stable tokens before translation so symbols stay intact."""
    formulas: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        idx = len(formulas)
        formulas.append(match.group(0))
        return f"[[MATH_{idx}]]"

    return _MATH_BLOCK.sub(_replace, text), formulas


def _unmask_math(text: str, formulas: list[str]) -> str:
    for idx, formula in enumerate(formulas):
        text = text.replace(f"[[MATH_{idx}]]", formula)
    return text


def translate(
    text: str,
    target_language: str = "hi",
    source_language: str = "auto",
    mode: str = "modern-colloquial",
    model: str | None = None,
) -> dict[str, Any]:
    """Translate text into an Indian language while preserving `$...$` LaTeX formulas."""
    if not text.strip():
        return {"translated_text": "", "target_language_code": language_bcp47(target_language), "model": "none"}
    if target_language == "en" and source_language == "en-IN":
        return {"translated_text": text, "target_language_code": "en-IN", "model": "passthrough"}

    masked, formulas = _mask_math(text)
    target_code = language_bcp47(target_language)
    chosen_model = model or (
        settings.sarvam_translate_model
        if LANGUAGES.get(target_language, {}).get("mayura", True)
        else "sarvam-translate:v1"
    )
    payload: dict[str, Any] = {
        "input": masked[:2000],
        "source_language_code": source_language,
        "target_language_code": target_code,
        "model": chosen_model,
    }
    if chosen_model == "mayura:v1":
        payload["mode"] = mode

    try:
        with httpx.Client(timeout=60) as client:
            response = client.post(
                f"{settings.sarvam_api_base.rstrip('/')}/translate",
                headers=_headers(),
                json=payload,
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Mayura translate network error: {type(error).__name__}") from error
    if response.status_code != 200:
        raise SarvamError(f"Translate failed: HTTP {response.status_code} {response.text[:240]}")
    translated = _unmask_math(response.json().get("translated_text") or "", formulas)
    return {
        "translated_text": translated,
        "source_language_code": response.json().get("source_language_code") or source_language,
        "target_language_code": target_code,
        "model": chosen_model,
    }


def prism_verify_grounding(
    answer: str,
    excerpt: str,
    model: str = "sarvam-prism",
) -> dict[str, Any]:
    """Use Sarvam Prism Decisions API (`POST /v2/systemone`) to score whether an answer
    is truly supported by its cited course excerpt (returns yes/no decision & probabilities).
    """
    if not answer.strip() or not excerpt.strip():
        raise SarvamError("both answer and excerpt are required for grounding verification")
    payload: dict[str, Any] = {
        "model": model,
        "question": "Is the tutor answer fully supported by the course excerpt below?",
        "options": ["yes", "no"],
        "context": f"Course excerpt:\n{excerpt[:3000]}\n\nTutor answer:\n{answer[:1500]}",
    }
    try:
        with httpx.Client(timeout=30) as client:
            response = client.post(
                f"{settings.sarvam_api_base.rstrip('/')}/v2/systemone",
                headers=_headers(),
                json=payload,
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Sarvam Prism network error: {type(error).__name__}") from error
    if response.status_code != 200:
        raise SarvamError(f"Sarvam Prism failed: HTTP {response.status_code} {response.text[:240]}")
    body = response.json()
    return {"model": model, "decision": body.get("decision") or body.get("answer"), "raw": body}


def token_factory_chat(
    messages: list[dict[str, Any]],
    model: str = "sarvam-105b",
    temperature: float = 0.2,
    max_tokens: int = 800,
) -> dict[str, Any]:
    """Call Sarvam Token Factory (`POST /v2/chat/completions`) for open-weight LLM fallback."""
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    try:
        with httpx.Client(timeout=90) as client:
            response = client.post(
                f"{settings.sarvam_api_base.rstrip('/')}/v2/chat/completions",
                headers=_headers(),
                json=payload,
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Token Factory network error: {type(error).__name__}") from error
    if response.status_code != 200:
        raise SarvamError(f"Token Factory failed: HTTP {response.status_code} {response.text[:240]}")
    body = response.json()
    text = ((body.get("choices") or [{}])[0].get("message") or {}).get("content", "")
    return {"model": model, "text": text, "usage": body.get("usage") or {}}


def document_ai_create_upload(filename: str, content_type: str = "application/pdf") -> dict[str, Any]:
    """Create an async upload job on Sarvam Document AI (`POST /doc-ai/v1/job/upload`)."""
    try:
        with httpx.Client(timeout=60) as client:
            response = client.post(
                f"{settings.sarvam_api_base.rstrip('/')}/doc-ai/v1/job/upload",
                headers=_headers(),
                json={"filename": filename, "content_type": content_type},
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Document AI network error: {type(error).__name__}") from error
    if response.status_code not in (200, 201):
        raise SarvamError(f"Document AI upload failed: HTTP {response.status_code} {response.text[:240]}")
    return response.json()


def document_ai_job_status(job_id: str) -> dict[str, Any]:
    """Check status of a Sarvam Document AI parse job (`GET /doc-ai/v1/job/{job_id}/status`)."""
    try:
        with httpx.Client(timeout=30) as client:
            response = client.get(
                f"{settings.sarvam_api_base.rstrip('/')}/doc-ai/v1/job/{job_id}/status",
                headers=_headers(json_content=False),
            )
    except httpx.HTTPError as error:
        raise SarvamError(f"Document AI status error: {type(error).__name__}") from error
    if response.status_code != 200:
        raise SarvamError(f"Document AI status failed: HTTP {response.status_code} {response.text[:240]}")
    return response.json()


def dictate_notes(
    audio_bytes: bytes,
    filename: str = "notes.webm",
    content_type: str = "audio/webm",
    language_code: str = "unknown",
) -> dict[str, Any]:
    """Dictate spoken study notes or lecture audio into clean punctuated text."""
    result = stt(
        audio_bytes,
        filename=filename,
        content_type=content_type,
        language_code=language_code,
        mode="transcribe",
    )
    cleaned = re.sub(r"\s+", " ", result["transcript"]).strip()
    if cleaned and cleaned[-1] not in ".?!।":
        cleaned += "."
    return {**result, "notes": cleaned, "feature": "dictate"}


def voice_agent_turn(
    audio_bytes: bytes,
    filename: str = "turn.webm",
    content_type: str = "audio/webm",
    language: str = "en",
    course_context: str = "",
) -> dict[str, Any]:
    """One interactive Voice Agent tutoring turn:
    Saaras STT -> Sarvam 105B concise reply -> Bulbul TTS WAV audio (base64).
    """
    heard = stt(
        audio_bytes,
        filename=filename,
        content_type=content_type,
        language_code=language_bcp47(language) if language != "hinglish" else "unknown",
        mode="transcribe",
    )
    transcript = heard["transcript"]
    if not transcript:
        raise SarvamError("no speech detected in audio turn")

    lang_label = language_prompt(language)
    system = (
        f"You are StudyFlow's live oral-quiz and doubt-solving voice tutor. "
        f"Answer clearly in 2 short spoken sentences in {lang_label}. "
        f"Stay strictly grounded in the course excerpt when provided."
    )
    user_msg = (
        f"Course excerpt:\n{course_context[:1800]}\n\nStudent said: {transcript}"
        if course_context.strip()
        else f"Student said: {transcript}"
    )
    reply = token_factory_chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user_msg}],
        model=settings.sarvam_chat_model,
        temperature=0.2,
        max_tokens=220,
    )
    answer = reply["text"].strip()
    audio_wav = tts(answer, language=language)
    return {
        "transcript": transcript,
        "answer": answer,
        "language": language,
        "audio_base64": base64.b64encode(audio_wav).decode("ascii"),
        "audio_mime": "audio/wav",
        "pipeline": ["saaras:v4", settings.sarvam_chat_model, settings.sarvam_tts_model],
        "feature": "voice_agent",
    }

