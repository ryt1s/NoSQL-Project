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