
from ninja import NinjaAPI

from .router import router as accountants_router

api = NinjaAPI(
    title="CRM Accountants API",
    version="1.0.0",
    urls_namespace="accountants_api",
)

api.add_router("/accountants", accountants_router)