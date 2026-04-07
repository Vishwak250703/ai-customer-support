from fastapi import APIRouter
from app.api import auth, chat, whatsapp, admin, knowledge_base
from app.api import settings_api, orders_api, integrations, gdpr

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(whatsapp.router)
api_router.include_router(admin.router)
api_router.include_router(knowledge_base.router)
api_router.include_router(settings_api.router)
api_router.include_router(orders_api.router)
api_router.include_router(integrations.router)
api_router.include_router(gdpr.router)
