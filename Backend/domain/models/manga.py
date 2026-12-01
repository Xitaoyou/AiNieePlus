"""Editable manga documents: source, erasure, and lettering geometry are independent."""

import math
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def identifier():
    return uuid4().hex


class MangaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Rect(MangaModel):
    x: float = Field(default=0, ge=0)
    y: float = Field(default=0, ge=0)
    width: float = Field(default=100, gt=0)
    height: float = Field(default=60, gt=0)
    rotation: float = Field(default=0, ge=-180, le=180)

    @field_validator("*")
    @classmethod
    def finite(cls, value):
        if not math.isfinite(value):
            raise ValueError("坐标必须是有限数值")
        return value


class LetterStyle(MangaModel):
    font: str = ""
    size: int = Field(default=28, ge=6, le=512)
    min_size: int = Field(default=10, ge=6, le=512)
    autofit: bool = True
    auto_punctuation: bool = False
    vertical: bool = False
    vertical_rtl: bool = True  # 竖排时从右往左（日式默认）
    bold: bool = False
    color: str = "#000000"
    stroke_color: str = "#ffffff"
    stroke_width: int = Field(default=0, ge=0, le=30)
    line_spacing: float = Field(default=1.2, ge=0.5, le=4)
    char_spacing: int = Field(default=0, ge=-10, le=50)
    padding: int = Field(default=4, ge=0, le=100)
    align: Literal["left", "center", "right"] = "center"

    @field_validator("color", "stroke_color")
    @classmethod
    def valid_color(cls, value):
        import re

        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("颜色必须为 #RRGGBB")
        return value


class StylePreset(MangaModel):
    """可复用的排版预设：一处保存、整部套用。"""

    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    name: str = Field(min_length=1, max_length=40)
    style: LetterStyle = Field(default_factory=LetterStyle)


class CharacterProfile(MangaModel):
    """漫画专用角色设定：字段与原版「角色介绍」表一致，可直接透传给翻译层。"""

    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    original_name: str = Field(default="", max_length=200)
    translated_name: str = Field(default="", max_length=200)
    gender: str = Field(default="", max_length=40)
    age: str = Field(default="", max_length=40)
    personality: str = Field(default="", max_length=500)
    speech_style: str = Field(default="", max_length=500)
    additional_info: str = Field(default="", max_length=1000)

    def to_row(self):
        """转成 CharacterHelper.normalize_row 认识的原始行。"""
        return {
            "original_name": self.original_name,
            "translated_name": self.translated_name,
            "gender": self.gender,
            "age": self.age,
            "personality": self.personality,
            "speech_style": self.speech_style,
            "additional_info": self.additional_info,
        }


class Stroke(MangaModel):
    points: list[tuple[float, float]] = Field(min_length=1, max_length=10000)
    radius: int = Field(default=8, ge=1, le=256)
    erase: bool = False

    @field_validator("points")
    @classmethod
    def finite_points(cls, value):
        if any(not math.isfinite(n) or n < 0 for p in value for n in p):
            raise ValueError("画笔坐标无效")
        return value


class Region(MangaModel):
    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    ocr_rect: Rect = Field(default_factory=Rect)
    erase_rect: Rect = Field(default_factory=Rect)
    layout_rect: Rect = Field(default_factory=Rect)
    source: str = ""
    target: str = ""
    erase_only: bool = False
    translation_state: Literal[
        "idle", "pending", "succeeded", "failed", "cancelled"
    ] = "idle"
    translation_error: str = ""
    translation_provider: str = ""
    translation_cache: dict[str, dict] = Field(default_factory=dict)
    source_locked: bool = False
    target_locked: bool = False
    geometry_locked: bool = False
    orientation_locked: bool = False
    order: int = Field(default=0, ge=0)
    panel_id: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    style: LetterStyle = Field(default_factory=LetterStyle)
    removal: Literal["precise", "fill", "none"] = "fill"
    fill_color: str = "auto"
    fill_opacity: float = Field(default=1, ge=0, le=1)
    mask_strokes: list[Stroke] = Field(default_factory=list, max_length=10000)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("fill_color")
    @classmethod
    def valid_fill(cls, value):
        return value if value == "auto" else LetterStyle.valid_color(value)


class MangaPanel(MangaModel):
    """分镜框：id 由服务端生成，rect 是 [x, y, w, h]，score 为检测置信度。"""

    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    rect: list[float] = Field(min_length=4, max_length=4)
    score: float = Field(default=0.0, ge=0, le=1)

    @field_validator("rect")
    @classmethod
    def finite_rect(cls, value):
        if not all(math.isfinite(v) for v in value):
            raise ValueError("分镜坐标必须是有限数值")
        if value[2] <= 0 or value[3] <= 0:
            raise ValueError("分镜宽高必须大于 0")
        return value


class MangaPage(MangaModel):
    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    name: str
    source: str
    sha256: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    regions: list[Region] = Field(default_factory=list)
    panels: list[MangaPanel] = Field(default_factory=list)
    stages: dict[str, dict] = Field(default_factory=dict)
    default_style: LetterStyle | None = None


class MangaSettings(MangaModel):
    detector: str = "manga-panel"
    ocr: str = "mangaocr"
    source_language: str = "ja"
    target_language: str = "zh-CN"
    provider_id: str | None = None
    right_to_left: bool = True
    detect_panels: bool = True
    auto_orientation: bool = True
    # 与默认检测器 manga-panel 的建议阈值一致；打开旧工程时沿用已存的值。
    confidence: float = Field(default=0.25, ge=0.05, le=1)
    removal: Literal["precise", "fill", "none"] = "fill"
    auto_recognize: bool = True
    default_style: LetterStyle = Field(default_factory=LetterStyle)
    punctuation_rules: list[dict] | None = Field(default=None, max_length=2000)
    punctuation_enabled: bool = False
    style_presets: list[StylePreset] = Field(default_factory=list, max_length=50)
    characters: list[CharacterProfile] = Field(default_factory=list, max_length=500)
    # 跨框上下文：把相邻框的原文一起送进提示词，改善人称与语气连贯。
    context_neighbors: int = Field(default=1, ge=0, le=5)
    characterization_switch: bool = True


class MangaWorkspace(MangaModel):
    schema_version: Literal[1] = 1
    kind: Literal["manga"] = "manga"
    id: str = Field(default_factory=identifier, pattern=r"^[a-f0-9]{32}$")
    title: str = "漫画工程"
    revision: int = Field(default=0, ge=0)
    pages: list[MangaPage] = Field(default_factory=list)
    settings: MangaSettings = Field(default_factory=MangaSettings)

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [p.id for p in self.pages] + [r.id for p in self.pages for r in p.regions]
        if len(ids) != len(set(ids)):
            raise ValueError("页面和文字框 ID 重复")
        for page in self.pages:
            for region in page.regions:
                for rect in (region.ocr_rect, region.erase_rect, region.layout_rect):
                    if (
                        rect.x + rect.width > page.width + 0.01
                        or rect.y + rect.height > page.height + 0.01
                    ):
                        raise ValueError("文字框超出图片边界")
        return self
