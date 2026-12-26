// Constant synthetic traffic for the demo shop (docs/05: constant load, fixed seed).
// 80 % checkouts with 1–3 random items, 20 % order look-ups of earlier orders.
// Env: BASE_URL, RATE (requests/s, default 20), DURATION (default 24h), SEED (default 42).

import { check } from 'k6'
import exec from 'k6/execution'
import http from 'k6/http'

const BASE_URL = __ENV.BASE_URL || 'http://api-gateway:8080'
const PRODUCTS = 20
const SEED = Number(__ENV.SEED || 42)

export const options = {
  discardResponseBodies: false,
  scenarios: {
    shop: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 20),
      timeUnit: '1s',
      duration: __ENV.DURATION || '24h',
      preAllocatedVUs: 20,
      maxVUs: 100,
    },
  },
}

const recentOrders = [] // per VU

// k6 1.x has no `randomSeed` option, so the script uses its own PRNG (mulberry32) seeded from SEED and
// the VU id: the same SEED gives the same request mix on every run (docs/05 reproducibility).
let rngState = null
function random() {
  if (rngState === null) rngState = (SEED * 1000003 + exec.vu.idInTest) >>> 0
  rngState = (rngState + 0x6d2b79f5) >>> 0
  let t = rngState
  t = Math.imul(t ^ (t >>> 15), t | 1)
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296
}

function randomInt(min, max) {
  return Math.floor(random() * (max - min + 1)) + min
}

export default function () {
  if (recentOrders.length > 0 && random() < 0.2) {
    const id = recentOrders[randomInt(0, recentOrders.length - 1)]
    const res = http.get(`${BASE_URL}/api/orders/${id}`, { tags: { name: 'GET /api/orders/:id' } })
    check(res, { 'order fetched': (r) => r.status === 200 })
    return
  }

  const count = randomInt(1, 3)
  const used = new Set()
  const items = []
  while (items.length < count) {
    const productId = randomInt(1, PRODUCTS)
    if (used.has(productId)) continue
    used.add(productId)
    items.push({ product_id: productId, quantity: randomInt(1, 2) })
  }
  const res = http.post(`${BASE_URL}/api/checkout`, JSON.stringify({ items }), {
    headers: { 'content-type': 'application/json' },
    tags: { name: 'POST /api/checkout' },
  })
  if (check(res, { 'checkout ok': (r) => r.status === 200 })) {
    recentOrders.push(res.json('order_id'))
    if (recentOrders.length > 50) recentOrders.shift()
  }
}
