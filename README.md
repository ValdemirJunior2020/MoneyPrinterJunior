# Ollama Video Studio

A fresh local-first AI video studio for Windows 11. It uses Ollama `qwen3:8b` for script/scene planning, Chatterbox for expressive narration, Wikimedia Commons / Internet Archive / optional Pexels for media, and FFmpeg for final rendering.

## Start on Windows

1. Install Docker Desktop, Ollama, and FFmpeg.
2. Run `INSTALL.bat` once.
3. Run `START.bat`.
4. Open `http://localhost:5186`.

Pexels is optional. Put your API key in `.env` as `PEXELS_API_KEY=...`. Never commit `.env`.

## Optional VoiceStudio narration on Windows

MoneyPrinterJunior can use [VoiceStudio](https://github.com/debpalash/VoiceStudio) as a second narration engine. Ollama still plans the visuals for pasted scripts. Select **Preserve** to use the words you supplied.

1. Start Docker Desktop and open PowerShell in the MoneyPrinterJunior folder. If you are setting up the project for the first time, run `INSTALL.bat` to create `.env`.
2. Run `[guid]::NewGuid().ToString("N")` in PowerShell. Put the generated key in the project's `.env` as `VOICESTUDIO_API_KEY=<your key>`.
3. Run `docker compose up -d --build --wait frontend`, then run `docker compose up -d voicestudio`. Open [VoiceStudio](http://localhost:3900), enter the same key, then install and activate a speech engine in its model manager. Generate a short sample there to confirm the engine is ready.
4. Open [MoneyPrinterJunior](http://localhost:5186), paste a script in **Script** mode, choose **Preserve**, and select **Narration Engine → VoiceStudio**. Leave the voice ID blank to use the active engine's default voice. For a saved voice, use its ID from VoiceStudio's `GET /v1/audio/voices` response.

The included Docker profile uses CPU inference. For a separate [VoiceStudio Windows desktop installation](https://github.com/debpalash/VoiceStudio/releases/latest), use the x64 installer. To connect an existing VoiceStudio server, set `VOICESTUDIO_URL` and, if required, `VOICESTUDIO_API_KEY` in `.env`, and recreate the backend with `docker compose up -d backend`. The server must be reachable from the Docker backend. A Windows host service reachable by Docker Desktop on port 3900 uses `http://host.docker.internal:3900`.

Long scripts are sent in chunks and joined into one WAV. Final runtime follows the generated narration. Check the chosen engine's model license before monetizing videos. VoiceStudio's default OmniVoice model weights are labeled noncommercial.

### Kokoro narration

[Windows Voice Agent](https://github.com/vsukhwani/windows-voice-agent) uses Kokoro for its spoken replies. MoneyPrinterJunior uses the [Kokoro speech engine](https://github.com/remsky/Kokoro-FastAPI) through its text-to-speech API.

With MoneyPrinterJunior running, run `docker compose up -d kokoro` from the project folder. Select **Narration Engine → Kokoro** in MoneyPrinterJunior and pick a voice. You can start each optional engine independently so image download errors do not interrupt the video studio or the other engine.

## Important architecture choices

- Ollama runs on Windows and is reached from Docker through `host.docker.internal:11434`.
- Chatterbox is isolated in its own Python 3.11 service because its ML dependencies are heavier than the FastAPI app.
- The backend stores generated task metadata under `storage/tasks/<task-id>` and downloaded media under `storage/local_videos/auto_media/<task-id>`.
- The target duration guides script length. Once narration exists, FFprobe duration becomes the timeline source of truth.
- Existing pasted scripts are preserved unless Rewrite / Expand / Shorten / Improve is explicitly selected.

## Chatterbox on AMD Windows

The default `TTS_DEVICE=cpu` is deliberate. Official Chatterbox supports CPU, while CUDA is for NVIDIA GPUs. Change `TTS_DEVICE` only when you have a tested PyTorch device path. CPU synthesis can be slow for long narration.

## Optional n8n

Normal video generation does not depend on n8n. To start it locally:

`docker compose --profile automation up -d n8n`

Set local credentials in `.env` before using it.

## Tests

`TEST.bat` validates Python compilation/tests, frontend TypeScript/build, Docker Compose config, service health, media provider probes, FFmpeg/FFprobe, Ollama model availability, Chatterbox profiles/synthesis, and Playwright UI checks when the required local services are available.
