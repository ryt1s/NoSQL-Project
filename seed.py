import asyncio
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from app.db import db, es_client, close_connections

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

async def seed():
    # Išvalom senus duomenis
    for col in ["users", "exercises", "workouts", "food_items", "meal_logs", "weight_logs", "goals"]:
        await db[col].delete_many({})
    for idx in ["exercises", "food_items"]:
        if await es_client.indices.exists(index=idx):
            await es_client.indices.delete(index=idx)

    # 1. Vartotojas (demo@nemesk.lt / demo123)
    user_res = await db.users.insert_one({
        "name": "Jonas Sportininkas",
        "email": "demo@nemesk.lt",
        "password_hash": pwd_ctx.hash("demo123"),
        "age": 24,
        "height_cm": 182.0,
        "created_at": lambda: datetime.now(timezone.utc)()
    })
    uid = str(user_res.inserted_id)

    # 2. Pratimai (MongoDB + Elasticsearch)
    exercises = [
        {"name": "Štangos spaudimas", "category": "Jėga", "muscle_group": "Krūtinė", "description": "Bazinis pratimas krūtinės raumenims"},
        {"name": "Pritūpimai su štanga", "category": "Jėga", "muscle_group": "Kojos", "description": "Kojų ir sėdmenų jėgos pratimas"},
        {"name": "Prisitraukimai", "category": "Jėga", "muscle_group": "Nugara", "description": "Nugaros plačiųjų raumenų pratimas"},
        {"name": "Bėgimas takeliu", "category": "Kardio", "muscle_group": "Visa kūno sistema", "description": "Ištvermės ir kalorijų deginimo pratimas"},
        {"name": "Lenta (Plank)", "category": "Jėga", "muscle_group": "Presas", "description": "Statinis pilvo preso stiprinimas"}
    ]
    ex_res = await db.exercises.insert_many(exercises)
    ex_ids = [str(i) for i in ex_res.inserted_ids]
    for ex_id, ex in zip(ex_ids, exercises):
        doc = {k: v for k, v in ex.items() if k != "_id"}
        await es_client.index(index="exercises", id=ex_id, document=doc)

    # 3. Maisto produktai (MongoDB + Elasticsearch)
    foods = [
        {"name": "Vištienos krūtinėlė", "calories_per_100g": 165, "protein_per_100g": 31, "carbs_per_100g": 0, "fat_per_100g": 3.6},
        {"name": "Avižiniai dribsniai", "calories_per_100g": 389, "protein_per_100g": 16.9, "carbs_per_100g": 66.3, "fat_per_100g": 6.9},
        {"name": "Bananas", "calories_per_100g": 89, "protein_per_100g": 1.1, "carbs_per_100g": 22.8, "fat_per_100g": 0.3},
        {"name": "Varškė 9%", "calories_per_100g": 159, "protein_per_100g": 16.7, "carbs_per_100g": 2.0, "fat_per_100g": 9.0},
        {"name": "Lašiša", "calories_per_100g": 208, "protein_per_100g": 20, "carbs_per_100g_per_100g": 0, "fat_per_100g": 13}
    ]
    f_res = await db.food_items.insert_many(foods)
    f_ids = [str(i) for i in f_res.inserted_ids]
    for f_id, f in zip(f_ids, foods):
        doc = {k: v for k, v in f.items() if k != "_id"}
        await es_client.index(index="food_items", id=f_id, document=doc)

    # 4. Treniruotės (įdėtinė struktūra)
    now = lambda: datetime.now(timezone.utc)()
    await db.workouts.insert_many([
        {
            "user_id": uid, "title": "Krūtinė ir presas", "duration_min": 55, "date": now - timedelta(days=2),
            "exercises": [
                {"exercise_id": ex_ids[0], "exercise_name": "Štangos spaudimas", "sets": [{"reps": 10, "weight_kg": 70}, {"reps": 8, "weight_kg": 75}]},
                {"exercise_id": ex_ids[4], "exercise_name": "Lenta (Plank)", "sets": [{"reps": 60, "weight_kg": 0}]}
            ]
        },
        {
            "user_id": uid, "title": "Kojų diena", "duration_min": 60, "date": now - timedelta(days=1),
            "exercises": [
                {"exercise_id": ex_ids[1], "exercise_name": "Pritūpimai su štanga", "sets": [{"reps": 10, "weight_kg": 90}, {"reps": 8, "weight_kg": 100}]}
            ]
        }
    ])

    # 5. Mityba, Svoris, Tikslai
    await db.meal_logs.insert_many([
        {"user_id": uid, "food_id": f_ids[1], "food_name": "Avižiniai dribsniai", "grams": 80, "calories": 311, "meal_type": "Pusryčiai", "date": now},
        {"user_id": uid, "food_id": f_ids[0], "food_name": "Vištienos krūtinėlė", "grams": 200, "calories": 330, "meal_type": "Pietūs", "date": now}
    ])
    await db.weight_logs.insert_many([
        {"user_id": uid, "weight_kg": 86.5, "date": now - timedelta(days=14)},
        {"user_id": uid, "weight_kg": 85.8, "date": now - timedelta(days=7)},
        {"user_id": uid, "weight_kg": 85.1, "date": now}
    ])
    await db.goals.insert_many([
        {"user_id": uid, "goal_type": "weight", "target_value": 80.0, "deadline": now + timedelta(days=60)},
        {"user_id": uid, "goal_type": "daily_calories", "target_value": 2200.0, "deadline": None}
    ])

    await es_client.indices.refresh(index="exercises")
    await es_client.indices.refresh(index="food_items")
    print(f"Seed baigtas! Demo user_id: {uid}")
    await close_connections()

if __name__ == "__main__":
    asyncio.run(seed())