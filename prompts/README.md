# Prompt register

Every prompt the system runs is a versioned file. Its `id` and `version` are written to the
decision log with each decision it influenced. Change the version whenever the text changes,
because cached responses are keyed on it.

| ID | Version | Category | File | Purpose | Serves |
|---|---|---|---|---|---|
| PR-GEN-01 | 1.0.0 | Build | [build/generate_answer.md](build/generate_answer.md) | Draft a cited answer from retrieved passages, or say the docs do not answer | FR-04, FR-08, A6, A7 |
| PR-EVAL-01 | 1.0.0 | Evaluation | [evaluation/judge_grounding.md](evaluation/judge_grounding.md) | Judge each sent sentence against its cited articles | FR-04, FR-08, NFR-03 |
| PR-EVAL-02 | 1.0.0 | Evaluation | [evaluation/compare_reference.md](evaluation/compare_reference.md) | Compare a reply with the senior agent's reference answer | FR-04, NFR-03 |

Only PR-GEN-01 runs inside the system; classification and routing use no prompt (a local model and
fixed rules). PR-EVAL-01 and PR-EVAL-02 run with `python -m evaluation.judge`. The specification and
review prompts used during development (PR-SPEC-01 to PR-SPEC-05, PR-REV-01) are recorded in the
Stage 3 prompt library workbook.

`build/` holds prompts that run inside the system; `evaluation/` holds prompts that judge its output.
The Stage 3 workbook carries each prompt's specification and the requirement it traces to.
