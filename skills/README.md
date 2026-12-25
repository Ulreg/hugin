# Skill library

Skills are Markdown files with YAML frontmatter. They are loaded from a mounted directory and can be added or removed without rebuilding the orchestrator.

Required frontmatter fields:

- `name`: unique skill identifier
- `description`: short explanation of when the skill applies
- `triggers`: optional list of keywords used by `SkillLibrary.find`

Each skill should state its purpose, inputs, outputs, and handoff boundaries. Skills must not request network access outside the active approved scope. New targets require the normal operator approval workflow.
