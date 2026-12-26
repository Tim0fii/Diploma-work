"""OpenTelemetry setup shared by the Python demo services: traces, metrics and logs over OTLP/HTTP.

Configuration comes from the standard OTEL_* environment variables (set in infra/docker-compose.yml):
OTEL_SERVICE_NAME, OTEL_RESOURCE_ATTRIBUTES, OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_METRIC_EXPORT_INTERVAL,
OTEL_SEMCONV_STABILITY_OPT_IN=http (-> `http.server.request.duration` in seconds, same name as Go/Node).

SDK 1.46 note: the logs SDK is `opentelemetry.sdk.logs` (the `_logs` module is deprecated) and
`LoggingHandler` lives in opentelemetry-instrumentation-logging.
"""

import logging
import sys

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from sqlalchemy.ext.asyncio import AsyncEngine

_EXCLUDED_URLS = "healthz,__fault"


class _TraceContextFilter(logging.Filter):
    """Adds trace_id/span_id to every record so stdout lines can be matched with traces."""

    def filter(self, record: logging.LogRecord) -> bool:
        ctx = trace.get_current_span().get_span_context()
        record.trace_id = f"{ctx.trace_id:032x}" if ctx.is_valid else "-"
        record.span_id = f"{ctx.span_id:016x}" if ctx.is_valid else "-"
        return True


def setup_telemetry() -> None:
    """Install global tracer/meter/logger providers. Call once, before the app starts serving."""
    resource = Resource.create()  # reads OTEL_SERVICE_NAME and OTEL_RESOURCE_ATTRIBUTES

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    reader = PeriodicExportingMetricReader(OTLPMetricExporter())
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    stdout = logging.StreamHandler(sys.stdout)
    stdout.addFilter(_TraceContextFilter())
    stdout.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s trace_id=%(trace_id)s span_id=%(span_id)s %(message)s"
        )
    )
    root.addHandler(stdout)
    # OTLP export to Loki; trace_id/span_id are attached by the handler from the active span.
    root.addHandler(LoggingHandler(level=logging.INFO, logger_provider=logger_provider))

    HTTPXClientInstrumentor().instrument()


def instrument_app(app: FastAPI) -> None:
    """Server spans + http.server.* metrics, and an error log (with trace context) for unhandled errors."""
    # exclude_spans drops the per-message ASGI "http send/receive" spans (noise in every trace).
    FastAPIInstrumentor.instrument_app(
        app, excluded_urls=_EXCLUDED_URLS, exclude_spans=["receive", "send"]
    )

    @app.exception_handler(Exception)
    async def log_unhandled(request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("sentinel.error").error(
            "unhandled error on %s %s: %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
            exc,
        )
        return JSONResponse({"error": "internal error"}, status_code=500)


def instrument_engine(engine: AsyncEngine) -> None:
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
