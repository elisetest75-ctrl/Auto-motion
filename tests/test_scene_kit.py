from pathlib import Path

from app.scene_kit import SceneKitParser


def test_build_catalog_from_design_kit(tmp_path: Path) -> None:
    design_file = tmp_path / "\u0441\u0442\u0438\u043b\u044c + HTML.txt"
    design_file.write_text(
        """
        <html><body>
        <div class="frame scene-2">
          <div class="node"><div class="title-top">HELLO</div></div>
          <div class="node"><div class="overlay-placeholder"></div></div>
        </div>
        <div class="frame scene-3">
          <div class="node"><div class="title-huge">WORLD</div></div>
        </div>
        </body></html>
        """,
        encoding="utf-8",
    )

    parser = SceneKitParser(root=tmp_path)
    catalog = parser.build_catalog()

    assert len(catalog.scenes) == 2
    assert catalog.scenes[0].scene_name == "scene-2"
    assert catalog.scenes[0].node_count == 2
    assert catalog.scenes[0].image_node_count >= 1
