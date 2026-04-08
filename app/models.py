from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SceneMappingRange(BaseModel):
    scene_number: int = Field(ge=1)
    start_word_index: int = Field(ge=1)
    end_word_index: int = Field(ge=1)
    purpose: str | None = None

    @model_validator(mode="after")
    def validate_range(self) -> "SceneMappingRange":
        if self.end_word_index < self.start_word_index:
            raise ValueError("end_word_index must be >= start_word_index")
        return self


class VoiceoverScript(BaseModel):
    full_text: str = Field(min_length=1)
    numbered_words: str = Field(min_length=1)
    scene_mapping: list[SceneMappingRange] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        normalized = dict(data)
        if "full_text" not in normalized and "Full Text" in normalized:
            normalized["full_text"] = normalized["Full Text"]
        if "numbered_words" not in normalized and "Numbered Text" in normalized:
            normalized["numbered_words"] = normalized["Numbered Text"]
        if "scene_mapping" not in normalized and "Scene Mapping" in normalized:
            normalized["scene_mapping"] = cls._normalize_scene_mapping(normalized["Scene Mapping"])
        elif "scene_mapping" in normalized:
            normalized["scene_mapping"] = cls._normalize_scene_mapping(normalized["scene_mapping"])
        return normalized

    @classmethod
    def _normalize_scene_mapping(cls, raw_value: Any) -> list[dict[str, Any]] | Any:
        if isinstance(raw_value, list):
            normalized_items: list[dict[str, Any]] = []
            for index, item in enumerate(raw_value, start=1):
                if isinstance(item, dict):
                    if {"scene_number", "start_word_index", "end_word_index"} <= set(item.keys()):
                        normalized_items.append(item)
                        continue
                    if "range" in item:
                        range_match = re.search(r"(\d+)\D+(\d+)", str(item["range"]))
                        if range_match:
                            normalized_items.append(
                                {
                                    "scene_number": int(item.get("scene_number") or item.get("scene") or index),
                                    "start_word_index": int(range_match.group(1)),
                                    "end_word_index": int(range_match.group(2)),
                                    "purpose": item.get("purpose") or item.get("text"),
                                }
                            )
                            continue
                    if "words" in item:
                        range_match = re.search(r"(\d+)\D+(\d+)", str(item["words"]))
                        if range_match:
                            normalized_items.append(
                                {
                                    "scene_number": int(item.get("scene_number") or item.get("scene") or index),
                                    "start_word_index": int(range_match.group(1)),
                                    "end_word_index": int(range_match.group(2)),
                                    "purpose": item.get("purpose") or item.get("text"),
                                }
                            )
                            continue
                    scene_number = item.get("scene_number") or item.get("Scene") or index
                    start_idx = item.get("start_word_index") or item.get("start") or item.get("from")
                    end_idx = item.get("end_word_index") or item.get("end") or item.get("to")
                    if start_idx is not None and end_idx is not None:
                        normalized_items.append(
                            {
                                "scene_number": int(scene_number),
                                "start_word_index": int(start_idx),
                                "end_word_index": int(end_idx),
                                "purpose": item.get("purpose"),
                            }
                        )
                        continue
                    if len(item) == 1:
                        key, value = next(iter(item.items()))
                        scene_match = re.search(r"(\d+)", str(key))
                        range_match = re.search(r"(\d+)\D+(\d+)", str(value))
                        if scene_match and range_match:
                            normalized_items.append(
                                {
                                    "scene_number": int(scene_match.group(1)),
                                    "start_word_index": int(range_match.group(1)),
                                    "end_word_index": int(range_match.group(2)),
                                }
                            )
                            continue
                if isinstance(item, str):
                    scene_match = re.search(r"scene\D*(\d+)", item, re.I)
                    range_match = re.search(r"(\d+)\D+(\d+)", item)
                    if range_match:
                        normalized_items.append(
                            {
                                "scene_number": int(scene_match.group(1)) if scene_match else index,
                                "start_word_index": int(range_match.group(1)),
                                "end_word_index": int(range_match.group(2)),
                            }
                        )
                        continue
                raise ValueError(f"Unsupported scene mapping item: {item!r}")
            return normalized_items
        return raw_value


