from __future__ import annotations

from pathlib import Path


class ArtifactRegistry:
    def __init__(self, job_dir: Path) -> None:
        self.job_dir = job_dir
        self.logs_dir = job_dir / "logs"
        self.scenes_dir = job_dir / "scenes"

    def ensure_directories(self) -> None:
        self.job_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.scenes_dir.mkdir(parents=True, exist_ok=True)

    def path(self, artifact_name: str) -> Path:
        paths = {
            "post": self.job_dir / "post.txt",
            "voiceover_script": self.job_dir / "voiceover_script.txt",
            "voiceover_script_numbered": self.job_dir / "voiceover_script_numbered.txt",
            "scene_mapping_draft": self.job_dir / "scene_mapping_draft.json",
            "voice_mp3": self.job_dir / "voice.mp3",
            "word_timings": self.job_dir / "word_timings.json",
            "scene_plan": self.job_dir / "scene_plan.json",
            "scene_index": self.scenes_dir / "index.json",
            "job_manifest": self.job_dir / "job_manifest.json",
            "scene_catalog": self.job_dir / "scene_catalog.json",
        }
        return paths[artifact_name]

    def scene_html_path(self, scene_id: str) -> Path:
        return self.scenes_dir / f"{scene_id}.html"

    def gemini_log_path(self, step_name: str) -> Path:
        return self.logs_dir / f"gemini_step_{step_name}.json"

