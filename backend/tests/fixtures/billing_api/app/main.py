from fastapi import FastAPI

from app.routes.customers import router as customers_router
from app.routes.invoices import router as invoices_router

app = FastAPI(title="Billing API", version="1.0.0")

app.include_router(invoices_router, prefix="/api/v1")
app.include_router(customers_router, prefix="/api/v1")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
