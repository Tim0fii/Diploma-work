"""order-service: creates orders — reserves stock in inventory-service, then writes the order to shop-db.

Talks to shop-db through the Toxiproxy proxy `order_db` (scenario S1 adds latency on exactly this edge).
"""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sentinel_lab.faults import install_faults
from sentinel_lab.telemetry import instrument_app, instrument_engine, setup_telemetry
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

setup_telemetry()
logger = logging.getLogger("order")

engine = create_async_engine(
    os.environ["DATABASE_URL"],
    pool_size=10,
    max_overflow=5,
    pool_timeout=5,
    pool_pre_ping=True,
    connect_args={"timeout": 3, "command_timeout": 5},
)
instrument_engine(engine)
inventory = httpx.AsyncClient(base_url=os.environ["INVENTORY_URL"], timeout=httpx.Timeout(5.0))


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await inventory.aclose()
    await engine.dispose()


app = FastAPI(title="order-service", lifespan=lifespan)
instrument_app(app)
install_faults(app)


class Item(BaseModel):
    product_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=10)


class OrderRequest(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=10)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/orders", status_code=201)
async def create_order(request: OrderRequest) -> dict[str, Any]:
    try:
        response = await inventory.post("/reservations", json=request.model_dump())
    except httpx.HTTPError as exc:
        logger.error("inventory-service unreachable: %s: %s", type(exc).__name__, exc)
        raise HTTPException(status_code=502, detail="inventory-service unreachable") from exc
    if response.status_code == 409:
        raise HTTPException(status_code=409, detail=response.json().get("detail"))
    if response.status_code >= 400:
        logger.error("inventory-service returned HTTP %d", response.status_code)
        raise HTTPException(status_code=502, detail="inventory-service failed")

    reservation = response.json()
    async with engine.begin() as conn:
        order_id = (
            await conn.execute(
                text(
                    "INSERT INTO orders (status, total_cents) VALUES ('created', :total) "
                    "RETURNING id"
                ),
                {"total": reservation["total_cents"]},
            )
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO order_items (order_id, product_id, quantity, price_cents) "
                "VALUES (:order_id, :product_id, :quantity, :price_cents)"
            ),
            [{"order_id": order_id, **line} for line in reservation["items"]],
        )
    logger.info("order %d created total_cents=%d", order_id, reservation["total_cents"])
    return {"order_id": order_id, "total_cents": reservation["total_cents"]}


@app.get("/orders/{order_id}")
async def get_order(order_id: int) -> dict[str, Any]:
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    text("SELECT id, status, total_cents, created_at FROM orders WHERE id = :id"),
                    {"id": order_id},
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        logger.info("order %d not found", order_id)
        raise HTTPException(status_code=404, detail="order not found")
    logger.info("order %d fetched", order_id)
    return {**row, "created_at": row["created_at"].isoformat()}
