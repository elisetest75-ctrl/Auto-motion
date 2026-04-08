from __future__ import annotations

from pathlib import Path

from app.config import PROJECT_ROOT


class PromptLoader:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or PROJECT_ROOT

    def load_script_prompt(self) -> str:
        prompt_path = self.root / "prompts" / "prompt_1.txt"
        if prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8")
        return (self.root / "\u041f\u0440\u043e\u043c\u043f\u0442 1.txt").read_text(encoding="utf-8")

    def load_scenes_prompt(self) -> str:
        prompt_path = self.root / "prompts" / "prompt_2.txt"
        if prompt_path.exists():
            return prompt_path.read_text(encoding="utf-8")
        return (self.root / "\u041f\u0440\u043e\u043c\u043f\u0442 2.txt").read_text(encoding="utf-8")

    def load_original_prompt_1(self) -> str | None:
        return self.load_script_prompt()

    def load_original_prompt_2(self) -> str | None:
        return self.load_scenes_prompt()