class WordTiming(BaseModel):
    word: str = Field(min_length=1)
    index: int = Field(ge=1)
    start: float = Field(ge=0)
    end: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_timing(self) -> "WordTiming":
        if self.end < self.start:
            raise ValueError("word end must be >= start")
        return self


class WordTimingsDocument(BaseModel):
    words: list[WordTiming] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"words": cls._normalize_word_entries(data)}
        if isinstance(data, dict) and "words" not in data:
            for candidate_key in ("word_timings", "timings", "items"):
                if candidate_key in data and isinstance(data[candidate_key], list):
                    return {"words": cls._normalize_word_entries(data[candidate_key])}
        if isinstance(data, dict) and isinstance(data.get("words"), list):
            data = dict(data)
            data["words"] = cls._normalize_word_entries(data["words"])
        return data

    @classmethod
    def _normalize_word_entries(cls, entries: list[Any]) -> list[Any]:
        normalized: list[Any] = []
        minute_offset = 0.0
        previous_start = 0.0
        previous_end = 0.0

        for idx, item in enumerate(entries, start=1):
            if not isinstance(item, dict):
                normalized.append(item)
                continue

            current = dict(item)
            start = float(current.get("start", 0.0))
            end = float(current.get("end", 0.0))

            if previous_start > 50 and start < 10:
                minute_offset += 60.0

            start += minute_offset
            end += minute_offset

            if end < start and float(current.get("end", 0.0)) < 10:
                end += 60.0

            if start < previous_end:
                start = previous_end
            if end < start:
                end = start + 0.01

            current["start"] = round(start, 6)
            current["end"] = round(end, 6)
            current["index"] = idx
            previous_start = start
            previous_end = end
            normalized.append(current)

        return normalized

    @model_validator(mode="after")
    def validate_words(self) -> "WordTimingsDocument":
        previous_end = 0.0
        for expected_index, item in enumerate(self.words, start=1):
            if item.index != expected_index:
                raise ValueError("word indexes must be contiguous and start at 1")
            if item.start < previous_end:
                raise ValueError("word timings must be non-decreasing")
            previous_end = item.end
        return self


