# app/main.py (예시)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import router

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)
app.include_router(router, prefix="/fastapi")

# ---- 헬스 체크 ----
@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}

# (선택) 준비 상태 체크
@app.get("/health/ready", tags=["health"])
def ready():
    return {"status": "ready"}
