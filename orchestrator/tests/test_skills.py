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
