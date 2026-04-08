from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from app.artifacts import ArtifactRegistry
from app.config import JOBS_DIR
from app.models import ArtifactInfo, JobManifest, utc_now_iso


class JobStore:
    def __init__(self, jobs_dir: Path | None = None) -> None:
        self.jobs_dir = jobs_dir or JOBS_DIR
        self.jobs_dir.mkdir(parents=True, exist_ok=True)

    def create_job(self, post_path: Path, job_id: str | None = None) -> JobManifest:
        job_id = job_id or datetime.utcnow().strftime("job-%Y%m%d-%H%M%S")
        job_dir = self.jobs_dir / job_id
        registry = ArtifactRegistry(job_dir)
        registry.ensure_directories()
        shutil.copyfile(post_path, registry.path("post"))

        manifest = JobManifest(job_id=job_id)
        self._refresh_artifacts(manifest, registry)
        self.save_manifest(manifest, registry)
        return manifest

    def get_registry(self, job_id: str) -> ArtifactRegistry:
        return ArtifactRegistry(self.jobs_dir / job_id)

    def load_manifest(self, job_id: str) -> JobManifest:
        registry = self.get_registry(job_id)
        return JobManifest.model_validate_json(registry.path("job_manifest").read_text(encoding="utf-8"))

    def save_manifest(self, manifest: JobManifest, registry: ArtifactRegistry) -> None:
        self._refresh_artifacts(manifest, registry)
        manifest.touch()
        registry.path("job_manifest").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        manifest.artifacts["job_manifest"] = ArtifactInfo(
            path=str(registry.path("job_manifest")),
            exists=True,
            updated_at=utc_now_iso(),
        )
        registry.path("job_manifest").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    def resolve_job_id(self, job_id: str | None = None) -> str:
        if job_id:
            return job_id
        manifests = sorted(self.jobs_dir.glob("*/job_manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not manifests:
            raise FileNotFoundError("No jobs found. Create one first.")
        return manifests[0].parent.name

    def _refresh_artifacts(self, manifest: JobManifest, registry: ArtifactRegistry) -> None:
        artifact_names = [
            "post",
            "voiceover_script",
            "voiceover_script_numbered",
            "scene_mapping_draft",
            "voice_mp3",
            "word_timings",
            "scene_plan",
            "scene_index",
            "job_manifest",
            "scene_catalog",
        ]
        for name in artifact_names:
            path = registry.path(name)
            manifest.artifacts[name] = ArtifactInfo(
                path=str(path),
                exists=path.exists(),
                updated_at=utc_now_iso() if path.exists() else None,
            )
