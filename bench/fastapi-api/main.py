"""FastAPI implementation: Uvicorn (uvloop + httptools), orjson, asyncpg pool."""
import os
import random
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

SEED_ROWS = 100_000
PAYLOAD_SIZE = 100    # items in the /payload response (~25 KB)
PRIME_LIMIT = 10_000  # /cpu counts primes below this number
DESCRIPTION = (
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod "
    "tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam."
)

# Each Uvicorn worker is its own process with its own pool.
# 2 workers x 10 connections = 20, the same total as the Go and Spring APIs.
POOL_SIZE = int(os.getenv("POOL_SIZE", "10"))
pool: asyncpg.Pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = await asyncpg.create_pool(
        os.environ["DATABASE_URL"], min_size=POOL_SIZE, max_size=POOL_SIZE
    )
    yield
    await pool.close()


app = FastAPI(lifespan=lifespan, default_response_class=ORJSONResponse)

# Handlers return ORJSONResponse directly, which skips FastAPI's
# jsonable_encoder pass. That is the recommended setup for raw speed.


@app.get("/json")
async def json_endpoint():
    return ORJSONResponse({"message": "hello"})


@app.get("/payload")
async def payload():
    items = [
        {
            "id": i,
            "name": f"item-{i}",
            "description": DESCRIPTION,
            "price": i * 1.5,
            "tags": ["alpha", "beta", "gamma"],
            "in_stock": i % 2 == 0,
        }
        for i in range(PAYLOAD_SIZE)
    ]
    return ORJSONResponse(items)


def count_primes(limit: int) -> int:
    count = 0
    for n in range(2, limit):
        d = 2
        prime = True
        while d * d <= n:
            if n % d == 0:
                prime = False
                break
            d += 1
        if prime:
            count += 1
    return count


@app.get("/cpu")
def cpu():
    # Plain `def`: FastAPI runs it in a thread pool so the event loop is not blocked.
    # The GIL still allows only one thread per worker to run Python code at a time.
    return ORJSONResponse({"primes": count_primes(PRIME_LIMIT)})


@app.get("/db/read")
async def db_read():
    row = await pool.fetchrow(
        "SELECT id, name, payload, created_at FROM items WHERE id = $1",
        random.randint(1, SEED_ROWS),
    )
    return ORJSONResponse(dict(row))


@app.post("/db/write")
async def db_write():
    new_id = await pool.fetchval(
        "INSERT INTO items (name, payload) VALUES ($1, $2) RETURNING id",
        f"new-{random.randint(0, 999_999)}",
        DESCRIPTION,
    )
    return ORJSONResponse({"id": new_id})
