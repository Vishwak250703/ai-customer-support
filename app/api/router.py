from fastapi import APIRouter

from app.api import admin, auth, chat, gdpr, knowledge_base, orders_api, settings_api, whatsapp

api_router = APIRouter(prefix="/api/v1")
for module in (chat, auth, admin, knowledge_base, orders_api, settings_api, gdpr, whatsapp):
    api_router.include_router(module.router)
