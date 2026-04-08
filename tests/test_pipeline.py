import json
from pathlib import Path

import pytest

from app.exceptions import ValidationError
from app.job_store import JobStore
from app.models import ScenePlanDocument, VoiceoverScript, WordTimingsDocument
from app.pipeline import PipelineService
from app.prompt_loader import PromptLoader
from app.scene_kit import SceneKitParser


class FakeGeminiResult:
    def __init__(self, parsed, response_text: str = "{}") -> None:
        self.parsed = parsed
        self.request_payload = {"fake": True}
        self.response_payload = {"fake": True}
        self.response_text = response_text
        self.model = "fake-model"


class FakeGeminiClient:
    def __init__(self, responses):
        self.responses = list(responses)

    def generate_structured(self, **kwargs):
        if not self.responses:
            raise AssertionError("No fake Gemini responses left")
        return FakeGeminiResult(self.responses.pop(0))


def bootstrap_project_files(root: Path) -> None:
    (root / "prompts").mkdir()
    (root / "jobs").mkdir()
    (root / "design_kit").mkdir()
    (root / "prompts" / "prompt_1.txt").write_text("prompt1", encoding="utf-8")
    (root / "prompts" / "prompt_2.txt").write_text("prompt2", encoding="utf-8")
    (root / "\u0441\u0442\u0438\u043b\u044c + HTML.txt").write_text(
        """
        <html><body>
        <div class="frame scene-18">
          <div class="node"><h1>HOOK</h1></div>
        </div>
        <div class="frame scene-19">
          <div class="node"><h1>CTA</h1></div>
        </div>
        </body></html>
        """,
        encoding="utf-8",
    )


def test_create_job_and_wait_for_audio(tmp_path: Path) -> None:
    bootstrap_project_files(tmp_path)
    post_file = tmp_path / "post.txt"
    post_file.write_text("Telegram post", encoding="utf-8")
    script = VoiceoverScript(
        full_text="Hello world",
        numbered_words="Hello(1) world(2)",
        scene_mapping=[{"scene_number": 1, "start_word_index": 1, "end_word_index": 2}],
    )
    service = PipelineService(
        job_store=JobStore(tmp_path / "jobs"),
        prompt_loader=PromptLoader(tmp_path),
        gemini_client=FakeGeminiClient([script]),
        scene_kit_parser=SceneKitParser(tmp_path),
    )

    manifest = service.create_job(str(post_file))
    manifest = service.run_all_until_wait(manifest.job_id)

    assert manifest.status == "waiting_for_audio"
    assert (tmp_path / "jobs" / manifest.job_id / "voiceover_script.txt").exists()


def test_timings_validation_failure_bubbles_up(tmp_path: Path) -> None:
    bootstrap_project_files(tmp_path)
    post_file = tmp_path / "post.txt"
    post_file.write_text("Telegram post", encoding="utf-8")
    script = VoiceoverScript(
        full_text="Hello world",
        numbered_words="Hello(1) world(2)",
        scene_mapping=[{"scene_number": 1, "start_word_index": 1, "end_word_index": 2}],
    )
    invalid_timings = WordTimingsDocument.model_construct(
        words=[
            {"word": "Hello", "index": 1, "start": 0.0, "end": 0.5},
            {"word": "world", "index": 4, "start": 0.6, "end": 1.0},
        ]
    )
    service = PipelineService(
        job_store=JobStore(tmp_path / "jobs"),
        prompt_loader=PromptLoader(tmp_path),
        gemini_client=FakeGeminiClient([script, invalid_timings]),
        scene_kit_parser=SceneKitParser(tmp_path),
    )
    manifest = service.create_job(str(post_file))
    job_dir = tmp_path / "jobs" / manifest.job_id
    (job_dir / "voice.mp3").write_bytes(b"fake-mp3")
    service.run_step("script", manifest.job_id)

    with pytest.raises(ValidationError):
        service.run_step("timings", manifest.job_id)


def test_scenes_are_written_to_files(tmp_path: Path) -> None:
    bootstrap_project_files(tmp_path)
    post_file = tmp_path / "post.txt"
    post_file.write_text("Telegram post", encoding="utf-8")
    script = VoiceoverScript(
        full_text="Hello world again",
        numbered_words="Hello(1) world(2) again(3)",
        scene_mapping=[{"scene_number": 1, "start_word_index": 1, "end_word_index": 3}],
    )
    timings = WordTimingsDocument(
        words=[
            {"word": "Hello", "index": 1, "start": 0.0, "end": 0.3},
            {"word": "world", "index": 2, "start": 0.3, "end": 0.6},
            {"word": "again", "index": 3, "start": 0.6, "end": 0.9},
        ]
    )
    scenes = ScenePlanDocument(
        scenes=[
            {
                "scene_id": "scene-01",
                "template_scene": "scene-18",
                "block_type": "HOOK",
                "start_wi": 1,
                "end_wi": 2,
                "on_screen_text": ["HELLO"],
                "visual_notes": ["[IMG_1] test"],
                "html": '<div class="frame scene-18"><div class="node"><h1>HELLO</h1></div></div>',
                "layout_reason": "Hook scene",
            },
            {
                "scene_id": "scene-02",
                "template_scene": "scene-19",
                "block_type": "CTA",
                "start_wi": 3,
                "end_wi": 3,
                "on_screen_text": ["AGAIN"],
                "visual_notes": ["[IMG_2] test"],
                "html": '<div class="frame scene-19"><div class="node"><h1>AGAIN</h1></div></div>',
                "layout_reason": "CTA scene",
            },
        ]
    )
    service = PipelineService(
        job_store=JobStore(tmp_path / "jobs"),
        prompt_loader=PromptLoader(tmp_path),
        gemini_client=FakeGeminiClient([script, timings, scenes]),
        scene_kit_parser=SceneKitParser(tmp_path),
    )

    manifest = service.create_job(str(post_file))
    job_dir = tmp_path / "jobs" / manifest.job_id
    (job_dir / "voice.mp3").write_bytes(b"fake-mp3")

    service.run_step("script", manifest.job_id)
    service.run_step("timings", manifest.job_id)
    final_manifest = service.run_step("scenes", manifest.job_id)

    assert final_manifest.current_step == "scenes"
    assert (job_dir / "scene_plan.json").exists()
    assert (job_dir / "scenes" / "scene-01.html").exists()
    scene_index = json.loads((job_dir / "scenes" / "index.json").read_text(encoding="utf-8"))
    assert len(scene_index) == 2
