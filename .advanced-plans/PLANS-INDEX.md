# Plans Index

| Phase | Name | Status | Plan | Loops | Source spec |
|-------|------|--------|------|-------|-------------|
| 1 | Edison Agent Contract (async submit/poll + structured output) | COMPLETE | [phase-1/plan.md](phases/phase-1/plan.md) | 8/8 | `docs/superpowers/specs/2026-06-03-edison-agent-contract-design.md` |

## Phase 1 — Ralph Loops
Loop file: [phase-1/loops.md](phases/phase-1/loops.md)

| Loop | Name | Wave | Type | on_max_iter | Depends on |
|------|------|------|------|-------------|-----------|
| 001 | API spike | 1 | investigation | checkpoint | — |
| 003 | env_loader | 1 | implementation | escalate | — |
| 002 | Contract core | 2 | implementation | escalate | 001 |
| 004 | Wire literature | 3 | implementation | escalate | 002, 003 |
| 005 | Wire precedent | 3 | implementation | escalate | 002, 003 |
| 006 | async_batch contract | 3 | implementation | escalate | 002, 003 |
| 007 | Latency benchmark | 4 | measurement | checkpoint | 004, 005 |
| 008 | Agent-contract docs | 5 | documentation | checkpoint | 007 |

## Phase 1 — critical path
`001 spike → 002 contract core → (004 lit ｜ 005 prec ｜ 006 async) → 007 benchmark → 008 docs`
5 waves; Wave 3 runs up to 3 loops in parallel (separate scripts + test files, no shared files).
