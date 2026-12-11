"""Elasticsearch paieška: sporto klubai ir vartotojai (pratimai ir maistas yra main.py)."""
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.auth import get_current_user_id
from app.db import es_client

router = APIRouter(prefix="/search", tags=["Search (ES)"])


@router.get("/gyms")
async def search_gyms(
    q: Optional[str] = None,
    city: Optional[str] = None,
    equipment: Optional[str] = None,
    _: str = Depends(get_current_user_id),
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
    return [{"id": h["_id"], **h["_source"]} for h in res["hits"]["hits"]]


@router.get("/users")
async def search_users(q: str = Query(..., min_length=1), me: str = Depends(get_current_user_id)):
    res = await es_client.search(index="users", size=20, query={"bool": {"should": [
        {"match_phrase_prefix": {"name": q}},
        {"match": {"name": {"query": q, "fuzziness": "AUTO"}}},
    ], "minimum_should_match": 1}})
    return [{"id": h["_id"], **h["_source"]} for h in res["hits"]["hits"] if h["_id"] != me]
