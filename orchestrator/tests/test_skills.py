from hugin.skills import SkillLibrary


def write_skill(directory, name="log-review"):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(
        f"""---
name: {name}
description: Review structured tool output
triggers: [log, review]
---
Use this reference when reviewing structured output.
""",
        encoding="utf-8",
    )


def write_invalid_skill(directory, content):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(content, encoding="utf-8")


def test_skill_library_loads_and_finds_skills(tmp_path):
    write_skill(tmp_path / "log-review")
    library = SkillLibrary(tmp_path)
    assert library.require("log-review").name == "log-review"
    assert len(library.find("log")) == 1


def test_skill_library_hot_reloads(tmp_path):
    library = SkillLibrary(tmp_path)
    assert library.all() == []
    write_skill(tmp_path / "new-skill", name="new-skill")
    library.reload()
    assert library.get("new-skill") is not None


def test_skill_metadata_defaults(tmp_path):
    write_skill(tmp_path / "log-review")
    skill = SkillLibrary(tmp_path).require("log-review")
    assert skill.version == "1.0.0"
    assert skill.inputs == []
    assert skill.outputs == []


def test_skill_library_collects_missing_description_errors(tmp_path):
    write_invalid_skill(tmp_path / "bad", "---\nname: bad-skill\n---\nContent\n")
    library = SkillLibrary(tmp_path)
    assert library.all() == []
    assert any("invalid skill" in error for error in library.errors)


def test_skill_library_collects_unknown_field_errors(tmp_path):
    write_invalid_skill(
        tmp_path / "bad",
        """---
name: bad-skill
description: Valid description
triggerz: [typo]
---
Content
""",
    )
    library = SkillLibrary(tmp_path)
    assert library.all() == []
    assert any("invalid skill" in error for error in library.errors)


def test_skill_library_collects_duplicate_name_errors(tmp_path):
    write_skill(tmp_path / "one", name="same-skill")
    write_skill(tmp_path / "two", name="same-skill")
    library = SkillLibrary(tmp_path)
    assert len(library.all()) == 1
    assert any("duplicate skill name" in error for error in library.errors)


def test_skill_library_reload_keeps_valid_skills_and_records_errors(tmp_path):
    write_skill(tmp_path / "good")
    library = SkillLibrary(tmp_path)
    write_invalid_skill(tmp_path / "bad", "not frontmatter")
    library.reload()
    assert library.get("log-review") is not None
    assert library.errors


def test_skill_library_ignores_reference_markdown(tmp_path):
    write_skill(tmp_path / "good")
    (tmp_path / "good" / "reference.md").write_text("not frontmatter", encoding="utf-8")
    prompts = tmp_path / "good" / "system-prompts"
    prompts.mkdir()
    (prompts / "prompt.md").write_text("not frontmatter", encoding="utf-8")
    library = SkillLibrary(tmp_path)
    assert library.get("log-review") is not None
    assert library.errors == []
