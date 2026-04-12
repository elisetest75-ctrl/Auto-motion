from __future__ import annotations

import re
from pathlib import Path

from app.config import PROJECT_ROOT
from app.models import ScenePlanDocument, SceneSegment
from app.scene_kit import SceneKitParser


STYLE_BLOCK_PATTERN = re.compile(r"<style>(?P<css>.*?)</style>", re.S | re.I)
CSS_URL_PATTERN = re.compile(r"url\((?P<quote>['\"]?)(?P<path>[^)'\"]+)(?P=quote)\)")


class StandaloneSceneRenderer:
    def __init__(self, root: Path | None = None, scene_kit_parser: SceneKitParser | None = None) -> None:
        self.root = root or PROJECT_ROOT
        self.scene_kit_parser = scene_kit_parser or SceneKitParser(root=self.root)

    def render_job_scene_preview(self, job_dir: Path, scene_id: str) -> Path:
        scene_plan_path = job_dir / "scene_plan.json"
        scene_plan = ScenePlanDocument.model_validate_json(scene_plan_path.read_text(encoding="utf-8"))
        scene = next((item for item in scene_plan.scenes if item.scene_id == scene_id), None)
        if scene is None:
            raise ValueError(f"Scene '{scene_id}' not found in {scene_plan_path}.")

        output_path = job_dir / "scenes" / f"{scene_id}_preview.html"
        output_path.write_text(self.build_document(scene), encoding="utf-8")
        return output_path

    def build_document(self, scene: SceneSegment) -> str:
        css = self._load_rebased_css()
        title = f"{scene.scene_id} Preview"
        return "\n".join(
            [
                "<!DOCTYPE html>",
                '<html lang="ru">',
                "<head>",
                '  <meta charset="UTF-8">',
                f"  <title>{title}</title>",
                "  <style>",
                css,
                "  </style>",
                "</head>",
                "<body>",
                scene.html,
                "</body>",
                "</html>",
                "",
            ]
        )

    def _load_rebased_css(self) -> str:
        source_path = self.scene_kit_parser.resolve_source()
        source_text = source_path.read_text(encoding="utf-8")
        match = STYLE_BLOCK_PATTERN.search(source_text)
        if not match:
            raise ValueError(f"Could not find <style> block in {source_path}.")
        css = match.group("css").strip()
        css = self._rebase_asset_urls(css)
        return "\n\n".join([css, self._preview_overrides()])

    def _rebase_asset_urls(self, css: str) -> str:
        def replacer(match: re.Match[str]) -> str:
            quote = match.group("quote")
            raw_path = match.group("path").strip()
            normalized = raw_path.replace("\\", "/")

            if normalized.startswith("../Fonts/"):
                updated = "../../../Fonts/" + normalized[len("../Fonts/") :]
            elif normalized.startswith("../templates/"):
                updated = "../../../templates/" + normalized[len("../templates/") :]
            elif normalized.startswith("./"):
                updated = "../../../design_kit/" + normalized[2:]
            else:
                updated = normalized

            return f"url({quote}{updated}{quote})"

        return CSS_URL_PATTERN.sub(replacer, css)

    def _preview_overrides(self) -> str:
        return """
/* Standalone preview overrides for a single vertical frame. */
body {
  grid-template-columns: none;
  justify-items: center;
  justify-content: center;
  align-content: center;
  min-height: 100vh;
}

.frame {
  margin: 24px auto;
}
""".strip()
