# app.py
import os
import sqlite3
from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from pathlib import Path
import uuid

load_dotenv()  # .env 파일 사용 시

API_TOKEN = os.getenv("IMAGE_API_TOKEN", "very_secret_token_please_change")
DB_PATH = "images.db"
IMAGES_DIR = Path("images")
IMAGES_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Minimal Image Server")

# CORS: Vercel/React에서 fetch 할 때 필요(요구사항에 맞게 origin 변경)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],    # 배포시 특정 origin으로 제한하세요 (예: "https://your-app.vercel.app")
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

security = HTTPBearer()

def auth(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials.credentials != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid token")

# 싱글 DB 연결 (간단용)
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

# DB 초기화 (앱 시작 시)
conn = get_conn()
conn.execute("""
CREATE TABLE IF NOT EXISTS images (
    id TEXT PRIMARY KEY,
    user_id TEXT,
    filename TEXT,
    original_name TEXT,
    content_type TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
conn.commit()

@app.post("/upload")
async def upload(user_id: str = Query(...), file: UploadFile = File(...), _=Depends(auth)):
    # 파일 저장: 고유 id + 원본 확장자
    ext = Path(file.filename).suffix
    image_id = str(uuid.uuid4())
    filename = f"{image_id}{ext}"
    filepath = IMAGES_DIR / filename

    with open(filepath, "wb") as f:
        content = await file.read()
        f.write(content)

    # DB에 기록
    conn.execute(
        "INSERT INTO images (id, user_id, filename, original_name, content_type) VALUES (?, ?, ?, ?, ?)",
        (image_id, user_id, filename, file.filename, file.content_type)
    )
    conn.commit()

    return {"status": "ok", "id": image_id, "filename": filename}

@app.get("/image/{image_id}")
def get_image(image_id: str, _=Depends(auth)):
    row = conn.execute("SELECT filename, content_type FROM images WHERE id = ?", (image_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    filepath = IMAGES_DIR / row["filename"]
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")
    return FileResponse(str(filepath), media_type=row["content_type"])

@app.get("/list/{user_id}")
def list_user_images(user_id: str, _=Depends(auth)):
    rows = conn.execute("SELECT id, original_name, filename, created_at FROM images WHERE user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()
    results = [dict(r) for r in rows]
    return JSONResponse(results)
