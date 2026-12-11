import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional
from bson import ObjectId
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from app.db import db, redis_client, es_client, close_connections, init_indexes
from app.models import (
    UserCreate, Exercise, WorkoutCreate,
    FoodItem, MealLogCreate, WeightLogCreate, GoalCreate
)
from app.auth import (
    hash_password, verify_password, create_session,
    get_current_user_id, delete_session, security
)

from app.routers import social, gyms, stats, search as search_router
from app.utils import invalidate_followers_stats, invalidate_user_stats

def to_oid(id_str: str) -> ObjectId:
    if not ObjectId.is_valid(id_str):
        raise HTTPException(400, "Netinkamas ID formatas")
    return ObjectId(id_str)

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_indexes()

    await db.meal_logs.create_index([
        ("user_id", 1),
        ("date", -1)
    ])

    await db.weight_logs.create_index([
        ("user_id", 1),
        ("date", 1)
    ])

    await db.goals.create_index([
        ("user_id", 1),
        ("goal_type", 1)
    ])

    yield

    await close_connections()

app = FastAPI(title="(Ne)mesk API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(social.router)
app.include_router(gyms.router)
app.include_router(stats.router)
app.include_router(search_router.router)

def serialize(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc

async def invalidate_analytics(user_id: str):
    await redis_client.delete(f"analytics:{user_id}")
    await invalidate_user_stats(user_id)

class LoginData(BaseModel):
    email: str
    password: str

# --- HEALTH ---
@app.get("/health", tags=["System"])
async def health_check():
    await db.command("ping")
    return {"mongo": True, "redis": await redis_client.ping(), "elasticsearch": await es_client.ping()}

# --- AUTH (MongoDB + Redis sesijos) ---
@app.post("/auth/register", tags=["Auth"])
async def register(user: UserCreate):
    if await db.users.find_one({"email": user.email}):
        raise HTTPException(400, "El. paštas jau užimtas")
    doc = {"name": user.full_name, "email": user.email}
    doc["role"] = "user"
    doc["password_hash"] = hash_password(user.password)
    doc["created_at"] = datetime.now(timezone.utc)
    res = await db.users.insert_one(doc)
    await es_client.index(
    index="users",
    id=str(res.inserted_id),
    document={"name": user.full_name}
    )
    token = await create_session(str(res.inserted_id))
    return {"token": token, "user_id": str(res.inserted_id)}

@app.post("/auth/login", tags=["Auth"])
async def login(data: LoginData):
    email = data.email.strip().lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(401, "Neteisingas el. paštas arba slaptažodis")
    token = await create_session(str(user["_id"]))
    return {"token": token, "name": user["name"], "user_id": str(user["_id"])}

@app.post("/auth/logout", tags=["Auth"])
async def logout(creds: HTTPAuthorizationCredentials = Depends(security)):
    await delete_session(creds.credentials)
    return {"message": "Atsijungta"}

@app.get("/auth/me", tags=["Auth"])
async def me(user_id: str = Depends(get_current_user_id)):
    user = await db.users.find_one(
        {"_id": to_oid(user_id)},
        {"password_hash": 0}
    )

    if not user:
        raise HTTPException(404, "Vartotojas nerastas")

    return serialize(user)

# --- PRATIMAI IR MAISTAS (MongoDB + ES indeksavimas) ---
@app.post("/exercises", tags=["Exercises & Food"])
async def create_exercise(ex: Exercise, _: str = Depends(get_current_user_id)):
    doc = ex.model_dump()
    res = await db.exercises.insert_one(doc)
    ex_id = str(res.inserted_id)
    await es_client.index(index="exercises", id=ex_id, document=ex.model_dump())
    return {"id": ex_id, **ex.model_dump()}

@app.post("/food-items", tags=["Exercises & Food"])
async def create_food(food: FoodItem, _: str = Depends(get_current_user_id)):
    doc = food.model_dump()
    res = await db.food_items.insert_one(doc)
    f_id = str(res.inserted_id)
    await es_client.index(index="food_items", id=f_id, document=food.model_dump())
    return {"id": f_id, **food.model_dump()}

@app.get("/search/exercises", tags=["Search (ES)"])
async def search_exercises(
    q: Optional[str] = None,
    category: str = Query(None),
    muscle_group: str = Query(None)
):
    filters = []

    if category:
        filters.append({"term": {"category.keyword": category}})

    if muscle_group:
        filters.append({"term": {"muscle_group.keyword": muscle_group}})

    must = ([{
        "bool": {
            "should": [
                {"match_phrase_prefix": {"name": q}},
                {"match": {"name": {"query": q, "fuzziness": "AUTO"}}}
            ],
            "minimum_should_match": 1
        }
    }] if q else [{"match_all": {}}])

    res = await es_client.search(
        index="exercises",
        size=20,
        query={
            "bool": {
                "must": must,
                "filter": filters
            }
        }
    )

    return [
        {"id": hit["_id"], **hit["_source"]}
        for hit in res["hits"]["hits"]
    ]


@app.get("/exercises", tags=["Exercises"])
async def list_exercises(
    category: str = Query(None),
    muscle_group: str = Query(None)
):
    filters = {}

    if category:
        filters["category"] = category

    if muscle_group:
        filters["muscle_group"] = muscle_group

    docs = await db.exercises.find(filters).to_list(100)

    return [
        {"id": str(d["_id"]), **{k: v for k, v in d.items() if k != "_id"}}
        for d in docs
    ]

@app.get("/food-items", tags=["Food"])
async def list_food_items():
    docs = await db.food_items.find().to_list(100)
    return [{"id": str(d["_id"]), **{k: v for k, v in d.items() if k != "_id"}} for d in docs]

@app.get("/search/food", tags=["Search (ES)"])
async def search_food(q: str = Query(..., min_length=1)):
    res = await es_client.search(
        index="food_items",
        query={
            "bool": {
                "should": [
                    {"match_phrase_prefix": {"name": q}},
                    {"match": {"name": {"query": q, "fuzziness": "AUTO"}}}
                ]
            }
        }
    )
    return [{"id": hit["_id"], **hit["_source"]} for hit in res["hits"]["hits"]]



# --- TRENIRUOTĖS (CRUD) ---
@app.post("/workouts", tags=["Workouts"])
async def add_workout(w: WorkoutCreate, user_id: str = Depends(get_current_user_id)):
    for ex in w.exercises:
        db_ex = await db.exercises.find_one({"_id": to_oid(ex.exercise_id)})
        if not db_ex:
            raise HTTPException(404, f"Pratimas nerastas: {ex.exercise_id}")
        ex.exercise_name = db_ex["name"]  # automatiškai paima tikrą pavadinimą
        ex.muscle_group = db_ex.get("muscle_group")

    doc = {**w.model_dump(), "user_id": user_id}
    res = await db.workouts.insert_one(doc)
    await invalidate_analytics(user_id)
    await invalidate_followers_stats(user_id)
    return {"id": str(res.inserted_id), **w.model_dump()}

@app.get("/workouts", tags=["Workouts"])
async def get_workouts(user_id: str = Depends(get_current_user_id)):
    cursor = db.workouts.find({"user_id": user_id}).sort("date", -1)
    return [serialize(d) async for d in cursor]

@app.delete("/workouts/{workout_id}", tags=["Workouts"])
async def delete_workout(workout_id: str, user_id: str = Depends(get_current_user_id)):
    res = await db.workouts.delete_one({
        "_id": to_oid(workout_id),
        "user_id": user_id
    })

    if not res.deleted_count:
        raise HTTPException(404, "Treniruotė nerasta")

    await db.likes.delete_many({"target_id": workout_id})
    await db.comments.delete_many({"target_id": workout_id})

    await invalidate_analytics(user_id)
    await invalidate_followers_stats(user_id)

    return {"deleted": True}

# --- MITYBA (CRUD) ---
@app.post("/meals", tags=["Meals"])
async def add_meal(m: MealLogCreate, user_id: str = Depends(get_current_user_id)):
    db_food = await db.food_items.find_one({"_id": to_oid(m.food_id)})
    if not db_food:
        raise HTTPException(404, f"Maisto produktas nerastas: {m.food_id}")
    m.food_name = db_food["name"]

    doc = {**m.model_dump(), "user_id": user_id}
    res = await db.meal_logs.insert_one(doc)
    await invalidate_analytics(user_id)
    return {"id": str(res.inserted_id), **m.model_dump()}

@app.get("/meals", tags=["Meals"])
async def get_meals(user_id: str = Depends(get_current_user_id)):
    cursor = db.meal_logs.find({"user_id": user_id}).sort("date", -1)
    return [serialize(d) async for d in cursor]

@app.delete("/meals/{meal_id}", tags=["Meals"])
async def delete_meal(meal_id: str, user_id: str = Depends(get_current_user_id)):
    res = await db.meal_logs.delete_one({"_id": to_oid(meal_id), "user_id": user_id})
    if not res.deleted_count:
        raise HTTPException(404, "Įrašas nerastas")
    await invalidate_analytics(user_id)
    return {"deleted": True}

# --- SVORIS IR TIKSLAI (CRUD) ---
@app.post("/weights", tags=["Weight & Goals"])
async def add_weight(w: WeightLogCreate, user_id: str = Depends(get_current_user_id)):
    doc = {**w.model_dump(), "user_id": user_id}
    res = await db.weight_logs.insert_one(doc)
    await invalidate_analytics(user_id)
    return {"id": str(res.inserted_id), **w.model_dump()}

@app.get("/weights", tags=["Weight & Goals"])
async def get_weights(user_id: str = Depends(get_current_user_id)):
    cursor = db.weight_logs.find({"user_id": user_id}).sort("date", 1)
    return [serialize(d) async for d in cursor]

@app.post("/goals", tags=["Goals"])
async def add_goal(g: GoalCreate, user_id: str = Depends(get_current_user_id)):
    doc = {**g.model_dump(), "user_id": user_id}

    if g.goal_type in ("workouts_per_week", "daily_calories"):
        doc["deadline"] = None
        await db.goals.delete_many({"user_id": user_id, "goal_type": g.goal_type})
    elif g.deadline:
        day_start = g.deadline.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = g.deadline.replace(hour=23, minute=59, second=59, microsecond=999999)
        exists = await db.goals.find_one({
            "user_id": user_id,
            "goal_type": g.goal_type,
            "deadline": {"$gte": day_start, "$lte": day_end}
        })
        if exists:
            raise HTTPException(400, "Svorio tikslas šiai datai jau egzistuoja")

    res = await db.goals.insert_one(doc)
    return {"id": str(res.inserted_id), **{k: v for k, v in doc.items() if k not in ("_id", "user_id")}}

@app.get("/goals", tags=["Weight & Goals"])
async def get_goals(user_id: str = Depends(get_current_user_id)):
    cursor = db.goals.find({"user_id": user_id})
    return [serialize(d) async for d in cursor]

# --- ANALITIKA (Redis Cache) ---
@app.get("/analytics/summary", tags=["Analytics (Redis Cache)"])
async def get_analytics(user_id: str = Depends(get_current_user_id)):
    cache_key = f"analytics:{user_id}"
    cached = await redis_client.get(cache_key)
    if cached:
        return {"source": "redis_cache", "data": json.loads(cached)}

    week_ago = datetime.now(timezone.utc) - timedelta(days=7)

    # 1. Treniruočių agregacija (7 d.)
    workouts = [w async for w in db.workouts.find({"user_id": user_id, "date": {"$gte": week_ago}})]
    total_workouts = len(workouts)
    total_minutes = sum(w.get("duration_min", 0) for w in workouts)
    total_volume_kg = sum(
        s["reps"] * s["weight_kg"]
        for w in workouts for ex in w.get("exercises", []) for s in ex.get("sets", [])
    )

    # 2. Kalorijos (7 d.)
    meals = [m async for m in db.meal_logs.find({"user_id": user_id, "date": {"$gte": week_ago}})]
    total_calories = sum(m.get("calories", 0) for m in meals)

    # 3. Svorio pokytis
    weights = [w async for w in db.weight_logs.find({"user_id": user_id}).sort("date", 1)]
    weight_change = round(weights[-1]["weight_kg"] - weights[0]["weight_kg"], 2) if len(weights) >= 2 else 0.0

    result = {
        "period_days": 7,
        "workouts_count": total_workouts,
        "total_workout_minutes": total_minutes,
        "total_volume_kg": total_volume_kg,
        "total_calories_7d": round(total_calories, 1),
        "latest_weight_kg": weights[-1]["weight_kg"] if weights else None,
        "weight_change_kg": weight_change,
    }

    await redis_client.setex(cache_key, 120, json.dumps(result))  # Cache 2 min.
    return {"source": "mongodb", "data": result}