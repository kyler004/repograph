from celery import Celery
from celery.signals import worker_init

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
    task_soft_time_limit=settings.INDEX_TASK_SOFT_TIME_LIMIT_SECONDS,
    task_time_limit=settings.INDEX_TASK_TIME_LIMIT_SECONDS,
)


@worker_init.connect
def _validate_worker_secrets(**_kwargs) -> None:
    get_settings().validate_production_secrets()
