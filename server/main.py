"""
MSN Revival - Server
FastAPI + Socket.IO
"""

import os
import json
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Dict, Optional, List

import aiosqlite
import socketio
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from passlib.context import CryptContext

# ============================================================
# Config
# ============================================================
SECRET_KEY = os.getenv("SECRET_KEY", "msn-revival-secret-change-me-in-production")
DB_PATH = os.getenv("DB_PATH", "msn.db")
TOKEN_EXPIRE_HOURS = 72

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ============================================================
# Socket.IO + FastAPI
# ============================================================
sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
    logger=False,
    engineio_logger=False,
)

app = FastAPI(title="MSN Revival Server", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

# ============================================================
# Models
# ============================================================
class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=4, max_length=128)
    display_name: Optional[str] = None


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    display_name: str


# ============================================================
# In-memory state (presence)
# ============================================================
# sid -> username
sid_to_user: Dict[str, str] = {}
# username -> {sid, status, display_name, personal_message}
online_users: Dict[str, dict] = {}


# ============================================================
# Database helpers
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                personal_message TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                receiver TEXT NOT NULL,
                content TEXT NOT NULL,
                msg_type TEXT DEFAULT 'text',
                created_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_pair
            ON messages (sender, receiver)
        """)
        await db.commit()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_token(username: str) -> str:
    """Simple token (not JWT for simplicity in MVP)."""
    raw = f"{username}:{secrets.token_urlsafe(32)}:{datetime.utcnow().isoformat()}"
    return hashlib.sha256(raw.encode()).hexdigest() + "." + username


def get_username_from_token(token: str) -> Optional[str]:
    try:
        if "." not in token:
            return None
        _, username = token.rsplit(".", 1)
        return username
    except Exception:
        return None


# ============================================================
# REST Endpoints
# ============================================================
@app.on_event("startup")
async def startup():
    await init_db()
    print("✅ MSN Revival Server started")
    print(f"   Database: {DB_PATH}")


@app.get("/")
async def root():
    return {
        "name": "MSN Revival",
        "version": "0.1.0",
        "status": "online",
        "online_users": len(online_users),
    }


@app.post("/register", response_model=TokenResponse)
async def register(data: RegisterRequest):
    username = data.username.strip().lower()
    display_name = (data.display_name or data.username).strip()

    if not username.isalnum() and "_" not in username:
        raise HTTPException(400, "Username inválido (use letras, números e _)")

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        )
        if await cursor.fetchone():
            raise HTTPException(400, "Usuário já existe")

        password_hash = hash_password(data.password)
        now = datetime.utcnow().isoformat()

        await db.execute(
            "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?, ?, ?, ?)",
            (username, password_hash, display_name, now),
        )
        await db.commit()

    token = create_token(username)
    return TokenResponse(
        access_token=token,
        username=username,
        display_name=display_name,
    )


@app.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest):
    username = data.username.strip().lower()

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT password_hash, display_name FROM users WHERE username = ?",
            (username,),
        )
        row = await cursor.fetchone()

        if not row or not verify_password(data.password, row[0]):
            raise HTTPException(401, "Usuário ou senha incorretos")

        display_name = row[1]

    token = create_token(username)
    return TokenResponse(
        access_token=token,
        username=username,
        display_name=display_name,
    )


@app.get("/history/{other_user}")
async def get_history(other_user: str, token: str, limit: int = 50):
    username = get_username_from_token(token)
    if not username:
        raise HTTPException(401, "Token inválido")

    other_user = other_user.lower()

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            SELECT sender, receiver, content, msg_type, created_at
            FROM messages
            WHERE (sender = ? AND receiver = ?) OR (sender = ? AND receiver = ?)
            ORDER BY id DESC
            LIMIT ?
            """,
            (username, other_user, other_user, username, limit),
        )
        rows = await cursor.fetchall()

    messages = [
        {
            "sender": r[0],
            "receiver": r[1],
            "content": r[2],
            "type": r[3],
            "timestamp": r[4],
        }
        for r in reversed(rows)
    ]
    return {"messages": messages}


# ============================================================
# Socket.IO Events
# ============================================================
@sio.event
async def connect(sid, environ, auth):
    print(f"🔌 Connection attempt: {sid}")


