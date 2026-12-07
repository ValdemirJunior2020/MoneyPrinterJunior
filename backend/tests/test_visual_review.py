import json
from functools import partial

import httpx
import pytest

from app.schemas import Scene
from app.services.media import review, selector
from app.services.media.base import MediaCandidate
from app.services.media.scoring import relevance_score


@pytest.fixture
def scene():
    return Scene(
        scene_number=1, narration="O amanhecer rompe a escuridão.",
        search_query="sunrise dark ridge", alternate_query="sunrise hills",
        visual_type="landscape", estimated_seconds=8,
        image_prompt="First light crossing a dark mountain ridge",
    )


def test_explicit_stock_metadata_cannot_win_by_matching_query():
    assert relevance_score(
        "sunrise nude woman", "Sunrise with nude woman", "", "wikimedia",
    ) == 0
    assert relevance_score(
        "river forest", "River in the forest", "", "wikimedia", "Nudez",
    ) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(("family_safe", "matches_scene", "expected"), [
    (True, True, True),
    (True, False, False),
    (False, True, False),
])
async def test_vision_requires_safety_and_scene_match(
    tmp_path, monkeypatch, scene, family_safe, matches_scene, expected,
):
    async def fake_ffmpeg(cmd):
        from pathlib import Path
        Path(cmd[-1]).write_bytes(b"preview")
        return ""

    def respond(request):
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["model"] == review.VISION_MODEL
        assert payload["messages"][1]["images"] == ["cHJldmlldw=="]
        assert scene.narration in payload["messages"][1]["content"]
        return httpx.Response(200, json={"message": {"content": json.dumps({
            "family_safe": family_safe, "matches_scene": matches_scene,
        })}})

    monkeypatch.setattr(review, "_run", fake_ffmpeg)
    monkeypatch.setattr(review.httpx, "AsyncClient", partial(
        httpx.AsyncClient, transport=httpx.MockTransport(respond),
    ))
    assert await review.approve_review_frame(tmp_path / "frame.png", scene) is expected


@pytest.mark.asyncio
async def test_missing_visual_model_reports_install_command(monkeypatch):
    monkeypatch.setattr(review.httpx, "AsyncClient", partial(
        httpx.AsyncClient, transport=httpx.MockTransport(lambda _: httpx.Response(404)),
    ))
    with pytest.raises(RuntimeError, match="ollama pull qwen3-vl"):
        await review.require_visual_model()


@pytest.mark.asyncio
async def test_stock_search_provides_alternatives_without_repeating_media(monkeypatch, scene):
    async def fake_search(provider, query, aspect):
        titles = ["A", "B"] if query == scene.search_query else ["A", "C"]
        return [
            MediaCandidate(provider, name, f"https://example.com/{name}.jpg", "", score=0.75)
            for name in titles
        ]

    monkeypatch.setattr(selector, "_search", fake_search)
    candidates = [
        candidate.title async for candidate in selector.iter_media_candidates(scene, "1:1", "wikimedia")
    ]
    assert candidates == ["A", "B", "C"]


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["wikimedia", "comfyui"])
@pytest.mark.parametrize("alternate_approved", [True, False])
async def test_pipeline_can_only_render_approved_media(
    source, alternate_approved, tmp_path, monkeypatch, scene,
):
    from unittest.mock import AsyncMock

    from app.schemas import CreateVideoRequest, ScenePlan
    from app.services import pipeline
    from app.services.ollama import ScriptDraft
    from app.services.task_store import read_status

    monkeypatch.setattr(pipeline.settings, "storage_root", tmp_path)
    monkeypatch.setattr(pipeline.settings, "local_video_root", tmp_path)
    monkeypatch.setattr(pipeline.settings, "amd_narration", False)
    monkeypatch.setattr(pipeline, "require_visual_model", AsyncMock())
    monkeypatch.setattr(pipeline, "transform_script", AsyncMock(return_value=ScriptDraft(
        title="A luz", script=scene.narration,
    )))
    monkeypatch.setattr(pipeline, "plan_scenes", AsyncMock(return_value=ScenePlan(
        title="A luz", target_duration_seconds=60, scenes=[scene],
    )))
    monkeypatch.setattr(pipeline, "synthesize_with_fallback", AsyncMock(return_value={}))
    monkeypatch.setattr(pipeline, "probe_duration", AsyncMock(return_value=8))
    monkeypatch.setattr(pipeline, "assemble_visuals", AsyncMock())
    monkeypatch.setattr(pipeline, "render_video", AsyncMock())

    async def candidates(*args):
        for name in ("unwanted", "alternate"):
            yield MediaCandidate(source, name, f"https://example.com/{name}.jpg", "", score=0.8)

    async def downloaded(candidate, folder, scene_number):
        file = folder / "download.png"
        file.write_text(candidate.title)
        return file

    async def generated(prompt, aspect, file):
        file.write_text(next(generation))
        return file

    async def prepare(path, frame, *args, **kwargs):
        frame.write_bytes(path.read_bytes())

    async def neutral(file, aspect):
        file.write_text("neutral")
        return file

    generation = iter(("unwanted", "alternate"))
    monkeypatch.setattr(pipeline, "iter_media_candidates", candidates)
    monkeypatch.setattr(pipeline, "download_candidate", downloaded)
    monkeypatch.setattr(pipeline, "generate_scene_image", generated)
    monkeypatch.setattr(pipeline, "prepare_review_frame", prepare)
    monkeypatch.setattr(pipeline, "approve_review_frame", AsyncMock(side_effect=[False, alternate_approved]))
    monkeypatch.setattr(pipeline, "_neutral_visual", neutral)
    prepare_clip = AsyncMock()
    monkeypatch.setattr(pipeline, "prepare_visual_clip", prepare_clip)
    request = CreateVideoRequest(
        mode="script", duration_minutes=1, narration_style="Calm", script=scene.narration,
        media_source=source, subtitles={"enabled": False},
    )
    await pipeline.run_pipeline("visual-review-test", request)
    status = read_status("visual-review-test")
    assert status.state == "complete", status.error
    assert status.neutral_scenes == (0 if alternate_approved else 1)
    assert prepare_clip.await_args.args[0].read_text() == ("alternate" if alternate_approved else "neutral")
