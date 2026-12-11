import json
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.db import db, redis_client


def to_oid(id_str: str) -> ObjectId:
    if not ObjectId.is_valid(id_str):
        raise HTTPException(400, "Netinkamas ID formatas")
    return ObjectId(id_str)


def ser(doc: dict) -> dict:
    """Mongo dokumentas -> JSON (ObjectId -> str, _id -> id)."""
    out = dict(doc)
    if "_id" in out:
        out["id"] = str(out.pop("_id"))
    return out


def utcnow_naive() -> datetime:
    """Mongo (be tz_aware) grąžina naive UTC datas, todėl lyginimui naudojam naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def cached(key: str, ttl: int, compute):
    """Redis kešas: pirmas kreipimasis skaičiuoja Mongo, vėlesni - iš Redis."""
    hit = await redis_client.get(key)
    if hit:
        return {"source": "redis_cache", "data": json.loads(hit)}
    data = await compute()
    await redis_client.setex(key, ttl, json.dumps(data, default=str))
    return {"source": "mongodb", "data": data}


async def invalidate_user_stats(user_id: str):
    async for key in redis_client.scan_iter(f"stats:{user_id}:*"):
        await redis_client.delete(key)
    await redis_client.delete("stats:global:top-workouts", "stats:global:active-users")


async def invalidate_followers_stats(user_id: str):
    follower_ids = [f["follower_id"] async for f in db.follows.find({"followed_id": user_id})]
    keys = [f"stats:{follower_id}:top-workouts" for follower_id in follower_ids]
    for follower_id in follower_ids:
        keys.extend([key async for key in redis_client.scan_iter(f"stats:{follower_id}:active-users:*")])
    if keys:
        await redis_client.delete(*keys)
