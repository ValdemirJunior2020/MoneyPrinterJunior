from __future__ import annotations

import io
import re
import tempfile
import wave
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import httpx

from app.config import settings


MAX_CHUNK_CHARACTERS = 3900
KOKORO_PORTUGUESE_VOICES = {"pf_dora", "pm_alex", "pm_santa"}
PARAGRAPH_END = re.compile(r"\n[ \t]*\n")
SENTENCE_END = re.compile(r"(?<=[.!?。！？])\s+")
WORD_END = re.compile(r"\s+")


def split_narration(text: str) -> Iterator[str]:
    remaining = text.strip()
    while len(remaining) > MAX_CHUNK_CHARACTERS:
        window = remaining[:MAX_CHUNK_CHARACTERS]
        cut = MAX_CHUNK_CHARACTERS
        for boundary in (PARAGRAPH_END, SENTENCE_END, WORD_END):
            last = None
            for match in boundary.finditer(window, MAX_CHUNK_CHARACTERS // 2):
                last = match
            if last is not None:
                cut = last.end()
                break
        yield remaining[:cut].rstrip()
        remaining = remaining[cut:].lstrip()
    if remaining:
        yield remaining


def _speech_rejection(response: httpx.Response) -> str:
    if response.status_code not in {400, 401, 403, 422}:
        return ""
    try:
        body = response.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    error = body.get("error")
    detail = error.get("message") if isinstance(error, dict) else None
    if not isinstance(detail, str) or not detail.strip():
        detail = body.get("detail")
    if isinstance(detail, dict):
        detail = detail.get("message")
    if not isinstance(detail, str):
        return ""
    if settings.voicestudio_api_key:
        detail = detail.replace(settings.voicestudio_api_key, "[redacted]")
    return " ".join(detail.split())[:320]


async def synthesize_local_speech(provider: str, text: str, voice: str, output: Path) -> dict:
    is_kokoro = provider == "kokoro"
    label = "Kokoro" if is_kokoro else "VoiceStudio"
    chunks = list(split_narration(text))
    if not chunks:
        raise ValueError(f"{label} requires narration text.")

    base_url = settings.kokoro_url if is_kokoro else settings.voicestudio_url
    endpoint = f"{base_url.rstrip('/')}/v1/audio/speech"
    voice = voice.strip() or ("af_heart" if is_kokoro else "alloy")
    model = "kokoro" if is_kokoro else ("omnivoice-gguf" if settings.amd_narration else "tts-1")
    payload: dict[str, str | bool] = {
        "model": model,
        "voice": voice,
        "response_format": "wav",
    }
    if is_kokoro:
        payload["stream"] = False
    headers = {}
    if not is_kokoro and settings.voicestudio_api_key:
        headers["Authorization"] = f"Bearer {settings.voicestudio_api_key}"

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temporary = Path(directory) / "narration.wav"
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(900, connect=5), headers=headers, trust_env=False
        ) as client:
            with ExitStack() as stack:
                joined = None
                audio_format = None
                for index, chunk in enumerate(chunks, start=1):
                    location = f"{label} chunk {index}/{len(chunks)}"
                    try:
                        response = await client.post(
                            endpoint,
                            json={**payload, "input": chunk},
                        )
                        response.raise_for_status()
                    except httpx.HTTPStatusError as exc:
                        status = exc.response.status_code
                        hint = {
                            401: f"Check {label} authentication settings.",
                            403: f"Check {label} authentication settings.",
                            404: f"Check the {label} server URL and voice ID.",
                        }.get(status, f"Check the {label} model and server logs.")
                        rejection = _speech_rejection(exc.response)
                        if rejection:
                            hint = rejection
                        elif status == 400 and not is_kokoro and settings.amd_narration:
                            hint = "Select OmniVoice GGUF in VoiceStudio and test a sentence there."
                        raise RuntimeError(
                            f"{location} returned HTTP {status}. {hint}"
                        ) from exc
                    except httpx.RequestError as exc:
                        raise RuntimeError(
                            f"{location} could not finish. Check that {label} is running and reachable."
                        ) from exc

                    try:
                        with wave.open(io.BytesIO(response.content), "rb") as audio:
                            chunk_format = (audio.getnchannels(), audio.getsampwidth(), audio.getframerate())
                            frames = audio.readframes(audio.getnframes())
                            if not frames or len(frames) != audio.getnframes() * chunk_format[0] * chunk_format[1]:
                                raise ValueError("Empty or incomplete audio")
                            if joined is None:
                                audio_format = chunk_format
                                joined = stack.enter_context(wave.open(str(temporary), "wb"))
                                joined.setparams((*audio_format, 0, "NONE", "not compressed"))
                            if chunk_format != audio_format:
                                raise ValueError("Audio format changed between chunks")
                            joined.writeframes(frames)
                    except (wave.Error, EOFError, ValueError) as exc:
                        raise RuntimeError(
                            f"{location} returned invalid or incompatible WAV audio."
                        ) from exc
        temporary.replace(output)

    return {"engine": provider, "voice": voice, "chunks": len(chunks)}
