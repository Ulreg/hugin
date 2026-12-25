import pytest

from hugin.skills import SkillLibrary


def write_skill(path, name="log-review"):
    path.write_text(
        f"""---
name: {name}
description: Review structured tool output
triggers: [log, review]
---
Use this reference when reviewing structured output.
""",
        encoding="utf-8",
    )


def test_skill_library_loads_and_finds_skills(tmp_path):
    write_skill(tmp_path / "log-review.md")
    library = SkillLibrary(tmp_path)
    assert library.require("log-review").name == "log-review"
    assert len(library.find("log")) == 1


def test_skill_library_hot_reloads(tmp_path):
    library = SkillLibrary(tmp_path)
    assert library.all() == []
    write_skill(tmp_path / "new-skill.md", name="new-skill")
    library.reload()
    assert library.get("new-skill") is not None


def test_skill_metadata_defaults(tmp_path):
    write_skill(tmp_path / "log-review.md")
    skill = SkillLibrary(tmp_path).require("log-review")
    assert skill.version == "1.0.0"
    assert skill.inputs == []
    assert skill.outputs == []


def test_skill_library_rejects_missing_description(tmp_path):
    (tmp_path / "bad.md").write_text(
        "---\nname: bad-skill\n---\nContent\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid skill"):
        SkillLibrary(tmp_path)


def test_skill_library_rejects_unknown_fields(tmp_path):
    (tmp_path / "bad.md").write_text(
        """---
name: bad-skill
description: Valid description
triggerz: [typo]
---
Content
""",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="invalid skill"):
        SkillLibrary(tmp_path)


def test_skill_library_rejects_duplicate_names(tmp_path):
    write_skill(tmp_path / "one.md", name="same-skill")
    write_skill(tmp_path / "two.md", name="same-skill")
    with pytest.raises(ValueError, match="duplicate skill name"):
        SkillLibrary(tmp_path)


def test_skill_library_reload_keeps_previous_on_error(tmp_path):
    write_skill(tmp_path / "good.md")
    library = SkillLibrary(tmp_path)
    (tmp_path / "bad.md").write_text("not frontmatter", encoding="utf-8")
    with pytest.raises(ValueError):
        library.reload()
    assert library.get("log-review") is not None
