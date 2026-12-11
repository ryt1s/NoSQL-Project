
from motor.motor_asyncio import AsyncIOMotorClient
import redis.asyncio as aioredis
from elasticsearch import AsyncElasticsearch

MONGO_URL = "mongodb://localhost:27017"
REDIS_URL = "redis://localhost:6379"
ES_URL = "http://localhost:9200"

mongo_client = AsyncIOMotorClient(MONGO_URL)
db = mongo_client["nemesk_db"]

redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
es_client = AsyncElasticsearch(ES_URL)


async def close_connections():
    mongo_client.close()
    await redis_client.aclose()
    await es_client.close()


async def init_indexes():
    """Sukuria MongoDB indeksus ir Elasticsearch indeksus."""

    # Unikalus vartotojo el. paštas
    await db.users.create_index("email", unique=True)

    # Pašalinamas senas patiktukų indeksas, jei jis egzistuoja
    try:
        await db.likes.drop_index("user_id_1_workout_id_1")
    except Exception:
        pass

    # Vienas vartotojas gali palikti tik vieną patiktuką tam pačiam įrašui
    await db.likes.create_index(
    [("user_id", 1), ("target_id", 1)],
    unique=True,
    partialFilterExpression={"target_id": {"$type": "string"}}
)

    # Vienas vartotojas gali sekti kitą tik vieną kartą
    await db.follows.create_index(
        [("follower_id", 1), ("followed_id", 1)],
        unique=True
    )

    # Vienas vartotojas tą patį klubą gali sekti tik vieną kartą
    await db.gym_follows.create_index(
        [("user_id", 1), ("gym_id", 1)],
        unique=True
    )

    # Viena registracija į konkrečią grupinę treniruotę
    await db.class_signups.create_index(
        [("class_id", 1), ("user_id", 1)],
        unique=True
    )

    # Greitesnis vartotojo treniruočių paėmimas pagal datą
    await db.workouts.create_index(
        [("user_id", 1), ("date", -1)]
    )

    # Greitesnis komentarų paėmimas pagal įrašą
    await db.comments.create_index("target_id")

    # Greitesnis vartotojo bendruomenės įrašų paėmimas
    await db.posts.create_index(
        [("user_id", 1), ("created_at", -1)]
    )

    # Elasticsearch indeksai
    try:
        for name in ("exercises", "food_items", "gyms", "users"):
            if not await es_client.indices.exists(index=name):
                await es_client.indices.create(index=name)

    except Exception as e:
        print(f"[WARN] Elasticsearch dar nepasiekiamas: {e}")
