import re
from pathlib import Path
from typing import Iterable

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.DOTALL)
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_IGNORED_FILES = {"README.md", "reference.md"}
_IGNORED_DIRS = {"references", "system-prompts"}


class SkillMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    version: str = Field(default="1.0.0", min_length=1)
    triggers: list[str] = Field(default_factory=list)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    trigger: str | list[str] | None = None
    mcps: str | list[str] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not _NAME_RE.fullmatch(value):
            raise ValueError(
                "name must be a lowercase slug using letters, digits, '-' or '_'"
            )
        return value

    @model_validator(mode="after")
    def merge_singular_trigger(self) -> "SkillMetadata":
        if self.trigger:
            items = (
                [t.strip() for t in self.trigger.split(",") if t.strip()]
                if isinstance(self.trigger, str)
                else self.trigger
            )
            self.triggers = list(dict.fromkeys([*self.triggers, *items]))
        return self


class Skill(SkillMetadata):
    path: Path
    content: str


def parse_skill(text: str, source: str | Path = "<memory>") -> Skill:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        raise ValueError(f"skill {source} is missing valid YAML frontmatter")
    frontmatter, content = match.groups()
    metadata = yaml.safe_load(frontmatter) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"skill {source} frontmatter must be a mapping")
    try:
        parsed = SkillMetadata.model_validate(metadata)
    except ValidationError as exc:
        raise ValueError(f"invalid skill {source}: {exc}") from exc
    return Skill(**parsed.model_dump(), path=Path(source), content=content.strip())


class SkillLibrary:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self._skills: dict[str, Skill] = {}
        self.errors: list[str] = []
        self.reload()

    def reload(self) -> None:
        skills: dict[str, Skill] = {}
        errors: list[str] = []
        if not self.directory.exists():
            self._skills = skills
            self.errors = errors
            return
        for path in sorted(self.directory.rglob("*.md")):
            rel_parts = path.relative_to(self.directory).parts
            if path.name in _IGNORED_FILES or any(
                part in _IGNORED_DIRS for part in rel_parts
            ):
                continue
            try:
                skill = self._load_skill(path)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                errors.append(str(exc))
                continue
            if skill.name in skills:
                errors.append(
                    f"duplicate skill name '{skill.name}' in {path} and {skills[skill.name].path}"
                )
                continue
            skills[skill.name] = skill
        self._skills = skills
        self.errors = errors

    def _load_skill(self, path: Path) -> Skill:
        return parse_skill(path.read_text(encoding="utf-8"), path)

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def all(self) -> list[Skill]:
        return list(self._skills.values())

    def find(self, query: str) -> list[Skill]:
        query = query.casefold()
        matches = []
        for skill in self.all():
            haystack = " ".join(
                [
                    skill.name,
                    skill.description,
                    *skill.triggers,
                    *skill.inputs,
                    *skill.outputs,
                ]
            ).casefold()
            if query in haystack:
                matches.append(skill)
        return matches

    def require(self, name: str) -> Skill:
        skill = self.get(name)
        if skill is None:
            raise KeyError(f"unknown skill: {name}")
        return skill

    def names(self) -> Iterable[str]:
        return self._skills.keys()
