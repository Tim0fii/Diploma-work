# ADR-0006: TypeScript 6.0 instead of 7.1 for the web app
- Status: accepted (re-evaluate when typescript-eslint supports TS 7) · Date: 2026-12-20
## Context
docs/02 planned TypeScript 7.1.x (the native, Go-based compiler) together with ESLint 10.17 and flagged the risk:
"if a tool breaks, fall back to TS 6.x and record an ADR". During Phase 0 scaffolding (2026-12-20):
- `typescript-eslint@8.76.0` (latest) declares the peer dependency `typescript >=4.8.4 <6.1.0`.
- `typescript@7.1.2` ships only platform-native binaries (`@typescript/typescript-<os>-<arch>`), with no JavaScript
  compiler API, which typescript-eslint's parser and type-aware rules need.
- The official Vite template (`create-vite@9.4.1`, `react-ts`) has already switched to TS 7.0 + **oxlint**, dropping
  ESLint, for the same reason.
## Decision
Pin `typescript@6.0.3` (the latest 6.x, the last JavaScript-based compiler line) and keep ESLint 10.17 with
`typescript-eslint` strict type-checked rules, `eslint-plugin-react-hooks` and `eslint-plugin-react-refresh`.
All other frontend versions stay as in docs/02.
## Alternatives considered
- **TS 7.1 + oxlint** (what the Vite template does): fastest type-check and lint, but replaces ESLint (named in
  CLAUDE.md and docs/02), and React-hooks and type-aware coverage in oxlint is less mature. A larger deviation than a
  minor-version fallback.
- **TS 7.1 for `tsc` + TS 6.0 alias only for ESLint**: two compilers can disagree about types, and two `tsc` binaries
  make the setup confusing. Rejected.
- **TS 7.1 without linting**: violates the quality requirement (NFR-08, pre-commit with eslint).
## Consequences (positive / negative)
+ Mature, well-documented toolchain; type-aware lint rules work; one compiler for build, IDE and lint.
+ Moving to TS 7 later is a version bump plus an ESLint/oxlint decision, with no code rewrite.
− Slower type-checking than the native compiler (irrelevant at this project's size).
− Not the newest TypeScript major at defense time; state this in the thesis under "Deviations".
