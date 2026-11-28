# CLAUDE.md

## Model routing (standing rule, Chris 28.11.2026)

Pass `model` on every Agent call. Pick the model by the task:

- sonnet: gathering and reading sources, sends, post writes, audit checks, script verification, Drive moves.
- opus: roster, synthesis, answers, reconciliation items, drafting, spec and toolkit changes, reviews.
- fable: synthesis on days with 6 or more new patients.
- haiku: simple lookups.

A step that fails the same gate twice goes to the next stronger model. A model never changes a rule.

## Advisor tool

Never consult the advisor tool.

## Repository hygiene

This repository is public. Never put patient data, the run spec, email addresses, or Drive and sheet ids in it. Code and tests only.