@sio.event
async def authenticate(sid, data):
    """Client must call this right after connect with {"token": "..."}"""
    token = data.get("token") if isinstance(data, dict) else None
    username = get_username_from_token(token) if token else None

    if not username:
        await sio.emit("auth_error", {"message": "Token inválido"}, to=sid)
        await sio.disconnect(sid)
        return

    # Get display name
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT display_name, personal_message FROM users WHERE username = ?",
            (username,),
        )
        row = await cursor.fetchone()
        if not row:
            await sio.emit("auth_error", {"message": "Usuário não encontrado"}, to=sid)
            await sio.disconnect(sid)
            return
        display_name, personal_message = row

    # Disconnect previous session of same user (optional)
    for old_sid, u in list(sid_to_user.items()):
        if u == username and old_sid != sid:
            await sio.disconnect(old_sid)

    sid_to_user[sid] = username
    online_users[username] = {
        "sid": sid,
        "status": "online",
        "display_name": display_name,
        "personal_message": personal_message or "",
    }

    await sio.emit("authenticated", {
        "username": username,
        "display_name": display_name,
        "personal_message": personal_message or "",
    }, to=sid)

    # Broadcast updated online list
    await broadcast_online_users()

    print(f"✅ {username} autenticado ({sid})")


@sio.event
async def disconnect(sid):
    username = sid_to_user.pop(sid, None)
    if username and username in online_users:
        del online_users[username]
        await broadcast_online_users()
        print(f"❌ {username} desconectou")


@sio.event
async def set_status(sid, data):
    username = sid_to_user.get(sid)
    if not username or username not in online_users:
        return

    status = data.get("status", "online")
    if status not in ("online", "away", "busy", "invisible"):
        status = "online"

    online_users[username]["status"] = status
    await broadcast_online_users()


@sio.event
async def set_personal_message(sid, data):
    username = sid_to_user.get(sid)
    if not username:
        return

    msg = (data.get("message") or "")[:120]
    online_users[username]["personal_message"] = msg

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET personal_message = ? WHERE username = ?",
            (msg, username),
        )
        await db.commit()

    await broadcast_online_users()


@sio.event
async def private_message(sid, data):
    username = sid_to_user.get(sid)
    if not username:
        return

    to_user = (data.get("to") or "").lower()
    content = (data.get("content") or "").strip()
    msg_type = data.get("type", "text")

    if not to_user or not content:
        return

    if len(content) > 2000:
        content = content[:2000]

    now = datetime.utcnow().isoformat()

    # Save to DB
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO messages (sender, receiver, content, msg_type, created_at) VALUES (?, ?, ?, ?, ?)",
            (username, to_user, content, msg_type, now),
        )
        await db.commit()

    payload = {
        "from": username,
        "to": to_user,
        "content": content,
        "type": msg_type,
        "timestamp": now,
    }

    # Send to receiver if online
    if to_user in online_users:
        target_sid = online_users[to_user]["sid"]
        await sio.emit("private_message", payload, to=target_sid)

    # Echo back to sender
    await sio.emit("private_message", payload, to=sid)


@sio.event
async def nudge(sid, data):
    """Cutucada!"""
    username = sid_to_user.get(sid)
    if not username:
        return

    to_user = (data.get("to") or "").lower()
    if not to_user or to_user not in online_users:
        await sio.emit("nudge_failed", {"reason": "Usuário offline"}, to=sid)
        return

    target_sid = online_users[to_user]["sid"]

    # Notify both
    await sio.emit("nudge", {
        "from": username,
        "to": to_user,
        "timestamp": datetime.utcnow().isoformat(),
    }, to=target_sid)

    await sio.emit("nudge_sent", {
        "to": to_user,
    }, to=sid)

    print(f"👋 {username} cutucou {to_user}")


@sio.event
async def typing(sid, data):
    username = sid_to_user.get(sid)
    if not username:
        return

    to_user = (data.get("to") or "").lower()
    is_typing = data.get("typing", True)

    if to_user in online_users:
        target_sid = online_users[to_user]["sid"]
        await sio.emit("typing", {
            "from": username,
            "typing": is_typing,
        }, to=target_sid)


async def broadcast_online_users():
    """Send current online list to everyone."""
    users_list = []
    for uname, info in online_users.items():
        if info["status"] == "invisible":
            continue  # hide invisible users
        users_list.append({
            "username": uname,
            "display_name": info["display_name"],
            "status": info["status"],
            "personal_message": info.get("personal_message", ""),
        })

    # Sort by display_name
    users_list.sort(key=lambda x: x["display_name"].lower())

    await sio.emit("online_users", {"users": users_list})


# ============================================================
# Run
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:socket_app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
