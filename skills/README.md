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

- Skills are loaded from `*.md` files recursively.
- `README.md` files are ignored.
- Invalid frontmatter, unknown fields and duplicate names raise clear errors.
- Reload is atomic: if a new skill is invalid, the previous valid library remains loaded.

Each skill should state its purpose, inputs, outputs and handoff boundaries. Skills must not request network access outside the active approved scope. New targets require the normal operator approval workflow.
