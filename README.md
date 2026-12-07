# Ollama Video Studio

A fresh local-first AI video studio for Windows 11. It uses Ollama `qwen3:8b` for script/scene planning, Chatterbox for expressive narration, Wikimedia Commons / Internet Archive / optional Pexels for media, and FFmpeg for final rendering.

## Start on Windows

1. Install Docker Desktop and Ollama.
2. Double-click `START.bat`. It starts Docker Desktop and Ollama when needed, downloads the Ollama model if missing, opens MoneyPrinterJunior at `http://127.0.0.1:5186`, and starts Kokoro and VoiceStudio independently. Initial image downloads can take several minutes.

Pexels is optional. Put your API key in `.env` as `PEXELS_API_KEY=...`. Never commit `.env`.

### AMD Radeon narration on Windows

1. Install [VoiceStudio for Windows x64](https://voicestudio.sh/download) and finish its desktop setup. In **Model Catalogue**, install **OmniVoice GGUF**. Close VoiceStudio before the first AMD launch so its new Windows process inherits the Vulkan setting.
2. Double-click `START-AMD.bat`. It opens native VoiceStudio and only builds the MoneyPrinterJunior frontend and backend. In VoiceStudio, check **Compute device** for Vulkan and your Radeon model, then generate a sample. If the device says CPU, address the Vulkan driver or model setup before continuing. VoiceStudio can fall back to CPU after a driver failure.
3. In MoneyPrinterJunior, select **Narration Engine → VoiceStudio**. AMD mode requests the `omnivoice-gguf` model from the Windows host and uses multilingual subtitles. To diagnose a rejected connection, confirm that VoiceStudio is running locally on port 3900 and Docker Desktop can reach it at `host.docker.internal:3900`.

If the launcher cannot locate a custom installation, set `VOICESTUDIO_EXE` to the full path to the installed executable, then run `START-AMD.bat` from the same terminal.

## Optional VoiceStudio narration on Windows

MoneyPrinterJunior can use [VoiceStudio](https://github.com/debpalash/VoiceStudio) as a second narration engine. Ollama still plans the visuals for pasted scripts. Select **Preserve** to use the words you supplied.

1. Run `START.bat`. It creates a local `VOICESTUDIO_API_KEY` in `.env` when needed and keeps your existing key.
2. Open [VoiceStudio](http://127.0.0.1:3900), enter the key from `.env`, then install and activate a speech model. Generate a short sample there to confirm the model is ready.
3. In [MoneyPrinterJunior](http://127.0.0.1:5186), paste a script in **Script** mode, choose **Preserve**, and select **Narration Engine → VoiceStudio**. Leave the voice ID blank to use the active engine's default voice. For a saved voice, use its ID from VoiceStudio's `GET /v1/audio/voices` response.

The included Docker profile uses CPU inference. For a separate [VoiceStudio Windows desktop installation](https://github.com/debpalash/VoiceStudio/releases/latest), use the x64 installer. To connect an existing VoiceStudio server, set `VOICESTUDIO_URL` and, if required, `VOICESTUDIO_API_KEY` in `.env`, and recreate the backend with `docker compose up -d backend`. The server must be reachable from the Docker backend. A Windows host service reachable by Docker Desktop on port 3900 uses `http://host.docker.internal:3900`.

Long scripts are sent in chunks and joined into one WAV. Final runtime follows the generated narration. Check the chosen engine's model license before monetizing videos. VoiceStudio's default OmniVoice model weights are labeled noncommercial.

### Kokoro narration

[Windows Voice Agent](https://github.com/vsukhwani/windows-voice-agent) uses Kokoro for its spoken replies. MoneyPrinterJunior uses the [Kokoro speech engine](https://github.com/remsky/Kokoro-FastAPI) through its text-to-speech API.

`START.bat` starts Kokoro automatically. Select **Narration Engine → Kokoro** in MoneyPrinterJunior and pick a voice.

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

### Scene visuals and narration

**Auto (stock media)** searches for subjects from each passage. The app uses the local Ollama vision model to check that the actual frame suits both the narration and an all-ages audience. When a provider returns footage, the video uses the reviewed still frame from that footage. If nothing passes review, the scene uses a neutral frame. With subtitles enabled, the app uses the narration's word timestamps to align scene changes.

The Windows launcher downloads `qwen3-vl:2b-instruct` (1.9 GB) on the first run that needs it. When starting outside the launcher, install the model with `ollama pull qwen3-vl:2b-instruct`. Generated ComfyUI images pass through the same review.

**Generate images (ComfyUI)** creates one image per scene using the scene's visual prompt. Start ComfyUI with an SDXL checkpoint and make its API reachable from Docker. Use port 8188 on the Windows host, or configure a different address in `.env`:

```dotenv
COMFYUI_URL=http://host.docker.internal:8188
COMFYUI_CHECKPOINT=your-installed-sdxl-checkpoint.safetensors
```

Use the exact checkpoint filename listed in ComfyUI. Restart the backend so it reads the updated environment. Choose **Generate images (ComfyUI)** in the video form. The 1:1 video preset exports at 1000 × 1000.

**Narration Speed** changes the pace while preserving pitch. **Reflective** and **Dramatic** add pauses at blank lines for VoiceStudio and Kokoro. For a more expressive tone or a specific accent in AMD mode, save a voice profile in VoiceStudio with a reference recorded in the intended delivery, then select it in the video form. The AMD launcher still uses OmniVoice GGUF for speech generation.
