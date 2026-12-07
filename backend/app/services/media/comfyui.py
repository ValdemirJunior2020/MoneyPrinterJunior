from __future__ import annotations

import asyncio
from pathlib import Path
from random import randrange

import httpx

from app.config import settings


def image_workflow(prompt: str, aspect: str, checkpoint: str) -> dict:
    width, height = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344)}[aspect]
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {
            "clip": ["1", 1], "text": "nudity, naked body, exposed buttocks, sexual pose, lingerie, gore, text, subtitles, logo, watermark, collage",
        }},
        "4": {"class_type": "EmptyLatentImage", "inputs": {
            "width": width, "height": height, "batch_size": 1,
        }},
        "5": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0],
            "latent_image": ["4", 0], "seed": randrange(2**32), "steps": 24,
            "cfg": 6.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
        }},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {
            "images": ["6", 0], "filename_prefix": "MoneyPrinterJunior/scene",
        }},
    }


async def generate_scene_image(prompt: str, aspect: str, output: Path) -> Path:
    workflow = image_workflow(prompt, aspect, settings.comfyui_checkpoint)
    try:
        async with httpx.AsyncClient(
            base_url=settings.comfyui_url.rstrip("/"), timeout=20, trust_env=False,
        ) as client:
            submitted = await client.post("/prompt", json={"prompt": workflow})
            if submitted.status_code == 400:
                raise RuntimeError(
                    "ComfyUI rejected the image workflow. Check COMFYUI_CHECKPOINT "
                    "matches an installed SDXL checkpoint and check the ComfyUI console."
                )
            submitted.raise_for_status()
            prompt_id = submitted.json()["prompt_id"]

            async with asyncio.timeout(600):
                while True:
                    history = await client.get(f"/history/{prompt_id}")
                    history.raise_for_status()
                    job = history.json().get(prompt_id, {})
                    if job.get("status", {}).get("status_str") == "error":
                        raise RuntimeError("ComfyUI could not generate this image. Check its console.")
                    if job.get("status", {}).get("completed"):
                        break
                    await asyncio.sleep(1)

            images = job.get("outputs", {}).get("7", {}).get("images", [])
            if not images:
                raise RuntimeError("ComfyUI completed the job without an image.")
            descriptor = {name: images[0][name] for name in ("filename", "subfolder", "type")}
            result = await client.get("/view", params=descriptor)
            result.raise_for_status()
            if not result.content.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RuntimeError("ComfyUI returned an invalid PNG.")
    except TimeoutError as exc:
        raise RuntimeError("ComfyUI did not finish this scene within 10 minutes.") from exc
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise RuntimeError(f"ComfyUI image request failed. Check the service at {settings.comfyui_url}.") from exc

    output.write_bytes(result.content)
    return output
