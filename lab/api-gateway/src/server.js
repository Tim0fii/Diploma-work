// api-gateway: entry point of the demo shop (Node.js + Express 5).
// OpenTelemetry is preloaded via `node --import ./src/instrumentation.mjs src/server.js`
// (http, express, undici/fetch and pino instrumentations; pino records are exported as OTLP logs).

import { trace } from '@opentelemetry/api'
import express from 'express'
import pino from 'pino'

import { createFaults } from './faults.js'

const PORT = Number(process.env.PORT ?? 8080)
const ORDER_URL = process.env.ORDER_SERVICE_URL ?? 'http://order-service:8000'
const PAYMENT_URL = process.env.PAYMENT_SERVICE_URL ?? 'http://payment-service:8080'

const logger = pino({ level: 'info', base: { service: 'api-gateway' } })
const faults = createFaults(logger)
const app = express()

app.use(express.json({ limit: '16kb' }))
// Expose the trace id so clients (k6, smoke tests) can look the request up in Tempo / Loki.
app.use((_req, res, next) => {
  const span = trace.getActiveSpan()
  if (span) res.setHeader('x-trace-id', span.spanContext().traceId)
  next()
})
app.use(faults.middleware)
app.use('/__fault', faults.router)

app.get('/healthz', (_req, res) => res.json({ status: 'ok' }))

class UpstreamError extends Error {
  constructor(service, status, detail) {
    super(`${service} returned ${status}`)
    this.service = service
    this.status = status
    this.detail = detail
  }
}

async function callJson(service, url, options, timeoutMs) {
  let response
  try {
    response = await fetch(url, {
      ...options,
      headers: { 'content-type': 'application/json', ...options.headers },
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch (error) {
    throw new UpstreamError(service, 504, `${error.name}: ${error.message}`)
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new UpstreamError(service, response.status, body)
  return body
}

// Checkout = create order (order-service -> inventory-service, shop-db) + authorise payment.
app.post('/api/checkout', async (req, res, next) => {
  try {
    const items = req.body?.items
    if (!Array.isArray(items) || items.length === 0) {
      return res.status(422).json({ error: 'items must be a non-empty array' })
    }
    const order = await callJson('order-service', `${ORDER_URL}/orders`, { method: 'POST', body: JSON.stringify({ items }) }, 8000)
    const payment = await callJson(
      'payment-service',
      `${PAYMENT_URL}/payments`,
      { method: 'POST', body: JSON.stringify({ order_id: order.order_id, amount_cents: order.total_cents }) },
      3000,
    )
    logger.info({ order_id: order.order_id, payment_id: payment.payment_id, total_cents: order.total_cents }, 'checkout completed')
    res.json({ order_id: order.order_id, payment_id: payment.payment_id, total_cents: order.total_cents })
  } catch (error) {
    next(error)
  }
})

app.get('/api/orders/:id', async (req, res, next) => {
  try {
    const order = await callJson('order-service', `${ORDER_URL}/orders/${encodeURIComponent(req.params.id)}`, { method: 'GET' }, 5000)
    logger.info({ order_id: order.id }, 'order fetched')
    res.json(order)
  } catch (error) {
    next(error)
  }
})

// Upstream 4xx are passed through; upstream 5xx/timeouts become 502/504 with an error log.
app.use((error, req, res, _next) => {
  if (error instanceof UpstreamError) {
    if (error.status >= 400 && error.status < 500) {
      logger.warn({ upstream: error.service, status: error.status, path: req.path }, 'upstream rejected request')
      return res.status(error.status).json({ error: error.message, detail: error.detail })
    }
    logger.error({ upstream: error.service, status: error.status, detail: error.detail, path: req.path }, 'upstream failure')
    return res.status(error.status === 504 ? 504 : 502).json({ error: error.message })
  }
  logger.error({ err: error, path: req.path }, 'unhandled error')
  res.status(500).json({ error: 'internal error' })
})

const server = app.listen(PORT, () => logger.info({ port: PORT }, 'api-gateway listening'))

const shutdown = () => server.close(() => process.exit(0))
process.on('SIGTERM', shutdown)
process.on('SIGINT', shutdown)
