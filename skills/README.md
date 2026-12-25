# Skill library

Skills are Markdown files with YAML frontmatter. They are loaded from a mounted directory and can be added or removed without rebuilding the orchestrator.

## Frontmatter

Required fields:

- `name`: unique lowercase slug using letters, digits, `-` or `_`
- `description`: short explanation of when the skill applies

Optional fields:

- `version`: skill version, default `1.0.0`
- `triggers`: keywords used by `SkillLibrary.find`
- `inputs`: expected structured inputs
- `outputs`: expected structured outputs

Unknown frontmatter fields are rejected so typos are visible immediately.

## Example

```yaml
---
name: log-review
description: Review structured tool output
version: "1.0.0"
triggers: [log, review]
inputs:
  - raw tool output
outputs:
  - closed-list classification
---
## Purpose
...
## Boundaries
...
```

## Loading and validation

- Skills are loaded only from files named `SKILL.md`, recursively.
- Other Markdown files such as `README.md`, `reference.md`, `system-prompts/*.md`, and `references/*.md` are ignored.
- Invalid frontmatter, unknown fields and duplicate names raise clear errors.
- Invalid files are skipped and listed as errors in the GUI; valid skills remain available.

Each skill should state its purpose, inputs, outputs and handoff boundaries. Skills must not request network access outside the active approved scope. New targets require the normal operator approval workflow.
