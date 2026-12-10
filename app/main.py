from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import db, redis_client, es_client, close_connections

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_connections()

app = FastAPI(title="(Ne)mesk API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    await db.command("ping")
    redis_ok = await redis_client.ping()
    es_ok = await es_client.ping()
    return {"mongo": True, "redis": redis_ok, "elasticsearch": es_ok}