# Prompt register

Every prompt the system runs is a versioned file. Its `id` and `version` are written to the
decision log with each decision it influenced. Change the version whenever the text changes,
because cached responses are keyed on it.

| ID | Version | File | Purpose | Serves |
|---|---|---|---|---|
| PR-GEN-01 | 1.0.0 | [build/generate_answer.md](build/generate_answer.md) | Draft a cited answer from retrieved passages, or say the docs do not answer | A6, A7 |

`build/` holds prompts that run inside the system. `evaluation/` holds prompts used to judge output.
The Stage 3 workbook carries each prompt's specification and the requirement it traces to.
