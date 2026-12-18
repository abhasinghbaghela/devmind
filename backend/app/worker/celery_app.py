from celery import Celery

from app.core.config import get_redis_url

redis_url = get_redis_url()

celery_app = Celery(
    "devmind",
    broker=redis_url,
    backend=redis_url,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
