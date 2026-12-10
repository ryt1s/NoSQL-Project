import secrets
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from passlib.context import CryptContext
from app.db import redis_client

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()
SESSION_TTL = 60 * 60 * 24  # 24 val.

def hash_password(password: str) -> str:
    return pwd_ctx.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return pwd_ctx.verify(password, hashed)

async def create_session(user_id: str) -> str:
    token = secrets.token_hex(32)
    await redis_client.setex(f"session:{token}", SESSION_TTL, user_id)
    return token

async def get_current_user_id(creds: HTTPAuthorizationCredentials = Depends(security)) -> str:
    user_id = await redis_client.get(f"session:{creds.credentials}")
    if not user_id:
        raise HTTPException(status_code=401, detail="Netinkama arba pasibaigusi sesija")
    return user_id

async def delete_session(token: str):
    await redis_client.delete(f"session:{token}")