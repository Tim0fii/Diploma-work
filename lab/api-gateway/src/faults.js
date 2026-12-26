// In-service fault flags (ADR-0003). Same HTTP contract as the Python and Go services:
//
//   GET    /__fault           current state
//   PUT    /__fault/errors    {"rate": 0.4}
//   PUT    /__fault/cpu       {"workers": 1}   Node is single-threaded: workers>0 blocks the event loop
//                                              for 70 % of every 100 ms slice (like a CPU-hungry handler)
//   PUT    /__fault/memory    {"mb_per_sec": 5, "max_mb": 256}
//   DELETE /__fault           clear every fault
//
// Ground truth (fault_injections) is recorded by the platform's lab-control API (Phase 3).

import express from 'express'

const CPU_SLICE_MS = 100
const CPU_BUSY_MS = 70

// Deterministic PRNG (mulberry32) so error injection is reproducible with FAULT_SEED.
function mulberry32(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function createFaults(logger) {
  const random = mulberry32(Number(process.env.FAULT_SEED ?? 42))
  const state = { errorRate: 0, cpuWorkers: 0, memMbPerSec: 0, memMaxMb: 0, updatedAt: new Date() }
  let cpuTimer = null
  let memTimer = null
  let memory = []

  const snapshot = () => ({
    errors: { rate: state.errorRate },
    cpu: { workers: state.cpuWorkers },
    memory: { mb_per_sec: state.memMbPerSec, max_mb: state.memMaxMb, allocated_mb: memory.length },
    updated_at: state.updatedAt.toISOString(),
  })

  const setCpu = (workers) => {
    clearInterval(cpuTimer)
    cpuTimer = null
    state.cpuWorkers = workers
    if (workers > 0) {
      cpuTimer = setInterval(() => {
        const end = performance.now() + CPU_BUSY_MS
        while (performance.now() < end) {
          // busy wait
        }
      }, CPU_SLICE_MS)
    }
  }

  const setMemory = (mbPerSec, maxMb) => {
    clearInterval(memTimer)
    memTimer = null
    memory = []
    state.memMbPerSec = mbPerSec
    state.memMaxMb = mbPerSec > 0 ? maxMb : 0
    if (mbPerSec > 0) {
      memTimer = setInterval(() => {
        for (let i = 0; i < mbPerSec && memory.length < maxMb; i++) {
          memory.push(Buffer.alloc(1024 * 1024, 1)) // filled -> resident
        }
      }, 1000)
    }
  }

  const changed = (res, kind, params) => {
    state.updatedAt = new Date()
    const appliedAt = state.updatedAt.toISOString()
    logger.warn({ kind, params, applied_at: appliedAt }, 'fault flag changed')
    res.json({ applied_at: appliedAt, state: snapshot() })
  }

  const router = express.Router()
  router.get('/', (_req, res) => res.json(snapshot()))
  router.put('/errors', (req, res) => {
    const rate = Number(req.body?.rate)
    if (!(rate >= 0 && rate <= 1)) return res.status(422).json({ error: 'rate must be in [0, 1]' })
    state.errorRate = rate
    changed(res, 'errors', { rate })
  })
  router.put('/cpu', (req, res) => {
    const workers = Number(req.body?.workers)
    if (!(Number.isInteger(workers) && workers >= 0 && workers <= 8)) {
      return res.status(422).json({ error: 'workers must be in [0, 8]' })
    }
    setCpu(workers)
    changed(res, 'cpu', { workers })
  })
  router.put('/memory', (req, res) => {
    const mbPerSec = Number(req.body?.mb_per_sec)
    const maxMb = Number(req.body?.max_mb ?? 256)
    if (!(Number.isInteger(mbPerSec) && mbPerSec >= 0 && mbPerSec <= 100 && maxMb >= 1 && maxMb <= 2048)) {
      return res.status(422).json({ error: 'mb_per_sec in [0, 100], max_mb in [1, 2048]' })
    }
    setMemory(mbPerSec, maxMb)
    changed(res, 'memory', { mb_per_sec: mbPerSec, max_mb: maxMb })
  })
  router.delete('/', (_req, res) => {
    state.errorRate = 0
    setCpu(0)
    setMemory(0, 0)
    changed(res, 'clear', {})
  })

  // Answers a share of requests with HTTP 500 while the errors fault is active.
  const middleware = (req, res, next) => {
    if (req.path === '/healthz' || req.path.startsWith('/__fault')) return next()
    if (state.errorRate > 0 && random() < state.errorRate) {
      logger.error({ path: req.path }, 'injected fault: returning HTTP 500')
      return res.status(500).json({ error: 'injected fault' })
    }
    next()
  }

  return { router, middleware }
}
