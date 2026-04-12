from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import ValidationError as PydanticValidationError

from app.artifacts import ArtifactRegistry
from app.config import DEFAULT_GEMINI_SCENES_MODEL, DEFAULT_GEMINI_TIMINGS_MODEL
from app.exceptions import MissingArtifactError, PipelineError, ValidationError
from app.gemini_client import GeminiClient, GeminiResult, InlineFile
from app.job_store import JobStore
from app.models import (
    GeminiLogRecord,
    JobManifest,
    SceneCatalog,
    ScenePlanDocument,
    VoiceoverScript,
    WordTimingsDocument,
)
from app.prompt_loader import PromptLoader
from app.scene_render import StandaloneSceneRenderer
from app.scene_kit import SceneKitParser
from app.text_repair import repair_text


class PipelineService:
    def __init__(
        self,
        job_store: JobStore | None = None,
        prompt_loader: PromptLoader | None = None,
        gemini_client: GeminiClient | None = None,
        scene_kit_parser: SceneKitParser | None = None,
    ) -> None:
        self.job_store = job_store or JobStore()
        self.prompt_loader = prompt_loader or PromptLoader()
        self.gemini_client = gemini_client or GeminiClient()
        self.scene_kit_parser = scene_kit_parser or SceneKitParser()
        self.scene_renderer = StandaloneSceneRenderer(scene_kit_parser=self.scene_kit_parser)

    def create_job(self, post_path: str, job_id: str | None = None) -> JobManifest:
        return self.job_store.create_job(Path(post_path), job_id=job_id)

    def run_step(self, step_name: str, job_id: str | None = None) -> JobManifest:
        resolved_job_id = self.job_store.resolve_job_id(job_id)
        manifest = self.job_store.load_manifest(resolved_job_id)
        registry = self.job_store.get_registry(resolved_job_id)
        registry.ensure_directories()
        try:
            if step_name == "script":
                manifest = self._run_script_step(manifest, registry)
            elif step_name == "timings":
                manifest = self._run_timings_step(manifest, registry)
            elif step_name == "scenes":
                manifest = self._run_scenes_step(manifest, registry)
            else:
                raise PipelineError(f"Unknown step: {step_name}")

            self.job_store.save_manifest(manifest, registry)
            return manifest
        except Exception:
            manifest.status = "failed"
            self.job_store.save_manifest(manifest, registry)
            raise

    def run_all_until_wait(self, job_id: str | None = None) -> JobManifest:
        resolved_job_id = self.job_store.resolve_job_id(job_id)
        manifest = self.job_store.load_manifest(resolved_job_id)
        registry = self.job_store.get_registry(resolved_job_id)
        registry.ensure_directories()

        try:
            if not registry.path("voiceover_script").exists():
                manifest = self._run_script_step(manifest, registry)
                self.job_store.save_manifest(manifest, registry)

            if not registry.path("voice_mp3").exists():
                manifest.status = "waiting_for_audio"
                note = "Add voice.mp3 to the job directory, then run resume."
                if note not in manifest.notes:
                    manifest.notes.append(note)
                self.job_store.save_manifest(manifest, registry)
                return manifest

            if not registry.path("word_timings").exists():
                manifest = self._run_timings_step(manifest, registry)
                self.job_store.save_manifest(manifest, registry)

            if not registry.path("scene_plan").exists():
                manifest = self._run_scenes_step(manifest, registry)
                self.job_store.save_manifest(manifest, registry)

            manifest.status = "completed"
            manifest.current_step = "completed"
            self.job_store.save_manifest(manifest, registry)
            return manifest
        except Exception:
            manifest.status = "failed"
            self.job_store.save_manifest(manifest, registry)
            raise

    def resume(self, job_id: str | None = None) -> JobManifest:
        return self.run_all_until_wait(job_id=job_id)

    def render_scene_preview(self, scene_id: str, job_id: str | None = None) -> Path:
        resolved_job_id = self.job_store.resolve_job_id(job_id)
        registry = self.job_store.get_registry(resolved_job_id)
        preview_path = self.scene_renderer.render_job_scene_preview(registry.job_dir, scene_id)
        return preview_path

    def _run_script_step(self, manifest: JobManifest, registry: ArtifactRegistry) -> JobManifest:
        post_text = registry.path("post").read_text(encoding="utf-8")
        prompt = self.prompt_loader.load_script_prompt()

        result = self.gemini_client.generate_structured(
            step_name="script",
            instruction="Return strict JSON only. Do not wrap JSON in markdown.",
            response_model=VoiceoverScript,
            text_parts=[
                prompt,
                "INPUT TELEGRAM POST:",
                post_text,
            ],
        )
        script = result.parsed
        assert isinstance(script, VoiceoverScript)

        registry.path("voiceover_script").write_text(script.full_text, encoding="utf-8")
        registry.path("voiceover_script_numbered").write_text(script.numbered_words, encoding="utf-8")
        registry.path("scene_mapping_draft").write_text(
            json.dumps([item.model_dump() for item in script.scene_mapping], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._write_gemini_log("script", result, registry)

        manifest.current_step = "script"
        manifest.status = "running"
        return manifest

    def _run_timings_step(self, manifest: JobManifest, registry: ArtifactRegistry) -> JobManifest:
        if not registry.path("voice_mp3").exists():
            raise MissingArtifactError("voice.mp3 is required before running timings.")
        if not registry.path("voiceover_script").exists():
            raise MissingArtifactError("voiceover_script.txt is required before running timings.")

        voiceover_text = registry.path("voiceover_script").read_text(encoding="utf-8")
        result = self.gemini_client.generate_structured(
            step_name="timings",
            instruction="Return strict JSON only. Extract word-level timings from the audio and keep contiguous indexes starting from 1.",
            response_model=WordTimingsDocument,
            model=DEFAULT_GEMINI_TIMINGS_MODEL,
            text_parts=[
                "VOICEOVER SCRIPT REFERENCE:",
                voiceover_text,
                "TASK: Build a word-by-word timing JSON with fields word, index, start, end.",
            ],
            inline_files=[InlineFile(path=registry.path("voice_mp3"), mime_type="audio/mpeg")],
        )
        timings = result.parsed
        try:
            validated_timings = WordTimingsDocument.model_validate(timings.model_dump())
        except PydanticValidationError as exc:
            raise ValidationError(f"Invalid word timings returned by Gemini: {exc}") from exc

        registry.path("word_timings").write_text(validated_timings.model_dump_json(indent=2), encoding="utf-8")
        self._write_gemini_log("timings", result, registry)

        manifest.current_step = "timings"
        manifest.status = "running"
        return manifest

    def _run_scenes_step(self, manifest: JobManifest, registry: ArtifactRegistry) -> JobManifest:
        if not registry.path("word_timings").exists():
            raise MissingArtifactError("word_timings.json is required before running scenes.")
        if not registry.path("voiceover_script").exists():
            raise MissingArtifactError("voiceover_script.txt is required before running scenes.")

        catalog = self.scene_kit_parser.build_catalog()
        registry.path("scene_catalog").write_text(catalog.model_dump_json(indent=2), encoding="utf-8")

        word_timings_text = registry.path("word_timings").read_text(encoding="utf-8")
        voiceover_text = registry.path("voiceover_script").read_text(encoding="utf-8")
        prompt = self.prompt_loader.load_scenes_prompt()
        design_reference = Path(catalog.source_file).read_text(encoding="utf-8")

        result = self.gemini_client.generate_structured(
            step_name="scenes",
            instruction="Return strict JSON only. Use only scenes from the provided scene catalog.",
            response_model=ScenePlanDocument,
            model=DEFAULT_GEMINI_SCENES_MODEL,
            text_parts=[
                prompt,
                "VOICEOVER SCRIPT:",
                voiceover_text,
                "WORD TIMINGS JSON:",
                word_timings_text,
                "SCENE CATALOG JSON:",
                catalog.model_dump_json(indent=2),
                "DESIGN KIT REFERENCE HTML:",
                design_reference,
            ],
        )
        scene_plan = result.parsed
        try:
            validated_plan = ScenePlanDocument.model_validate(scene_plan.model_dump())
        except PydanticValidationError as exc:
            raise ValidationError(f"Invalid scene plan returned by Gemini: {exc}") from exc
        validated_plan = self._hydrate_scene_plan(validated_plan, registry)
        validated_plan = ScenePlanDocument.model_validate(repair_text(validated_plan.model_dump()))
        self._validate_scene_plan(validated_plan, catalog, registry)

        registry.path("scene_plan").write_text(validated_plan.model_dump_json(indent=2), encoding="utf-8")
        registry.path("scene_index").write_text(
            json.dumps(
                [
                    {
                        "scene_id": scene.scene_id,
                        "template_scene": scene.template_scene,
                        "block_type": scene.block_type,
                        "start_wi": scene.start_wi,
                        "end_wi": scene.end_wi,
                    }
                    for scene in validated_plan.scenes
                ],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        for scene in validated_plan.scenes:
            registry.scene_html_path(scene.scene_id).write_text(scene.html, encoding="utf-8")

        self._write_gemini_log("scenes", result, registry)
        manifest.current_step = "scenes"
        manifest.status = "running"
        return manifest

    def _validate_scene_plan(
        self,
        scene_plan: ScenePlanDocument,
        catalog: SceneCatalog,
        registry: ArtifactRegistry,
    ) -> None:
        timings = WordTimingsDocument.model_validate_json(registry.path("word_timings").read_text(encoding="utf-8"))
        valid_templates = {scene.scene_name for scene in catalog.scenes}
        max_index = timings.words[-1].index
        previous_template: str | None = None

        for scene in scene_plan.scenes:
            if not scene.scene_id or not scene.template_scene or scene.start_wi is None or scene.end_wi is None:
                raise ValidationError("Scene plan is missing required scene_id/template_scene/start_wi/end_wi.")
            if scene.template_scene not in valid_templates:
                raise ValidationError(f"Unknown template_scene: {scene.template_scene}")
            if not (1 <= scene.start_wi <= max_index and 1 <= scene.end_wi <= max_index):
                raise ValidationError(f"Scene {scene.scene_id} contains out-of-range word indexes.")
            if previous_template == scene.template_scene:
                raise ValidationError(
                    f"Scene {scene.scene_id} repeats template {scene.template_scene} consecutively."
                )
            previous_template = scene.template_scene
            if scene.template_scene not in scene.html:
                raise ValidationError(
                    f"HTML for {scene.scene_id} does not appear to use template {scene.template_scene}."
                )

    def _hydrate_scene_plan(self, scene_plan: ScenePlanDocument, registry: ArtifactRegistry) -> ScenePlanDocument:
        draft_mapping = json.loads(registry.path("scene_mapping_draft").read_text(encoding="utf-8"))
        hydrated_scenes = []

        for index, scene in enumerate(scene_plan.scenes, start=1):
            scene_data = scene.model_dump()
            if not scene_data.get("scene_id"):
                scene_data["scene_id"] = f"scene-{index:02d}"

            if (scene_data.get("start_wi") is None or scene_data.get("end_wi") is None) and index <= len(draft_mapping):
                scene_data["start_wi"] = draft_mapping[index - 1]["start_word_index"]
                scene_data["end_wi"] = draft_mapping[index - 1]["end_word_index"]

            if not scene_data.get("template_scene"):
                html_match = re.search(r'(scene-\d+)', scene_data.get("html", ""))
                if html_match:
                    scene_data["template_scene"] = html_match.group(1)

            hydrated_scenes.append(scene_data)

        return ScenePlanDocument.model_validate({"scenes": hydrated_scenes})

    def _write_gemini_log(self, step_name: str, result: GeminiResult, registry: ArtifactRegistry) -> None:
        record = GeminiLogRecord(
            step_name=step_name,
            model=result.model,
            request_payload=result.request_payload,
            response_payload=result.response_payload,
            response_text=result.response_text,
        )
        registry.gemini_log_path(step_name).write_text(record.model_dump_json(indent=2), encoding="utf-8")
