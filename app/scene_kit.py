from __future__ import annotations

import re
from pathlib import Path

from app.config import DESIGN_KIT_DIR, PROJECT_ROOT
from app.models import SceneCatalog, SceneTemplateCatalogEntry


FRAME_PATTERN = re.compile(
    r'(<div class="frame (?P<classes>[^"]*scene-[^"]*)".*?</div>)\s*(?=<div class="frame|</body>)',
    re.S,
)
PLACEHOLDER_CLASS_PATTERN = re.compile(r'class="([^"]*placeholder[^"]*)"')


class SceneKitParser:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or PROJECT_ROOT

    def resolve_source(self) -> Path:
        candidates = [
            self.root / "design_kit" / "style_html.txt",
            self.root / "design_kit" / "\u0441\u0442\u0438\u043b\u044c + HTML.txt",
            self.root / "\u0441\u0442\u0438\u043b\u044c + HTML.txt",
            DESIGN_KIT_DIR / "style_html.txt",
            DESIGN_KIT_DIR / "\u0441\u0442\u0438\u043b\u044c + HTML.txt",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        raise FileNotFoundError("Design kit source file not found.")

    def build_catalog(self) -> SceneCatalog:
        source = self.resolve_source()
        text = source.read_text(encoding="utf-8")
        entries: list[SceneTemplateCatalogEntry] = []

        for match in FRAME_PATTERN.finditer(text):
            frame_html = match.group(1)
            classes = match.group("classes").split()
            scene_name = next(cls for cls in classes if cls.startswith("scene-"))
            node_count = len(re.findall(r'<div class="node"', frame_html))
            image_node_count = len(re.findall(r"(?:placeholder|<img\b)", frame_html, re.I))
            text_node_count = self._estimate_text_node_count(frame_html)
            placeholder_classes = self._extract_placeholder_classes(frame_html)
            entries.append(
                SceneTemplateCatalogEntry(
                    scene_name=scene_name,
                    node_count=node_count,
                    text_node_count=text_node_count,
                    image_node_count=image_node_count,
                    placeholder_classes=placeholder_classes,
                    html=frame_html.strip(),
                )
            )

        return SceneCatalog(source_file=str(source), scenes=entries)

    def _estimate_text_node_count(self, frame_html: str) -> int:
        node_blocks = re.findall(r'<div class="node".*?</div>', frame_html, re.S)
        count = 0
        for block in node_blocks:
            if re.search(r"(?:placeholder|<img\b)", block, re.I):
                continue
            if re.search(r">[^<\s][^<]*<", block):
                count += 1
        return count

    def _extract_placeholder_classes(self, frame_html: str) -> list[str]:
        classes: list[str] = []
        for raw_classes in PLACEHOLDER_CLASS_PATTERN.findall(frame_html):
            for item in raw_classes.split():
                if "placeholder" in item and item not in classes:
                    classes.append(item)
        return classes
