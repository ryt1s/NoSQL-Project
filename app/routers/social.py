"""Socialinė dalis: sekimas, įrašai, srautas, patiktukai (tik 1 kartą) ir komentarai.

Patiktukai ir komentarai saugomi bendrose kolekcijose (`likes`, `comments`) ir nurodo tikslą per
`target_type` ("workout" | "post") ir `target_id`, todėl veikia tiek treniruotėms, tiek įrašams."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from app.auth import get_current_user_id
from app.db import db
from app.models import CommentCreate, PostCreate
from app.utils import invalidate_followers_stats, invalidate_user_stats, to_oid, ser

router = APIRouter(tags=["Social"])


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


async def _target_or_404(target_type: str, target_id: str) -> None:
    col = db.workouts if target_type == "workout" else db.posts
    if not await col.find_one({"_id": to_oid(target_id)}, {"_id": 1}):
        raise HTTPException(404, "Treniruotė nerasta" if target_type == "workout" else "Įrašas nerastas")


# ---------------- Sekimas ----------------
@router.post("/users/{user_id}/follow", status_code=201)
async def follow(user_id: str, me: str = Depends(get_current_user_id)):
    if user_id == me:
        raise HTTPException(400, "Negali sekti savęs")
    if not await db.users.find_one({"_id": to_oid(user_id)}, {"_id": 1}):
        raise HTTPException(404, "Vartotojas nerastas")
    try:
        await db.follows.insert_one({"follower_id": me, "followed_id": user_id,
                                     "created_at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        raise HTTPException(409, "Jau seki šį vartotoją")
    await invalidate_user_stats(me)
    return {"following": True}


@router.delete("/users/{user_id}/follow")
async def unfollow(user_id: str, me: str = Depends(get_current_user_id)):
    await db.follows.delete_one({"follower_id": me, "followed_id": user_id})
    await invalidate_user_stats(me)
    return {"following": False}


@router.get("/social/me")
async def my_social(me: str = Depends(get_current_user_id)):
    following = [f["followed_id"] async for f in db.follows.find({"follower_id": me})]
    followers = await db.follows.count_documents({"followed_id": me})
    return {"user_id": me, "following": following, "following_count": len(following), "followers_count": followers}


@router.get("/users/popular")
async def popular_users(me: str = Depends(get_current_user_id)):
    rows = [user async for user in db.users.aggregate([
        {"$match": {"_id": {"$ne": to_oid(me)}}},
        {"$lookup": {
            "from": "follows",
            "let": {"target_id": {"$toString": "$_id"}},
            "pipeline": [
                {"$match": {"$expr": {"$eq": ["$followed_id", "$$target_id"]}}},
                {"$count": "total"},
            ],
            "as": "follower_counts",
        }},
        {"$set": {"followers": {"$ifNull": [{"$arrayElemAt": ["$follower_counts.total", 0]}, 0]}}},
        {"$sort": {"followers": -1, "name": 1}},
        {"$limit": 50},
        {"$project": {"name": 1, "followers": 1}},
    ])]
    return [{"id": str(user["_id"]), "name": user["name"], "followers": user["followers"]} for user in rows]


# ---------------- Įrašai ----------------
@router.post("/posts", status_code=201)
async def create_post(body: PostCreate, me: str = Depends(get_current_user_id)):
    """Laisvo teksto įrašas; galima prisegti savo treniruotę."""
    doc = {"user_id": me, "text": body.text, "workout_id": None, "created_at": datetime.now(timezone.utc)}
    if body.workout_id:
        if not await db.workouts.find_one({"_id": to_oid(body.workout_id), "user_id": me}, {"_id": 1}):
            raise HTTPException(404, "Treniruotė nerasta arba ji ne tavo")
        doc["workout_id"] = body.workout_id
    res = await db.posts.insert_one(doc)
    doc["_id"] = res.inserted_id
    return ser(doc)


@router.delete("/posts/{post_id}")
async def delete_post(post_id: str, me: str = Depends(get_current_user_id)):
    res = await db.posts.delete_one({"_id": to_oid(post_id), "user_id": me})
    if not res.deleted_count:
        raise HTTPException(404, "Įrašas nerastas arba jis ne tavo")
    await db.likes.delete_many({"target_id": post_id})
    await db.comments.delete_many({"target_id": post_id})
    return {"deleted": True}


# ---------------- Srautas ----------------
@router.get("/feed")
async def feed(limit: int = 20, me: str = Depends(get_current_user_id)):
    """Mano ir sekamų žmonių įrašai bei treniruotės, naujausi viršuje."""
    limit = min(limit, 50)
    following = [f["followed_id"] async for f in db.follows.find({"follower_id": me})]
    authors = following + [me]

    workouts = [w async for w in db.workouts.find({"user_id": {"$in": authors}}).sort("date", -1).limit(limit)]
    posts = [p async for p in db.posts.find({"user_id": {"$in": authors}}).sort("created_at", -1).limit(limit)]

    attached_ids = [to_oid(p["workout_id"]) for p in posts if p.get("workout_id")]
    attached = {str(w["_id"]): w async for w in db.workouts.find({"_id": {"$in": attached_ids}})}

    target_ids = [str(w["_id"]) for w in workouts] + [str(p["_id"]) for p in posts]

    async def counts(collection):
        rows = db[collection].aggregate([
            {"$match": {"target_id": {"$in": target_ids}}},
            {"$group": {"_id": "$target_id", "n": {"$sum": 1}}},
        ])
        return {r["_id"]: r["n"] async for r in rows}

    likes, comments = await counts("likes"), await counts("comments")
    mine = {l["target_id"] async for l in db.likes.find({"user_id": me, "target_id": {"$in": target_ids}})}
    names = {str(u["_id"]): u["name"] async for u in db.users.find(
        {"_id": {"$in": [to_oid(a) for a in set(authors)]}}, {"name": 1})}

    def summary(w):
        return {"id": str(w["_id"]), "title": w["title"], "duration_min": w.get("duration_min"),
                "exercises": w.get("exercises", [])}

    items = []
    for w in workouts:
        wid = str(w["_id"])
        items.append({"type": "workout", "id": wid, "date": w["date"], "author_id": w["user_id"],
                      "author": names.get(w["user_id"], "?"), "is_mine": w["user_id"] == me,
                      "title": w["title"], "duration_min": w.get("duration_min"), "exercises": w.get("exercises", []),
                      "likes": likes.get(wid, 0), "comments": comments.get(wid, 0), "liked_by_me": wid in mine})
    for p in posts:
        pid = str(p["_id"])
        w = attached.get(p.get("workout_id") or "")
        items.append({"type": "post", "id": pid, "date": p["created_at"], "author_id": p["user_id"],
                      "author": names.get(p["user_id"], "?"), "is_mine": p["user_id"] == me,
                      "text": p["text"], "workout": summary(w) if w else None,
                      "likes": likes.get(pid, 0), "comments": comments.get(pid, 0), "liked_by_me": pid in mine})
    items.sort(key=lambda x: _naive(x["date"]), reverse=True)
    return items[:limit]


# ---------------- Patiktukai ir komentarai (treniruotėms ir įrašams) ----------------
async def _like(target_type: str, target_id: str, me: str):
    """Unikalus indeksas (user_id, target_id) garantuoja, kad palaikinti galima tik 1 kartą."""
    await _target_or_404(target_type, target_id)
    try:
        await db.likes.insert_one({"user_id": me, "target_type": target_type, "target_id": target_id,
                                   "created_at": datetime.now(timezone.utc)})
    except DuplicateKeyError:
        raise HTTPException(409, "Jau palaikinai")
    if target_type == "workout":
        workout = await db.workouts.find_one({"_id": to_oid(target_id)}, {"user_id": 1})
        if workout:
            await invalidate_followers_stats(workout["user_id"])
    return {"liked": True, "likes": await db.likes.count_documents({"target_id": target_id})}


async def _unlike(target_type: str, target_id: str, me: str):
    result = await db.likes.delete_one({"user_id": me, "target_id": target_id})
    if result.deleted_count and target_type == "workout":
        workout = await db.workouts.find_one({"_id": to_oid(target_id)}, {"user_id": 1})
        if workout:
            await invalidate_followers_stats(workout["user_id"])
    return {"liked": False, "likes": await db.likes.count_documents({"target_id": target_id})}


async def _comment(target_type: str, target_id: str, body: CommentCreate, me: str):
    await _target_or_404(target_type, target_id)
    user = await db.users.find_one({"_id": to_oid(me)}, {"name": 1})
    doc = {"target_type": target_type, "target_id": target_id, "user_id": me,
           "user_name": user["name"] if user else "?", "text": body.text, "created_at": datetime.now(timezone.utc)}
    res = await db.comments.insert_one(doc)
    doc["_id"] = res.inserted_id
    return ser(doc)


async def _comments(target_id: str):
    return [ser(c) async for c in db.comments.find({"target_id": target_id}).sort("created_at", 1)]


@router.post("/workouts/{target_id}/like", status_code=201)
async def like_workout(target_id: str, me: str = Depends(get_current_user_id)):
    return await _like("workout", target_id, me)


@router.delete("/workouts/{target_id}/like")
async def unlike_workout(target_id: str, me: str = Depends(get_current_user_id)):
    return await _unlike("workout", target_id, me)


@router.post("/workouts/{target_id}/comments", status_code=201)
async def comment_workout(target_id: str, body: CommentCreate, me: str = Depends(get_current_user_id)):
    return await _comment("workout", target_id, body, me)


@router.get("/workouts/{target_id}/comments")
async def list_workout_comments(target_id: str, _: str = Depends(get_current_user_id)):
    return await _comments(target_id)


@router.post("/posts/{target_id}/like", status_code=201)
async def like_post(target_id: str, me: str = Depends(get_current_user_id)):
    return await _like("post", target_id, me)


@router.delete("/posts/{target_id}/like")
async def unlike_post(target_id: str, me: str = Depends(get_current_user_id)):
    return await _unlike("post", target_id, me)


@router.post("/posts/{target_id}/comments", status_code=201)
async def comment_post(target_id: str, body: CommentCreate, me: str = Depends(get_current_user_id)):
    return await _comment("post", target_id, body, me)


@router.get("/posts/{target_id}/comments")
async def list_post_comments(target_id: str, _: str = Depends(get_current_user_id)):
    return await _comments(target_id)
