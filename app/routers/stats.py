"""Analitika: Mongo aggregation pipeline + Redis kešas.
Asmeninės statistikos kešas (stats:<user_id>:*) invaliduojamas kuriant/trinant treniruotes."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from app.auth import get_current_user_id
from app.db import db
from app.utils import cached, to_oid

router = APIRouter(prefix="/stats", tags=["Stats (Redis Cache)"])

PER_WORKOUT_VOLUME = [
    {"$unwind": {"path": "$exercises", "preserveNullAndEmptyArrays": True}},
    {"$unwind": {"path": "$exercises.sets", "preserveNullAndEmptyArrays": True}},
]


@router.get("/weekly")
async def weekly(weeks: int = 8, me: str = Depends(get_current_user_id)):
    """Mano treniruotės ir pakeltas svoris per savaitę."""
    async def compute():
        since = datetime.now(timezone.utc) - timedelta(weeks=weeks)
        rows = db.workouts.aggregate([
            {"$match": {"user_id": me, "date": {"$gte": since}}},
            *PER_WORKOUT_VOLUME,
            {"$group": {
                "_id": {"w": "$_id", "week": {"$dateToString": {"format": "%G-W%V", "date": "$date"}},
                        "min": "$duration_min"},
                "volume": {"$sum": {"$multiply": ["$exercises.sets.reps", "$exercises.sets.weight_kg"]}}}},
            {"$group": {"_id": "$_id.week", "workouts": {"$sum": 1}, "minutes": {"$sum": "$_id.min"},
                        "volume_kg": {"$sum": "$volume"}}},
            {"$sort": {"_id": -1}},
        ])
        return [{"week": r["_id"], "workouts": r["workouts"], "minutes": r["minutes"],
                 "volume_kg": round(r["volume_kg"], 1)} async for r in rows]

    return await cached(f"stats:{me}:weekly:{weeks}", 300, compute)


@router.get("/muscles")
async def muscles(me: str = Depends(get_current_user_id)):
    """Dažniausiai treniruojamos raumenų grupės (pagal serijų skaičių)."""
    async def compute():
        rows = db.workouts.aggregate([
            {"$match": {"user_id": me}},
            {"$unwind": "$exercises"},
            {"$group": {"_id": {"$ifNull": ["$exercises.muscle_group", "Nežinoma"]},
                        "sets": {"$sum": {"$size": "$exercises.sets"}}}},
            {"$sort": {"sets": -1}},
        ])
        return [{"muscle_group": r["_id"], "sets": r["sets"]} async for r in rows]

    return await cached(f"stats:{me}:muscles", 300, compute)


@router.get("/popular-gyms")
async def popular_gyms(_: str = Depends(get_current_user_id)):
    async def compute():
        rows = [r async for r in db.users.aggregate([
            {"$match": {"gym_id": {"$ne": None}}},
            {"$group": {"_id": "$gym_id", "members": {"$sum": 1}}},
            {"$sort": {"members": -1}}, {"$limit": 10},
        ])]
        gyms = {str(g["_id"]): g async for g in db.gyms.find({"_id": {"$in": [to_oid(r["_id"]) for r in rows]}})}
        gyms = {str(k): v for k, v in gyms.items()}
        return [{"gym": gyms[r["_id"]]["name"], "city": gyms[r["_id"]]["city"], "members": r["members"]}
                for r in rows if r["_id"] in gyms]

    return await cached("stats:global:popular-gyms", 120, compute)


@router.get("/popular-classes")
async def popular_classes(_: str = Depends(get_current_user_id)):
    async def compute():
        rows = [r async for r in db.class_signups.aggregate([
            {"$group": {"_id": "$class_id", "signups": {"$sum": 1}}},
            {"$sort": {"signups": -1}}, {"$limit": 10},
        ])]
        classes = {str(c["_id"]): c async for c in db.classes.find({"_id": {"$in": [to_oid(r["_id"]) for r in rows]}})}
        return [{"class": classes[r["_id"]]["title"], "gym": classes[r["_id"]]["gym_name"], "signups": r["signups"]}
                for r in rows if r["_id"] in classes]

    return await cached("stats:global:popular-classes", 120, compute)


@router.get("/active-users")
async def active_users(days: int = 30, me: str = Depends(get_current_user_id)):
    """Aktyviausi mano sekami vartotojai pagal treniruočių skaičių."""
    async def compute():
        followed_ids = [f["followed_id"] async for f in db.follows.find({"follower_id": me})]
        if not followed_ids:
            return []

        since = datetime.now(timezone.utc) - timedelta(days=days)
        rows = [r async for r in db.workouts.aggregate([
            {"$match": {"user_id": {"$in": followed_ids}, "date": {"$gte": since}}},
            {"$group": {"_id": "$user_id", "workouts": {"$sum": 1}, "minutes": {"$sum": "$duration_min"}}},
            {"$sort": {"workouts": -1}}, {"$limit": 10},
        ])]
        users = {str(u["_id"]): u["name"] async for u in db.users.find(
            {"_id": {"$in": [to_oid(r["_id"]) for r in rows]}}, {"name": 1})}
        return [{"user": users.get(r["_id"], "?"), "workouts": r["workouts"], "minutes": r["minutes"]} for r in rows]

    return await cached(f"stats:{me}:active-users:{days}", 120, compute)


@router.get("/top-workouts")
async def top_workouts(me: str = Depends(get_current_user_id)):
    """Daugiausia patiktukų surinkusios sekamų vartotojų treniruotės."""
    async def compute():
        followed_ids = [f["followed_id"] async for f in db.follows.find({"follower_id": me})]
        if not followed_ids:
            return []

        rows = [w async for w in db.workouts.aggregate([
            {"$match": {"user_id": {"$in": followed_ids}}},
            {"$lookup": {
                "from": "likes",
                "let": {"workout_id": {"$toString": "$_id"}},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [
                        {"$eq": ["$target_type", "workout"]},
                        {"$eq": ["$target_id", "$$workout_id"]},
                    ]}}},
                    {"$count": "count"},
                ],
                "as": "like_counts",
            }},
            {"$set": {"likes": {"$ifNull": [{"$arrayElemAt": ["$like_counts.count", 0]}, 0]}}},
            {"$match": {"likes": {"$gt": 0}}},
            {"$sort": {"likes": -1, "date": -1}},
            {"$limit": 5},
            {"$project": {"title": 1, "user_id": 1, "likes": 1}},
        ])]
        workouts = {str(w["_id"]): w for w in rows}
        authors = {str(u["_id"]): u["name"] async for u in db.users.find(
            {"_id": {"$in": [to_oid(w["user_id"]) for w in workouts.values()]}}, {"name": 1})}
        return [{"title": w["title"], "author": authors.get(w["user_id"], "?"), "likes": w["likes"]}
                for w in rows]

    return await cached(f"stats:{me}:top-workouts", 120, compute)
