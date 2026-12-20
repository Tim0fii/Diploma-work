# web — Sentinel UI

React 19 + TypeScript (strict) + Vite 8 + Tailwind 4. Phase 2 adds React Router, TanStack Query, Zod,
Recharts and React Flow (versions in `docs/02-technology-stack.md`).

TypeScript is pinned to **6.0.x**, not 7.1: typescript-eslint does not support the native TS 7 compiler yet
(see `docs/adr/ADR-0006-typescript-6-instead-of-7.md`).

```powershell
npm ci             # install from package-lock.json
npm run dev        # http://localhost:5173
npm run lint       # ESLint (type-aware)
npm run typecheck  # tsc -b
npm test           # Vitest
npm run build
```
