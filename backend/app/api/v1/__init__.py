from fastapi import APIRouter

from app.api.v1 import ai, api_keys, auth, diagnostics, graph, repos, symbols, users, webhooks

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(api_keys.router, prefix="/api-keys", tags=["api-keys"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(repos.router, prefix="/repos", tags=["repositories"])
api_router.include_router(symbols.router, prefix="/symbols", tags=["symbols"])
api_router.include_router(graph.router, prefix="/graph", tags=["graph"])
api_router.include_router(diagnostics.router, prefix="/diagnostics", tags=["diagnostics"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["webhooks"])
