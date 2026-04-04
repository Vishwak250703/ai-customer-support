from fastapi import APIRouter
from app.api import auth, chat, whatsapp, admin, knowledge_base

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(whatsapp.router)
api_router.include_router(admin.router)
api_router.include_router(knowledge_base.router)
