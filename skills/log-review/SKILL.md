---
name: log-review
description: Review structured tool output and classify errors or duplicates
version: "1.0.0"
triggers: [log, review, triage]
inputs:
  - raw tool output
  - existing finding identifiers
outputs:
  - closed-list classification
---
## Purpose
Help a worker interpret structured output without invoking the main reasoning model for trivial closed-list decisions.

## Inputs
Raw tool output and existing finding identifiers.

## Outputs
A closed-list classification with a confidence score.

## Boundaries
This skill does not approve new targets and does not replace operator review for ambiguous results.
