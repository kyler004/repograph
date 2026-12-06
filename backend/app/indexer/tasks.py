from __future__ import annotations

from uuid import UUID

from app.core.celery_app import celery_app
from app.core.database import SyncSessionLocal
from app.indexer.pipeline import index_repository


@celery_app.task(name="repograph.index_repository")
def index_repository_task(
    repo_id_str: str,
    run_id_str: str | None = None,
    force_full: bool = False,
) -> dict:
    repo_id = UUID(repo_id_str)
    run_id = UUID(run_id_str) if run_id_str else None
    with SyncSessionLocal() as session:
        run = index_repository(
            session=session,
            repo_id=repo_id,
            run_id=run_id,
            force_full=force_full,
        )
        return {
            "run_id": str(run.id),
            "repo_id": repo_id_str,
            "status": run.status,
            "files_scanned": run.files_scanned,
            "files_changed": run.files_changed,
            "nodes_upserted": run.nodes_upserted,
            "edges_created": run.edges_created,
        }
