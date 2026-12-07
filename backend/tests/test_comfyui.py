import json
from functools import partial

import httpx
import pytest

from app.services.media import comfyui


@pytest.mark.asyncio
async def test_comfyui_generates_and_downloads_square_scene(monkeypatch, tmp_path):
    png = b"\x89PNG\r\n\x1a\n" + b"example PNG payload"
    calls = []

    def respond(request):
        calls.append(request.url.path)
        if request.url.path == "/prompt":
            workflow = json.loads(request.content)["prompt"]
            assert workflow["1"]["inputs"]["ckpt_name"] == "local-sdxl.safetensors"
            assert workflow["2"]["inputs"]["text"] == "Sunrise breaking over a dark ridge"
            assert workflow["4"]["inputs"]["width"] == workflow["4"]["inputs"]["height"] == 1024
            return httpx.Response(200, json={"prompt_id": "scene-id"})
        if request.url.path == "/history/scene-id":
            return httpx.Response(200, json={"scene-id": {
                "status": {"completed": True},
                "outputs": {"7": {"images": [{"filename": "scene.png", "subfolder": "", "type": "output"}]}},
            }})
        assert request.url.params["filename"] == "scene.png"
        return httpx.Response(200, content=png)

    monkeypatch.setattr(comfyui.settings, "comfyui_checkpoint", "local-sdxl.safetensors")
    monkeypatch.setattr(
        comfyui.httpx, "AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)),
    )
    output = tmp_path / "scene-001.png"
    assert await comfyui.generate_scene_image("Sunrise breaking over a dark ridge", "1:1", output) == output
    assert output.read_bytes() == png
    assert calls == ["/prompt", "/history/scene-id", "/view"]
