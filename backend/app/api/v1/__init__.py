from fastapi import APIRouter

from app.api.v1 import ai, diagnostics, graph, repos, symbols, webhooks

api_router = APIRouter()
api_router.include_router(repos.router, prefix="/repos", tags=["repositories"])
api_router.include_router(symbols.router, prefix="/symbols", tags=["symbols"])
api_router.include_router(graph.router, prefix="/graph", tags=["graph"])
api_router.include_router(diagnostics.router, prefix="/diagnostics", tags=["diagnostics"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["webhooks"])
