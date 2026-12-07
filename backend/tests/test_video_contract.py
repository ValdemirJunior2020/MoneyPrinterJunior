from app.services import video
from app.schemas import CreateVideoRequest

# This is the backend service contract expected by the application pipeline/UI API layer.
REQUIRED_VIDEO_FUNCTIONS = [
    'probe_duration',
    'prepare_visual_clip',
    'assemble_visuals',
    'render_video',
    'ken_burns_filter',
    'safe_media_path',
]


def test_video_service_contract_exists():
    missing = [name for name in REQUIRED_VIDEO_FUNCTIONS if not hasattr(video, name)]
    assert missing == []


def test_square_request_uses_a_1000_pixel_frame():
    request = CreateVideoRequest(
        mode="script", script="Ainda há luz em você.", duration_minutes=3,
        narration_style="Calm", aspect="1:1", narration_provider="kokoro",
        narration_voice="pf_dora",
    )
    assert video.frame_dimensions(request.aspect) == (1000, 1000)
