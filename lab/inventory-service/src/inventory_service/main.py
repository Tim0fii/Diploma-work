"""inventory-service: product catalogue and stock reservations.

Talks to shop-db through the Toxiproxy proxy `inventory_db` (scenario S4 cuts exactly this edge).
"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sentinel_lab.faults import install_faults
from sentinel_lab.telemetry import instrument_app, instrument_engine, setup_telemetry
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

setup_telemetry()
logger = logging.getLogger("inventory")

engine = create_async_engine(
    os.environ["DATABASE_URL"],
    pool_size=10,
    max_overflow=5,
    pool_timeout=5,
    pool_pre_ping=True,
    # Bounded waits: a Toxiproxy timeout/latency fault surfaces as errors, not hung requests.
    connect_args={"timeout": 3, "command_timeout": 5},
)
instrument_engine(engine)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


app = FastAPI(title="inventory-service", lifespan=lifespan)
instrument_app(app)
install_faults(app)


class Item(BaseModel):
    product_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=10)


class ReservationRequest(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=10)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/products")
async def list_products() -> list[dict[str, Any]]:
    async with engine.connect() as conn:
        result = await conn.execute(
            text("SELECT id, sku, name, price_cents, stock FROM products ORDER BY id")
        )
        rows = [dict(row) for row in result.mappings()]
    logger.info("listed %d products", len(rows))
    return rows


@app.post("/reservations")
async def reserve(request: ReservationRequest) -> dict[str, Any]:
    lines: list[dict[str, int]] = []
    # Lock rows in a fixed order so concurrent reservations cannot deadlock.
    items = sorted(request.items, key=lambda item: item.product_id)
    async with engine.begin() as conn:
        for item in items:
            row = (
                await conn.execute(
                    text(
                        "UPDATE products SET stock = stock - :qty "
                        "WHERE id = :id AND stock >= :qty RETURNING price_cents"
                    ),
                    {"qty": item.quantity, "id": item.product_id},
                )
            ).first()
            if row is None:
                logger.warning("product %d unavailable (qty %d)", item.product_id, item.quantity)
                raise HTTPException(
                    status_code=409, detail=f"product {item.product_id} unavailable"
                )
            lines.append(
                {"product_id": item.product_id, "quantity": item.quantity, "price_cents": row[0]}
            )
    total = sum(line["quantity"] * line["price_cents"] for line in lines)
    logger.info("reserved %d line(s) total_cents=%d", len(lines), total)
    return {"items": lines, "total_cents": total}
