from celery import Celery
from celery.signals import worker_init

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "repograph",
    broker=settings.REDIS_URL,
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
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=settings.INDEX_TASK_SOFT_TIME_LIMIT_SECONDS,
    task_time_limit=settings.INDEX_TASK_TIME_LIMIT_SECONDS,
    beat_schedule={
        "reap-stale-index-runs": {
            "task": "repograph.reap_stale_index_runs",
            "schedule": 300.0,
        },
        "prune-expired-records": {
            "task": "repograph.prune_expired_records",
            "schedule": 21600.0,
        },
    },
)


@worker_init.connect
def _validate_worker_secrets(**_kwargs) -> None:
    get_settings().validate_production_secrets()
