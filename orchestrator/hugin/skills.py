from pathlib import Path
from typing import Iterable

import yaml
from pydantic import BaseModel, Field


class Skill(BaseModel):
    name: str
    description: str
    triggers: list[str] = Field(default_factory=list)
    path: Path
    content: str


class SkillLibrary:
    def __init__(self, directory: str | Path):
        self.directory = Path(directory)
        self._skills: dict[str, Skill] = {}
        self.reload()

    def reload(self) -> None:
        skills: dict[str, Skill] = {}
        if not self.directory.exists():
            self._skills = skills
            return
        for path in sorted(self.directory.rglob("*.md")):
            if path.name == "README.md":
                continue
            skill = self._load_skill(path)
            if skill.name in skills:
                raise ValueError(f"duplicate skill name: {skill.name}")
            skills[skill.name] = skill
        self._skills = skills

    def _load_skill(self, path: Path) -> Skill:
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            raise ValueError(f"skill {path} is missing YAML frontmatter")
        _, frontmatter, content = text.split("---", 2)
        metadata = yaml.safe_load(frontmatter) or {}
        if not isinstance(metadata, dict):
            raise ValueError(f"skill {path} frontmatter must be a mapping")
        return Skill(
            name=str(metadata["name"]),
            description=str(metadata["description"]),
            triggers=[str(item) for item in metadata.get("triggers", [])],
            path=path,
            content=content.strip(),
        )

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def all(self) -> list[Skill]:
        return list(self._skills.values())

    def find(self, query: str) -> list[Skill]:
        query = query.casefold()
        matches = []
        for skill in self.all():
            haystack = " ".join([skill.name, skill.description, *skill.triggers]).casefold()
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