class SceneSegment(BaseModel):
    scene_id: str | None = None
    template_scene: str | None = None
    block_type: Literal["HOOK", "EXPANSION", "INSIGHT", "AMPLIFICATION", "CTA"]
    start_wi: int | None = Field(default=None, ge=1)
    end_wi: int | None = Field(default=None, ge=1)
    on_screen_text: list[str] = Field(min_length=1)
    visual_notes: list[str] = Field(min_length=1)
    html: str = Field(min_length=1)
    layout_reason: str = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        normalized = dict(data)
        for source_key, target_key in (
            ("Block", "block"),
            ("Scene", "scene"),
            ("Scene ID", "scene_id"),
            ("Template Scene", "template_scene"),
            ("Layout Choice", "layout_choice"),
            ("Voiceover", "voiceover"),
            ("On-Screen Text", "on_screen_text"),
            ("Visual Notes", "visual_notes"),
            ("HTML Code", "html_code"),
            ("Technical Code", "technical_code"),
            ("Properties", "properties"),
            ("Content", "content"),
            ("Start WI", "start_wi"),
            ("End WI", "end_wi"),
        ):
            if target_key not in normalized and source_key in normalized:
                normalized[target_key] = normalized[source_key]

        html = normalized.get("html") or normalized.get("html_code") or normalized.get("technical_code")
        properties = normalized.get("properties") if isinstance(normalized.get("properties"), dict) else {}
        if isinstance(properties, dict):
            properties = {
                (key.lower().replace(" ", "_") if isinstance(key, str) else key): value
                for key, value in properties.items()
            }

        if "scene_id" not in normalized:
            raw_scene = normalized.get("scene") or normalized.get("scene_number")
            if raw_scene is not None:
                scene_digits = re.search(r"(\d+)", str(raw_scene))
                normalized["scene_id"] = (
                    f"scene-{int(scene_digits.group(1)):02d}" if scene_digits else f"scene-{raw_scene}"
                )
            elif html:
                scene_match = re.search(r'scene-(\d+)', str(html))
                if scene_match:
                    normalized["scene_id"] = f"scene-{int(scene_match.group(1)):02d}"

        if "template_scene" not in normalized and html:
            scene_match = re.search(r'(scene-\d+)', str(html))
            if scene_match:
                normalized["template_scene"] = scene_match.group(1)

        if "block_type" not in normalized:
            block_value = normalized.get("block") or properties.get("block_type")
            if block_value:
                block_text = str(block_value).upper()
                if "HOOK" in block_text:
                    normalized["block_type"] = "HOOK"
                elif "EXPANSION" in block_text:
                    normalized["block_type"] = "EXPANSION"
                elif "INSIGHT" in block_text or "DETAIL" in block_text:
                    normalized["block_type"] = "INSIGHT"
                elif "AMPLIFICATION" in block_text:
                    normalized["block_type"] = "AMPLIFICATION"
                elif "CTA" in block_text:
                    normalized["block_type"] = "CTA"

        if "start_wi" not in normalized:
            start_value = (
                normalized.get("start_wi")
                or properties.get("start_wi")
                or properties.get("start")
                or normalized.get("start")
            )
            if start_value is not None:
                normalized["start_wi"] = int(start_value)

        if "end_wi" not in normalized:
            end_value = (
                normalized.get("end_wi")
                or properties.get("end_wi")
                or properties.get("end")
                or normalized.get("end")
            )
            if end_value is not None:
                normalized["end_wi"] = int(end_value)

        if "html" not in normalized and html:
            normalized["html"] = str(html)

        if "layout_reason" not in normalized:
            normalized["layout_reason"] = (
                normalized.get("layout_choice")
                or properties.get("layout_choice")
                or normalized.get("reason")
                or "Layout selected by Gemini"
            )

        if "visual_notes" not in normalized:
            raw_notes = normalized.get("visual_notes") or normalized.get("content") or properties.get("content")
            if isinstance(raw_notes, list):
                normalized["visual_notes"] = [str(item) for item in raw_notes]
            elif raw_notes:
                normalized["visual_notes"] = [str(raw_notes)]
            else:
                normalized["visual_notes"] = ["No visual notes provided."]

        if "on_screen_text" not in normalized:
            raw_text = normalized.get("on_screen_text") or properties.get("on_screen_text")
            if isinstance(raw_text, list):
                normalized["on_screen_text"] = [str(item) for item in raw_text]
            elif raw_text:
                normalized["on_screen_text"] = [str(raw_text)]
            elif normalized.get("html"):
                extracted = re.findall(r">([^<]+)<", str(normalized["html"]))
                cleaned = [item.strip() for item in extracted if item.strip() and item.strip() != "IMG"]
                normalized["on_screen_text"] = cleaned[:6] or ["TEXT"]

        return normalized

    @model_validator(mode="after")
    def validate_range(self) -> "SceneSegment":
        if self.start_wi is not None and self.end_wi is not None and self.end_wi < self.start_wi:
            raise ValueError("end_wi must be >= start_wi")
        return self


class ScenePlanDocument(BaseModel):
    scenes: list[SceneSegment] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"scenes": data}
        if isinstance(data, dict) and "scenes" not in data:
            for candidate_key in ("items", "scene_plan", "frames"):
                if candidate_key in data and isinstance(data[candidate_key], list):
                    return {"scenes": data[candidate_key]}
        return data


class ArtifactInfo(BaseModel):
    path: str
    exists: bool = False
    updated_at: str | None = None


class JobManifest(BaseModel):
    job_id: str
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    status: Literal["created", "running", "waiting_for_audio", "completed", "failed"] = "created"
    current_step: Literal["created", "script", "timings", "scenes", "completed"] = "created"
    artifacts: dict[str, ArtifactInfo] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = utc_now_iso()


class SceneTemplateCatalogEntry(BaseModel):
    scene_name: str
    node_count: int = Field(ge=0)
    text_node_count: int = Field(ge=0)
    image_node_count: int = Field(ge=0)
    placeholder_classes: list[str] = Field(default_factory=list)
    html: str


class SceneCatalog(BaseModel):
    source_file: str
    generated_at: str = Field(default_factory=utc_now_iso)
    scenes: list[SceneTemplateCatalogEntry]


class GeminiLogRecord(BaseModel):
    step_name: str
    model: str
    request_payload: dict[str, Any]
    response_payload: dict[str, Any] | None = None
    response_text: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
