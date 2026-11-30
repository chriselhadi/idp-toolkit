# CLAUDE.md

## Model routing (standing rule, Chris 28.11.2026)

Pass `model` on every Agent call. Pick the model by the task:

- sonnet: gathering and reading sources, sends, post writes, audit checks, script verification, Drive moves.
- opus: roster, synthesis (every day, also with many new patients), answers, reconciliation items, drafting, spec and toolkit changes, reviews.
- haiku: simple lookups.

A step that fails the same gate twice goes to the next stronger model. A model never changes a rule.

## Reviews (Chris 28.11.2026)

Review specs, toolkit changes and cleaning drafts with the Elephant-Goldfish plugin reviewers (egm agents: comprehension, structural, implementation-readiness, zoom-out, design, codebase-details), each with fresh context, before merging or applying.

## Patient matters (Chris 30.11.2026)

Patient specific matters (a named patient, a room, a culture, an order, a list decision) are discussed only in the reconciliation email, never in chat. Chat is for conceptual or algorithm errors that may affect future synthesis and delivery (parser faults, routing, gates, formats, the spec). The run's closing note is the one exception: the spec requires it to carry the ID list.

## Repository hygiene

This repository is public. Never put patient data, the run spec, email addresses, or Drive and sheet ids in it. Code and tests only.
