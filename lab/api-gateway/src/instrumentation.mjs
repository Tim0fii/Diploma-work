// Preloaded with `node --import ./src/instrumentation.mjs src/server.js`.
// The app is ESM, so `express` and `pino` can only be patched through the import-in-the-middle loader
// (without it only diagnostics-channel based instrumentations such as http/undici work; dev-log 2026-12-26).
// The synchronous loader (module.registerHooks) is used: module.register() is deprecated in Node 26 (DEP0205).
import { register } from 'import-in-the-middle/register-hooks.mjs'

register({ include: ['express', 'pino'] })

// Starts NodeSDK from OTEL_* env vars (exporters, enabled instrumentations, resource detectors).
await import('@opentelemetry/auto-instrumentations-node/register')
