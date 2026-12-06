from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "repograph",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.indexer.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
    task_eager_propagates=True,
    worker_prefetch_multiplier=1,
)
