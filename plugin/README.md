# act101 Plugin

AST-aware code transformer for AI agents. Analysis, refactoring, and verification over MCP, across 160+ grammars.

## Features

- **Tool groups**: Exploration, Navigation, Understanding, Refactoring, Verification, Architecture, Porting, History — run the `status` tool for the live surface
- **Preview mode**: See changes before applying, with full undo/redo history
- **160+ grammars**: from TypeScript, Python, Rust, Go, and Java to representational formats like JSON, YAML, and Markdown

## Installation

### Claude Code

```
claude plugin marketplace add act101-ai/act101
claude plugin install act101@act101-marketplace
```

### Codex

```
codex plugin marketplace add act101-ai/act101
# Then in any Codex session:
#   /plugins   → select act101 → Install
```

Marketplace plugins require `act` already on `PATH`. Install the binary
first with the shell installer, Homebrew, or a manual release download;
the binary owns update and license behavior.

### Cursor

```
act install cursor
```

This writes the `act101` MCP server entry into `~/.cursor/mcp.json`
(preserving any other servers and JSONC comments). Restart Cursor to load it.

Or install from the Cursor marketplace once published, or one-click:

[![Add act101 to Cursor](https://img.shields.io/badge/Add%20to-Cursor-000000?logo=cursor)](cursor://anysphere.cursor-deeplink/mcp/install?name=act101&config=eyJjb21tYW5kIjoiYWN0IiwiYXJncyI6WyJtY3AiLCJzZXJ2ZSJdLCJlbnYiOnsiQUNUX0xPR19MRVZFTCI6Indhcm4ifX0=)

One-click install requires `act` already on your `PATH` (via the shell
installer or a manual download).

### Zed

Install `act` first with the shell installer, Homebrew, or a manual
release download, then install the Zed extension. The extension starts
`act mcp serve` using the `act` binary already on your `PATH`.

## Skills

One entry per directory in `skills/`; each skill's own file carries its tier and full usage.

- `agent-safety-audit` — Audit whether an AI agent edit is safe: secret surface, taint flow, change impact, and API surface composed into a safety report
- `analysis-protocol` — Shared analysis-protocol reference used by the analysis skills (not directly invocable; no SKILL.md by design)
- `architectural-refactoring` — Execute structural decompositions from an architectural analysis report: break cycles, split god classes, reduce coupling
- `architecture-audit` — Comprehensive architectural overview: structure, health, patterns, prioritized findings
- `boundary-analysis` — Find extraction candidates and analyze module boundaries before decomposing a component
- `change-impact` — "What breaks if I change X?" — fast impact assessment before modifying a file or symbol
- `code-generation` — Batch-generate boilerplate (constructors, accessors, builders, equality, serialization) from existing types
- `code-navigation` — Traverse large repositories efficiently: explore unfamiliar code, map dependencies, understand API surfaces
- `code-review` — Review code for bugs, complexity, unused symbols, and structural issues using AST-aware analysis
- `dead-in-production` — Safely remove code: statically unreferenced ∩ never covered by tests ∩ never executed in production
- `deepening-survey` — Survey for shallow modules (wide interface, little implementation) and rank the deepenings worth making, each gated by `simulate`
- `define-work` — Turn a request into a design document and the first rows of the decisions ledger (`decisions.md`), before any code is written: repo recon, no questions (each open choice is a proposed row with a recommendation), and nothing built before the operator approves the rows at Gate 1
- `deliver-work` — Take finished work to one pull request and one CI round: the branch review when execution has not run it, the PR opened one time with its evidence, at most two fix pushes; merges and discards only on the operator's authorization
- `execute-work` — Run a work graph to completion: ready nodes scheduled in parallel, each node implemented test-first in its own checkout through its acceptance check and kept (after three failed attempts it is blocked with its commits and an `open` row in the decisions ledger; nothing is discarded), archived, one whole-branch review with one fix pass, Gate 2, and the finished branch handed to delivery
- `diagnose-defect` — Find a defect's root cause and fix it test-first: a deterministic reproduction, the code path read end to end, ranked hypotheses, a bisect for regressions, a fix at the cause, and the same mechanism found elsewhere
- `health-check` — Trend-aware code-health snapshot: what's getting worse, periodic quality check
- `hot-path-refactor` — Rank refactor targets by runtime profile hotness × static complexity and coupling
- `migration-assessment` — Assess migration/port readiness: what makes this codebase hard to rewrite
- `onboarding-map` — Guided reading order for an unfamiliar codebase, annotated with ownership and risk
- `plan-work` — Plan work as a resumable work graph: vertical-slice nodes with contracts, dependencies and one acceptance command each, cut from a design, validated, and approved by the operator at Gate 1; the pull request opens at delivery
- `port-verify` — Gate a cross-language port for correctness: behavioral equivalence, contract parity, manifest drift
- `refactor-receipt` — Emit durable content-addressed receipts proving a refactor was verified
- `refactoring` — Semantic refactoring with preview and undo: rename, extract, inline, move
- `safe-to-merge` — Deterministic merge verdict (MERGE / REVIEW / BLOCK / UNKNOWN) over every changed function via `act gate`
- `security-surface` — AppSec surface report: dangerous constructs, secret-touching code, source→sink taint flows
- `take-it-from-here` — Finish work the operator started (a roadmap, a partial design, a half-run work graph, an undelivered branch): find the stage it has reached, run the remaining stages of `define-work`, `plan-work`, `execute-work` and `deliver-work` in one session with the agent recording each decision, stop once at Gate 2, and deliver one final pull request (several programs as stacked pull requests under it)
- `verify-refactor` — Verify a refactor preserved behavior: contract, side-effect, and CFG-equivalence checks
- `work-graph` — Shared process rules (the decisions ledger `decisions.md`, the two gates, the one review), work-graph format, templates, ledger contract, full machinery and scripts used by `define-work`, `plan-work`, `execute-work` and `deliver-work` (not directly invocable; no SKILL.md by design)
- `where-bugs-live` — Find the riskiest code by combining churn, complexity, co-change coupling, and ownership

## Commands

- `/explore` — Explore code structure using query tools
- `/refactor` — Perform refactoring operations
- `/review` — Review code for issues

## Tool Reference

See [TOOLS.md](TOOLS.md) for the tool contract, conventions, and discovery flow.
