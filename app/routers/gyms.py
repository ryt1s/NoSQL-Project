"""Sporto klubai ir grupinės treniruotės. Vietų limitą saugo Redis atominis skaitiklis (DECR)."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app.auth import get_current_user_id
from app.db import db, es_client, redis_client
from app.models import ClassCreate, GymCreate
from app.utils import to_oid, ser, utcnow_naive

router = APIRouter(tags=["Gyms & Classes"])


def free_key(class_id) -> str:
    return f"class:{class_id}:free"


async def clear_gym_stats():
    await redis_client.delete("stats:global:popular-gyms", "stats:global:popular-classes")


@router.post("/gyms", status_code=201)
async def create_gym(gym: GymCreate, me: str = Depends(get_current_user_id)):
    doc = gym.model_dump()
    doc["owner_id"] = me
    res = await db.gyms.insert_one(doc)
    gid = str(res.inserted_id)
    await es_client.index(index="gyms", id=gid, document={
        "name": gym.name, "city": gym.city, "address": gym.address, "equipment": gym.equipment})
    return {"id": gid, **gym.model_dump()}


@router.get("/gyms")
async def list_gyms(city: Optional[str] = None, me: str = Depends(get_current_user_id)):
    q = {"city": city} if city else {}
    my_gym = (await db.users.find_one({"_id": to_oid(me)}, {"gym_id": 1}) or {}).get("gym_id")
    out = []
    async for g in db.gyms.find(q).limit(100):
        g = ser(g)
        g["members"] = await db.users.count_documents({"gym_id": g["id"]})
        g["is_mine"] = g["id"] == my_gym
        g["is_owner"] = g["owner_id"] == me
        out.append(g)
    return out


@router.post("/gyms/{gym_id}/join")
async def join_gym(gym_id: str, me: str = Depends(get_current_user_id)):
    if not await db.gyms.find_one({"_id": to_oid(gym_id)}, {"_id": 1}):
        raise HTTPException(404, "Klubas nerastas")
    await db.users.update_one({"_id": to_oid(me)}, {"$set": {"gym_id": gym_id}})
    await clear_gym_stats()
    return {"gym_id": gym_id}


@router.post("/gyms/{gym_id}/classes", status_code=201)
async def create_class(gym_id: str, body: ClassCreate, me: str = Depends(get_current_user_id)):
    gym = await db.gyms.find_one({"_id": to_oid(gym_id)})
    if not gym:
        raise HTTPException(404, "Klubas nerastas")
    if gym["owner_id"] != me:
        raise HTTPException(403, "Grupines treniruotes gali skelbti tik klubo savininkas")
    doc = body.model_dump()
    doc.update({"gym_id": gym_id, "gym_name": gym["name"]})
    res = await db.classes.insert_one(doc)
    await redis_client.set(free_key(res.inserted_id), body.capacity)
    return {"id": str(res.inserted_id), **body.model_dump(), "gym_name": gym["name"]}


@router.get("/classes")
async def list_classes(gym_id: Optional[str] = None, me: str = Depends(get_current_user_id)):
    q: dict = {"starts_at": {"$gte": datetime.now(timezone.utc)}}
    if gym_id:
        q["gym_id"] = gym_id
    mine = {s["class_id"] async for s in db.class_signups.find({"user_id": me})}
    out = []
    async for c in db.classes.find(q).sort("starts_at", 1).limit(100):
        free = await redis_client.get(free_key(c["_id"]))
        c = ser(c)
        c["free_spots"] = int(free) if free is not None else c["capacity"]
        c["signed_up"] = c["id"] in mine
        out.append(c)
    return out


@router.post("/classes/{class_id}/signup", status_code=201)
async def signup(class_id: str, me: str = Depends(get_current_user_id)):
    """Redis DECR yra atominis: du vartotojai vienu metu negali paimti paskutinės vietos."""
    cls = await db.classes.find_one({"_id": to_oid(class_id)})
    if not cls:
        raise HTTPException(404, "Grupinė treniruotė nerasta")
    if cls["starts_at"] < utcnow_naive():
        raise HTTPException(400, "Treniruotė jau prasidėjo")
    key = free_key(class_id)
    if not await redis_client.exists(key):  # pvz. po Redis perkrovimo - atstatom iš Mongo
        taken = await db.class_signups.count_documents({"class_id": class_id})
        await redis_client.set(key, max(cls["capacity"] - taken, 0), nx=True)
    if await redis_client.decr(key) < 0:
        await redis_client.incr(key)
        raise HTTPException(409, "Laisvų vietų nebėra")
    try:
        await db.class_signups.insert_one({"class_id": class_id, "gym_id": cls["gym_id"], "user_id": me,
                                           "created_at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        await redis_client.incr(key)
        raise HTTPException(409, "Jau esi užsiregistravęs")
    await clear_gym_stats()
    return {"signed_up": True, "free_spots": int(await redis_client.get(key))}


@router.delete("/classes/{class_id}/signup")
async def cancel_signup(class_id: str, me: str = Depends(get_current_user_id)):
    res = await db.class_signups.delete_one({"class_id": class_id, "user_id": me})
    if not res.deleted_count:
        raise HTTPException(404, "Registracijos nėra")
    key = free_key(class_id)
    if await redis_client.exists(key):
        await redis_client.incr(key)
    await clear_gym_stats()
    return {"signed_up": False}
