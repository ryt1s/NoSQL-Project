"""Elasticsearch paieška: sporto klubai ir vartotojai (pratimai ir maistas yra main.py)."""
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends

from app.auth import get_current_user_id
from app.db import db, es_client, redis_client
from app.utils import to_oid

router = APIRouter(prefix="/search", tags=["Search (ES)"])


@router.get("/gyms")
async def search_gyms(
    q: Optional[str] = None,
    city: Optional[str] = None,
    equipment: Optional[str] = None,
    me: str = Depends(get_current_user_id),
):
    must = ([{"bool": {"should": [
        {"match_phrase_prefix": {"name": q}},
        {"match": {"name": {"query": q, "fuzziness": "AUTO"}}},
        {"match": {"address": q}},
    ], "minimum_should_match": 1}}] if q else [{"match_all": {}}])
    filters = []
    if city:
        filters.append({"term": {"city.keyword": city}})
    if equipment:
        filters.append({"term": {"equipment.keyword": equipment}})
    res = await es_client.search(index="gyms", query={"bool": {"must": must, "filter": filters}}, size=20)
    hits = res["hits"]["hits"]
    gym_ids = [hit["_id"] for hit in hits]
    followed_ids = {
        follow["gym_id"] async for follow in db.gym_follows.find(
            {"user_id": me, "gym_id": {"$in": gym_ids}}, {"gym_id": 1})
    }
    return [
        {"id": hit["_id"], **hit["_source"], "is_followed": hit["_id"] in followed_ids}
        for hit in hits
    ]


@router.get("/users")
async def search_users(q: Optional[str] = None, me: str = Depends(get_current_user_id)):
    query = {"match_all": {}}
    if q:
        query = {"bool": {"should": [
            {"match_phrase_prefix": {"name": q}},
            {"match": {"name": {"query": q, "fuzziness": "AUTO"}}},
        ], "minimum_should_match": 1}}
    res = await es_client.search(index="users", size=100, query=query)
    return [{"id": h["_id"], **h["_source"]} for h in res["hits"]["hits"] if h["_id"] != me]


@router.get("/classes")
async def search_classes(
    q: Optional[str] = None,
    city: Optional[str] = None,
    gym_name: Optional[str] = None,
    me: str = Depends(get_current_user_id),
):
    query: dict = {"starts_at": {"$gte": datetime.now(timezone.utc)}}
    if q and q.strip():
        pattern = re.escape(q.strip())
        query["$or"] = [
            {"title": {"$regex": pattern, "$options": "i"}},
            {"trainer": {"$regex": pattern, "$options": "i"}},
            {"gym_name": {"$regex": pattern, "$options": "i"}},
        ]
    if gym_name and gym_name.strip():
        query["gym_name"] = {"$regex": re.escape(gym_name.strip()), "$options": "i"}
    if city and city.strip():
        matching_gyms = [
            str(gym["_id"]) async for gym in db.gyms.find(
                {"city": {"$regex": re.escape(city.strip()), "$options": "i"}}, {"_id": 1})
        ]
        if not matching_gyms:
            return []
        query["gym_id"] = {"$in": matching_gyms}

    classes = [item async for item in db.classes.find(query).sort("starts_at", 1).limit(100)]
    if not classes:
        return []

    class_ids = [str(item["_id"]) for item in classes]
    gym_ids = {item["gym_id"] for item in classes}
    followed_ids = {
        follow["gym_id"] async for follow in db.gym_follows.find(
            {"user_id": me, "gym_id": {"$in": list(gym_ids)}}, {"gym_id": 1})
    }
    mine = {
        signup["class_id"] async for signup in db.class_signups.find(
            {"user_id": me, "class_id": {"$in": class_ids}}, {"class_id": 1})
    }
    signup_counts = {
        row["_id"]: row["count"] async for row in db.class_signups.aggregate([
            {"$match": {"class_id": {"$in": class_ids}}},
            {"$group": {"_id": "$class_id", "count": {"$sum": 1}}},
        ])
    }
    gyms = {
        str(gym["_id"]): gym async for gym in db.gyms.find(
            {"_id": {"$in": [to_oid(gym_id) for gym_id in gym_ids]}}, {"city": 1, "address": 1})
    }

    out = []
    for item in classes:
        class_id = str(item["_id"])
        gym_id = item["gym_id"]
        capacity = item["capacity"]
        free = await redis_client.get(f"class:{class_id}:free")
        free_spots = int(free) if free is not None else max(capacity - signup_counts.get(class_id, 0), 0)
        gym = gyms.get(gym_id, {})
        out.append({
            "id": class_id,
            "gym_id": gym_id,
            "gym_name": item["gym_name"],
            "title": item["title"],
            "starts_at": item["starts_at"],
            "capacity": capacity,
            "trainer": item.get("trainer", ""),
            "city": gym.get("city", ""),
            "address": gym.get("address", ""),
            "free_spots": free_spots,
            "is_followed": gym_id in followed_ids,
            "signed_up": class_id in mine,
        })
    return out
