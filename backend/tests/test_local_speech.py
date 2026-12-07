import io
import json
import wave
from functools import partial

import httpx
import pytest

from app.schemas import CreateVideoRequest
from app.services import local_speech


def test_older_requests_keep_chatterbox():
    request = CreateVideoRequest(
        mode="script", script="My narration.", duration_minutes=6, narration_style="Sermon"
    )
    assert request.narration_provider == "chatterbox"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "server", "model", "voice", "authorization", "amd_narration"),
    [
        ("voicestudio", "voicestudio:3900", "tts-1", "alloy", "Bearer test-key", False),
        ("kokoro", "kokoro:8880", "kokoro", "af_heart", None, False),
        ("voicestudio", "host.docker.internal:3900", "omnivoice-gguf", "alloy", "Bearer test-key", True),
    ],
)
async def test_long_narration_joins_chunks(
    monkeypatch, tmp_path, provider, server, model, voice, authorization, amd_narration
):
    paragraph = "Faith begins. " * 160
    script = "\n\n".join(paragraph.strip() for _ in range(3))
    sent = []

    def speak(request):
        assert request.url.netloc.decode() == server
        assert request.url.path == "/v1/audio/speech"
        assert request.headers.get("authorization") == authorization
        body = json.loads(request.content)
        assert body["model"] == model
        assert body["voice"] == voice
        assert body["response_format"] == "wav"
        assert len(body["input"]) <= local_speech.MAX_CHUNK_CHARACTERS
        sent.append(body["input"])
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes([len(sent), 0]) * 240)
        return httpx.Response(200, content=buffer.getvalue())

    monkeypatch.setattr(local_speech.settings, "voicestudio_api_key", "test-key")
    monkeypatch.setattr(local_speech.settings, "amd_narration", amd_narration)
    if amd_narration:
        monkeypatch.setattr(local_speech.settings, "voicestudio_url", f"http://{server}")
    monkeypatch.setattr(
        local_speech.httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(speak))
    )
    output = tmp_path / "narration.wav"
    result = await local_speech.synthesize_local_speech(provider, script, "", output)

    assert sent == [paragraph.strip()] * 3
    assert result == {"engine": provider, "voice": voice, "chunks": 3}
    with wave.open(str(output), "rb") as audio:
        assert audio.getframerate() == 24000
        assert audio.readframes(720) == b"".join(bytes([i, 0]) * 240 for i in (1, 2, 3))


@pytest.mark.asyncio
async def test_first_chunk_failure_preserves_existing_narration(monkeypatch, tmp_path):
    transport = httpx.MockTransport(lambda request: httpx.Response(401))
    client = httpx.AsyncClient(transport=transport)
    monkeypatch.setattr(local_speech.httpx, "AsyncClient", lambda **kwargs: client)
    output = tmp_path / "narration.wav"
    output.write_bytes(b"previous audio")

    with pytest.raises(RuntimeError, match="VoiceStudio chunk 1/1 returned HTTP 401"):
        await local_speech.synthesize_local_speech("voicestudio", "My narration.", "", output)

    assert output.read_bytes() == b"previous audio"
    assert list(tmp_path.iterdir()) == [output]


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "body", "message"), [
    (400, {"error": {"message": "Select a reference voice before generating."}},
     "Select a reference voice before generating."),
    (403, {"detail": "Licence not accepted for the selected model."},
     "Licence not accepted for the selected model."),
])
async def test_voicestudio_rejection_exposes_provider_message(monkeypatch, tmp_path, status, body, message):
    transport = httpx.MockTransport(lambda request: httpx.Response(
        status, json=body,
    ))
    monkeypatch.setattr(
        local_speech.httpx, "AsyncClient", partial(httpx.AsyncClient, transport=transport)
    )
    output = tmp_path / "narration.wav"
    with pytest.raises(RuntimeError) as error:
        await local_speech.synthesize_local_speech("voicestudio", "Bom dia.", "", output)
    assert str(error.value) == f"VoiceStudio chunk 1/1 returned HTTP {status}. {message}"

    assert not output.exists()
