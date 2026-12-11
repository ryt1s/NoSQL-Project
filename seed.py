import asyncio
import os
import random
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from app.db import db, es_client, redis_client, close_connections
from app.models import UserCreate

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
random.seed(11)

COLLECTIONS = ["users", "exercises", "workouts", "food_items", "meal_logs", "weight_logs", "goals",
               "follows", "likes", "comments", "posts", "gyms", "gym_follows", "classes", "class_signups"]
DEMO_PEOPLE = [
    ("Jonas Sportininkas", "demo@nemesk.lt"),
    ("Eglė Kazlauskaitė", "egle@nemesk.lt"),
    ("Tomas Vaitkus", "tomas@nemesk.lt"),
    ("Ieva Jankauskienė", "ieva@nemesk.lt"),
    ("Mantas Petraitis", "mantas@nemesk.lt"),
    ("Austėja Petrauskaitė", "austeja@nemesk.lt"),
    ("Lukas Žukauskas", "lukas@nemesk.lt"),
    ("Gabija Stankevičiūtė", "gabija@nemesk.lt"),
    ("Paulius Jonauskas", "paulius@nemesk.lt"),
    ("Rūta Balčiūnaitė", "ruta@nemesk.lt"),
]


async def seed():
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    admin_password = os.getenv("ADMIN_PASSWORD", "")
    if bool(admin_email) != bool(admin_password):
        raise ValueError("Nustatykite abu kintamuosius: ADMIN_EMAIL ir ADMIN_PASSWORD.")
    if admin_email:
        admin_user = UserCreate(
            first_name="Administratorius", last_name="Paskyra",
            email=admin_email, password=admin_password,
        )
        admin_email = admin_user.email
    if admin_email in {email for _, email in DEMO_PEOPLE}:
        raise ValueError("ADMIN_EMAIL negali sutapti su demo vartotojo el. paštu.")

    # Išvalom senus duomenis (Mongo, Elasticsearch, Redis kešą)
    for col in COLLECTIONS:
        await db[col].delete_many({})
    for idx in ["exercises", "food_items", "gyms", "users"]:
        if await es_client.indices.exists(index=idx):
            await es_client.indices.delete(index=idx)
        await es_client.indices.create(index=idx)
    for pattern in ("stats:*", "class:*", "analytics:*"):
        async for key in redis_client.scan_iter(pattern):
            await redis_client.delete(key)

    # 1. Vartotojai (visi su slaptažodžiu demo123; pagrindinis demo@nemesk.lt)
    people = DEMO_PEOPLE
    pw = pwd_ctx.hash("demo123")
    now = datetime.now(timezone.utc)
    uids = []
    for name, email in people:
        res = await db.users.insert_one({"name": name, "email": email, "password_hash": pw,
                                         "role": "user",
                                         "created_at": now - timedelta(days=random.randint(30, 90))})
        uids.append(str(res.inserted_id))
        await es_client.index(index="users", id=str(res.inserted_id), document={"name": name})
    uid = uids[0]

    if admin_email:
        admin_res = await db.users.insert_one({
            "name": "Administratorius",
            "email": admin_email,
            "password_hash": pwd_ctx.hash(admin_password),
            "role": "admin",
            "created_at": now,
        })
        await es_client.index(index="users", id=str(admin_res.inserted_id), document={"name": "Administratorius"})

    # 2. Pratimai (MongoDB + Elasticsearch)
    exercises = [
        {"name": "Štangos spaudimas", "category": "Jėga", "muscle_group": "Krūtinė", "description": "Bazinis pratimas krūtinės raumenims"},
        {"name": "Pritūpimai su štanga", "category": "Jėga", "muscle_group": "Kojos", "description": "Kojų ir sėdmenų jėgos pratimas"},
        {"name": "Prisitraukimai", "category": "Jėga", "muscle_group": "Nugara", "description": "Nugaros plačiųjų raumenų pratimas"},
        {"name": "Bėgimas takeliu", "category": "Kardio", "muscle_group": "Visa kūno sistema", "description": "Ištvermės ir kalorijų deginimo pratimas"},
        {"name": "Lenta (Plank)", "category": "Jėga", "muscle_group": "Presas", "description": "Statinis pilvo preso stiprinimas"},
        {"name": "Hanteliai ant suolo", "category": "Jėga", "muscle_group": "Krūtinė", "description": "Krūtinės pratimas su hanteliais"},
        {"name": "Atsispaudimai", "category": "Jėga", "muscle_group": "Krūtinė", "description": "Kūno svorio pratimas krūtinei ir tricepsams"},
        {"name": "Mirties trauka", "category": "Jėga", "muscle_group": "Nugara", "description": "Nugaros ir kojų jėgos pratimas su štanga"},
        {"name": "Irklavimas štanga", "category": "Jėga", "muscle_group": "Nugara", "description": "Nugaros storumo pratimas"},
        {"name": "Kojų prispaudimas", "category": "Jėga", "muscle_group": "Kojos", "description": "Kojų pratimas treniruoklyje"},
        {"name": "Spaudimas virš galvos", "category": "Jėga", "muscle_group": "Pečiai", "description": "Pečių raumenų pratimas su štanga"},
        {"name": "Šoniniai pakėlimai", "category": "Jėga", "muscle_group": "Pečiai", "description": "Pečių pratimas su hanteliais"},
        {"name": "Bicepso lenkimas", "category": "Jėga", "muscle_group": "Rankos", "description": "Dvigalvio raumens pratimas"},
        {"name": "Irklavimo treniruoklis", "category": "Kardio", "muscle_group": "Visa kūno sistema", "description": "Kardio pratimas visam kūnui"},
        {"name": "Įtūpstai su hanteliais", "category": "Jėga", "muscle_group": "Kojos", "description": "Kojų ir sėdmenų pratimas su hanteliais"},
        {"name": "Dviračio treniruoklis", "category": "Kardio", "muscle_group": "Visa kūno sistema", "description": "Ištvermės treniruotė dviračio treniruokliu"},
        {"name": "Tricepso tiesimas", "category": "Jėga", "muscle_group": "Rankos", "description": "Tricepso stiprinimo pratimas"},
    ]
    ex_res = await db.exercises.insert_many([dict(e) for e in exercises])
    ex_ids = [str(i) for i in ex_res.inserted_ids]
    for ex_id, ex in zip(ex_ids, exercises):
        await es_client.index(index="exercises", id=ex_id, document=ex)

    # 3. Maisto produktai (MongoDB + Elasticsearch)
    foods = [
        {"name": "Vištienos krūtinėlė", "calories_per_100g": 165, "protein_per_100g": 31, "carbs_per_100g": 0, "fat_per_100g": 3.6},
        {"name": "Avižiniai dribsniai", "calories_per_100g": 389, "protein_per_100g": 16.9, "carbs_per_100g": 66.3, "fat_per_100g": 6.9},
        {"name": "Bananas", "calories_per_100g": 89, "protein_per_100g": 1.1, "carbs_per_100g": 22.8, "fat_per_100g": 0.3},
        {"name": "Varškė 9%", "calories_per_100g": 159, "protein_per_100g": 16.7, "carbs_per_100g": 2.0, "fat_per_100g": 9.0},
        {"name": "Lašiša", "calories_per_100g": 208, "protein_per_100g": 20, "carbs_per_100g": 0, "fat_per_100g": 13},
        {"name": "Kiaušinis", "calories_per_100g": 143, "protein_per_100g": 12.6, "carbs_per_100g": 0.7, "fat_per_100g": 9.5},
        {"name": "Virti ryžiai", "calories_per_100g": 130, "protein_per_100g": 2.7, "carbs_per_100g": 28, "fat_per_100g": 0.3},
        {"name": "Graikiškas jogurtas", "calories_per_100g": 97, "protein_per_100g": 9, "carbs_per_100g": 3.9, "fat_per_100g": 5},
        {"name": "Obuolys", "calories_per_100g": 52, "protein_per_100g": 0.3, "carbs_per_100g": 13.8, "fat_per_100g": 0.2}
    ]
    f_res = await db.food_items.insert_many([dict(f) for f in foods])
    f_ids = [str(i) for i in f_res.inserted_ids]
    for f_id, f in zip(f_ids, foods):
        await es_client.index(index="food_items", id=f_id, document=f)

    # 4. Treniruotės: kiekvienam vartotojui keli įrašai per paskutines 8 savaites
    #    (įdėtinė struktūra: pratimai ir serijos yra treniruotės dokumente)
    titles = ["Krūtinė ir presas", "Kojų diena", "Nugaros diena", "Pečiai ir rankos", "Viso kūno", "Kardio ir core"]
    workout_ids = []
    for u in uids:
        for _ in range(random.randint(7, 10)):
            picks = random.sample(range(len(exercises)), random.randint(2, 4))
            exs = []
            for p in picks:
                base = 0 if exercises[p]["category"] == "Kardio" else random.choice([30, 50, 70, 90])
                exs.append({
                    "exercise_id": ex_ids[p], "exercise_name": exercises[p]["name"],
                    "muscle_group": exercises[p]["muscle_group"],
                    "sets": [{"reps": random.randint(6, 12), "weight_kg": base + random.randint(0, 10)}
                             for _ in range(random.randint(3, 5))]})
            res = await db.workouts.insert_one({
                "user_id": u, "title": random.choice(titles), "duration_min": random.randint(40, 90),
                "date": now - timedelta(days=random.randint(0, 55), hours=random.randint(0, 10)),
                "exercises": exs})
            workout_ids.append((str(res.inserted_id), u))
    # Demo vartotojui garantuojam treniruotes šią savaitę
    for d, title in [(1, "Krūtinė ir presas"), (2, "Kojų diena")]:
        i = 0 if d == 1 else 1
        await db.workouts.insert_one({
            "user_id": uid, "title": title, "duration_min": 55, "date": now - timedelta(days=d),
            "exercises": [{"exercise_id": ex_ids[i], "exercise_name": exercises[i]["name"],
                           "muscle_group": exercises[i]["muscle_group"],
                           "sets": [{"reps": 10, "weight_kg": 70 + 20 * i}, {"reps": 8, "weight_kg": 75 + 25 * i}]}]})

    # 5. Mityba, svoris, tikslai
    await db.meal_logs.insert_many([
        {"user_id": uid, "food_id": f_ids[1], "food_name": "Avižiniai dribsniai", "grams": 80, "calories": 311, "meal_type": "Pusryčiai", "date": now},
        {"user_id": uid, "food_id": f_ids[0], "food_name": "Vištienos krūtinėlė", "grams": 200, "calories": 330, "meal_type": "Pietūs", "date": now},
        {"user_id": uid, "food_id": f_ids[2], "food_name": "Bananas", "grams": 120, "calories": 107, "meal_type": "Užkandis", "date": now},
        {"user_id": uid, "food_id": f_ids[6], "food_name": "Virti ryžiai", "grams": 150, "calories": 195, "meal_type": "Vakarienė", "date": now - timedelta(days=1)},
        {"user_id": uid, "food_id": f_ids[5], "food_name": "Kiaušinis", "grams": 100, "calories": 143, "meal_type": "Pusryčiai", "date": now - timedelta(days=1)}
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
    for user_id in uids[1:]:
        chosen_foods = random.sample(range(len(foods)), 3)
        meals = []
        for meal_idx, food_idx in enumerate(chosen_foods):
            grams = random.choice([100, 150, 200])
            food = foods[food_idx]
            meals.append({
                "user_id": user_id, "food_id": f_ids[food_idx], "food_name": food["name"],
                "grams": grams, "calories": round(food["calories_per_100g"] * grams / 100),
                "meal_type": ["Pusryčiai", "Pietūs", "Vakarienė"][meal_idx],
                "date": now - timedelta(days=meal_idx // 2),
            })
        await db.meal_logs.insert_many(meals)

        starting_weight = random.randint(58, 105)
        await db.weight_logs.insert_many([
            {"user_id": user_id, "weight_kg": starting_weight, "date": now - timedelta(days=14)},
            {"user_id": user_id, "weight_kg": starting_weight - 0.5, "date": now - timedelta(days=7)},
            {"user_id": user_id, "weight_kg": starting_weight - 1, "date": now},
        ])
        await db.goals.insert_many([
            {"user_id": user_id, "goal_type": "weight", "target_value": float(starting_weight - 5),
             "deadline": now + timedelta(days=60)},
            {"user_id": user_id, "goal_type": "workouts_per_week", "target_value": 3.0, "deadline": None},
        ])

    # 6. Socialinė dalis: susietas demo vartotojų tinklas, patiktukai ir komentarai
    for i, u in enumerate(uids[1:], start=1):
        if i <= 5:
            await db.follows.insert_one({"follower_id": uid, "followed_id": u, "created_at": now})
        if i % 2 == 1:
            await db.follows.insert_one({"follower_id": u, "followed_id": uid, "created_at": now})
        if i > 1:
            await db.follows.insert_one({"follower_id": u, "followed_id": uids[i - 1], "created_at": now})
    comment_texts = ["Šaunu!", "Puiki treniruotė", "Kokį svorį kėlei?", "Reikia pabandyti"]
    names = {u: n for u, (n, _) in zip(uids, people)}
    for wid, owner in random.sample(workout_ids, min(24, len(workout_ids))):
        for liker in random.sample(uids, random.randint(0, 4)):
            if liker != owner:
                await db.likes.insert_one({"user_id": liker, "target_type": "workout", "target_id": wid, "created_at": now})
        if random.random() < 0.4:
            c = random.choice([u for u in uids if u != owner])
            await db.comments.insert_one({"target_type": "workout", "target_id": wid, "user_id": c, "user_name": names[c],
                                          "text": random.choice(comment_texts), "created_at": now})

    # Laisvo teksto įrašai (kai kurie su prisegta treniruote)
    post_texts = ["Šiandien pasiekiau asmeninį rekordą! 💪", "Ieškau partnerio rytinėms treniruotėms Vilniuje.",
                  "Pagaliau išmokau teisingai daryti mirties trauką.", "Kas turi patarimų, kaip atsistatyti po kojų dienos?",
                  "Naujas mėnuo, nauji tikslai 🎯", "Grupinė joga šiandien buvo puiki!"]
    by_owner = {}
    for wid, owner in workout_ids:
        by_owner.setdefault(owner, []).append(wid)
    post_ids = []
    for i, text in enumerate(post_texts * 3):
        owner = uids[i % len(uids)]
        attach = random.choice(by_owner[owner]) if i % 3 == 0 else None
        res = await db.posts.insert_one({"user_id": owner, "text": text, "workout_id": attach,
                                         "created_at": now - timedelta(hours=random.randint(1, 120))})
        post_ids.append((str(res.inserted_id), owner))
    for pid, owner in post_ids:
        for liker in random.sample(uids, random.randint(0, 3)):
            if liker != owner:
                await db.likes.insert_one({"user_id": liker, "target_type": "post", "target_id": pid, "created_at": now})
        if random.random() < 0.5:
            c = random.choice([u for u in uids if u != owner])
            await db.comments.insert_one({"target_type": "post", "target_id": pid, "user_id": c, "user_name": names[c],
                                          "text": random.choice(comment_texts), "created_at": now})

    # 7. Sporto klubai ir grupinės treniruotės
    gyms = [
        ("IronHouse Vilnius", "Vilnius", "Gedimino pr. 20", ["štanga", "hanteliai", "treniruokliai"], uids[0]),
        ("FitZone Kaunas", "Kaunas", "Laisvės al. 50", ["hanteliai", "treniruokliai", "kardio"], uids[1]),
        ("PowerLab Klaipėda", "Klaipėda", "Taikos pr. 10", ["štanga", "treniruokliai"], uids[2]),
    ]
    gym_ids = []
    for name, city, addr, equip, owner in gyms:
        res = await db.gyms.insert_one({
            "name": name, "city": city, "address": addr, "opening_hours": "06:00-22:00", "equipment": equip,
            "membership_types": [{"name": "Mėnesio", "price_eur": 35}, {"name": "Metinė", "price_eur": 330}],
            "owner_id": owner})
        gym_ids.append(str(res.inserted_id))
        await es_client.index(index="gyms", id=str(res.inserted_id),
                              document={"name": name, "city": city, "address": addr, "equipment": equip})
    for i, u in enumerate(uids):
        await db.users.update_one({"_id": __import__("bson").ObjectId(u)}, {"$set": {"gym_id": gym_ids[i % 3]}})
        followed_gym_ids = {gym_ids[i % 3], gym_ids[(i + 1) % 3]}
        await db.gym_follows.insert_many([
            {"user_id": u, "gym_id": gid, "created_at": now}
            for gid in followed_gym_ids
        ])

    class_ids = []
    for gi, gid in enumerate(gym_ids):
        for title, cap in [("Rytinis HIIT", 3), ("Joga", 12), ("Jėgos pagrindai", 10), ("Pilatesas", 10)]:
            starts = now + timedelta(days=random.randint(1, 6), hours=gi + 1)
            res = await db.classes.insert_one({
                "gym_id": gid, "gym_name": gyms[gi][0], "title": title, "starts_at": starts,
                "capacity": cap, "trainer": "Trenerė Laura"})
            cid = str(res.inserted_id)
            class_ids.append((cid, cap))
            await redis_client.set(f"class:{cid}:free", cap)
    # Kelios registracijos (rytinis HIIT turi tik 3 vietas, tad demo parodo limitą)
    for cid, cap in class_ids[:3]:
        for u in uids[: min(cap, 2)]:
            await db.class_signups.insert_one({"class_id": cid, "user_id": u, "created_at": now})
            await redis_client.decr(f"class:{cid}:free")

    for idx in ["exercises", "food_items", "gyms", "users"]:
        await es_client.indices.refresh(index=idx)
    print(f"Seed baigtas! Demo: demo@nemesk.lt / demo123 (user_id: {uid})")
    if admin_email:
        print(f"Administratorius sukurtas: {admin_email}")
    else:
        print("Administratorius nesukurtas. Prieš seed paleidimą nustatykite ADMIN_EMAIL ir ADMIN_PASSWORD.")
    print(f"Vartotojai: {len(uids) + int(bool(admin_email))}, treniruotės: {len(workout_ids) + 2}, įrašai: {len(post_ids)}, klubai: {len(gym_ids)}, grupinės: {len(class_ids)}")
    await close_connections()


if __name__ == "__main__":
    asyncio.run(seed())
