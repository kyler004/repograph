from __future__ import annotations

import hashlib
import logging
import uuid
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator
from uuid import UUID

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import case, delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, redact_secret_text
from app.core.database import sync_engine
from app.indexer.contract_linker import stitch_cross_repo_contracts
from app.indexer.git_sync import GitWorkspaceManager
from app.indexer.python_parser import parse_python_file
from app.indexer.resolver import resolve_intra_repo_references
from app.indexer.types import ParseResult
from app.indexer.typescript_parser import parse_typescript_file
from app.models.auth import RefreshToken
from app.models.graph import GraphEdge, GraphNode, SourceBlob, UnresolvedReference
from app.models.repository import IndexRun, Repository

logger = logging.getLogger(__name__)

_REPO_INDEX_LOCK_NS = 101
_DELETE_CHUNK_SIZE = 1000
_NODE_INSERT_CHUNK_SIZE = 500
_REF_INSERT_CHUNK_SIZE = 1000
_BLOB_INSERT_CHUNK_SIZE = 200


@dataclass(slots=True)
class _RepoSyncSnapshot:
    repo_id: UUID
    repo_name: str
    git_url: str
    default_branch: str
    last_indexed_commit: str | None
    auth_token: str | None


def _repo_lock_key(repo_id: UUID) -> int:
    digest = hashlib.sha256(repo_id.bytes).digest()
    return int.from_bytes(digest[:4], "big", signed=True)


@contextmanager
def _repo_advisory_lock(repo_id: UUID) -> Iterator[None]:
    """Acquire a session-level PostgreSQL advisory lock on an AUTOCOMMIT connection."""
    key = _repo_lock_key(repo_id)
    with sync_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        is_pg = conn.dialect.name == "postgresql"
        if is_pg:
            conn.execute(
                text("SELECT pg_advisory_lock(:ns, :key)"),
                {"ns": _REPO_INDEX_LOCK_NS, "key": key},
            )
        try:
            yield
        finally:
            if is_pg:
                try:
                    conn.execute(
                        text("SELECT pg_advisory_unlock(:ns, :key)"),
                        {"ns": _REPO_INDEX_LOCK_NS, "key": key},
                    )
                except Exception:
                    logger.warning(
                        "Failed releasing advisory lock for repository %s",
                        repo_id,
                        exc_info=True,
                    )


def _parse_file(
    repo_name: str,
    rel_path: str,
    source_bytes: bytes,
    blob_sha: str,
) -> ParseResult:
    lower = rel_path.lower()
    if lower.endswith(".py"):
        return parse_python_file(repo_name, rel_path, source_bytes, blob_sha)
    if lower.endswith((".ts", ".tsx", ".js", ".jsx")):
        return parse_typescript_file(repo_name, rel_path, source_bytes, blob_sha)
    return ParseResult()


def _prepare_index_run(
    session: Session,
    repo_id: UUID,
    run_id: UUID | None,
) -> tuple[Repository, IndexRun]:
    repo = session.get(Repository, repo_id)
    if repo is None:
        raise ValueError(f"Repository {repo_id} not found")

    if run_id is not None:
        run = session.get(IndexRun, run_id)
    else:
        run = None
    if run is None:
        run = IndexRun(repo_id=repo.id, trigger="manual", status="running")
        session.add(run)
        session.flush()

    repo.status = "indexing"
    repo.last_error = None
    run.status = "running"
    session.commit()
    return repo, run


def _load_repo_snapshot(
    session: Session,
    repo_id: UUID,
    run_id: UUID,
) -> _RepoSyncSnapshot:
    repo = session.get(Repository, repo_id, populate_existing=True)
    if repo is None:
        raise ValueError(f"Repository {repo_id} not found")
    run = session.get(IndexRun, run_id, populate_existing=True)
    if run is None:
        raise ValueError(f"IndexRun {run_id} not found")

    snapshot = _RepoSyncSnapshot(
        repo_id=repo.id,
        repo_name=repo.name,
        git_url=repo.git_url,
        default_branch=repo.default_branch,
        last_indexed_commit=repo.last_indexed_commit,
        auth_token=decrypt_secret(repo.auth_token),
    )
    # Close read transaction before blocking on network git clone/fetch.
    session.rollback()
    return snapshot


def _compute_file_diff(
    session: Session,
    repo_id: UUID,
    last_indexed_commit: str | None,
    commit_sha: str,
    current_files: dict[str, str],
    force_full: bool,
) -> tuple[list[str], list[str], bool]:
    existing_rows = session.execute(
        select(GraphNode.file_path, GraphNode.blob_sha).where(
            GraphNode.repo_id == repo_id,
            GraphNode.node_type == "file",
        )
    ).all()
    existing_hashes: dict[str, str] = {row[0]: row[1] for row in existing_rows}

    if force_full:
        session.execute(delete(GraphNode).where(GraphNode.repo_id == repo_id))
        session.execute(delete(SourceBlob).where(SourceBlob.repo_id == repo_id))
        session.flush()
        return list(current_files.keys()), [], False

    removed_files = [fp for fp in existing_hashes if fp not in current_files]
    changed_files = [
        fp for fp, sha in current_files.items() if existing_hashes.get(fp) != sha
    ]

    if (
        last_indexed_commit == commit_sha
        and not changed_files
        and not removed_files
        and existing_hashes
    ):
        return [], [], True

    stale_files = removed_files + [fp for fp in changed_files if fp in existing_hashes]
    if stale_files:
        for idx in range(0, len(stale_files), _DELETE_CHUNK_SIZE):
            chunk = stale_files[idx : idx + _DELETE_CHUNK_SIZE]
            session.execute(
                delete(GraphNode).where(
                    GraphNode.repo_id == repo_id,
                    GraphNode.file_path.in_(chunk),
                )
            )
            session.execute(
                delete(SourceBlob).where(
                    SourceBlob.repo_id == repo_id,
                    SourceBlob.file_path.in_(chunk),
                )
            )
        session.flush()

    return changed_files, removed_files, False


def _upsert_parsed_files(
    session: Session,
    repo_id: UUID,
    repo_name: str,
    repo_path: Path,
    changed_files: list[str],
    current_files: dict[str, str],
) -> int:
    settings = get_settings()
    max_file_bytes = settings.INDEX_MAX_FILE_BYTES
    seen_qnames: set[str] = set()
    node_rows: list[dict] = []
    blob_rows: list[dict] = []
    pending_refs = []
    repo_root = repo_path.resolve()

    for rel_path in changed_files:
        full_path = repo_path / rel_path
        if full_path.is_symlink() or not full_path.resolve().is_relative_to(repo_root):
            logger.warning("Skipping unsafe path outside repository root: %s", rel_path)
            continue
        try:
            stat = full_path.stat()
            if stat.st_size > max_file_bytes:
                logger.warning(
                    "Skipping oversized source file %s (%d bytes > %d max)",
                    rel_path,
                    stat.st_size,
                    max_file_bytes,
                )
                continue
            source_bytes = full_path.read_bytes()
        except OSError as exc:
            logger.warning("Failed reading %s: %s", full_path, exc)
            continue

        if len(source_bytes) > max_file_bytes:
            logger.warning(
                "Skipping oversized source file %s (%d bytes > %d max)",
                rel_path,
                len(source_bytes),
                max_file_bytes,
            )
            continue

        blob_sha = current_files[rel_path]
        line_count = max(1, len(source_bytes.splitlines()))
        blob_rows.append(
            {
                "repo_id": repo_id,
                "file_path": rel_path,
                "blob_sha": blob_sha,
                "content_zlib": zlib.compress(source_bytes, level=6),
                "line_count": line_count,
            }
        )

        parsed = _parse_file(
            repo_name=repo_name,
            rel_path=rel_path,
            source_bytes=source_bytes,
            blob_sha=blob_sha,
        )
        for pnode in parsed.nodes:
            if pnode.qualified_name in seen_qnames:
                continue
            seen_qnames.add(pnode.qualified_name)
            node_rows.append(
                {
                    "id": uuid.uuid4(),
                    "repo_id": repo_id,
                    "node_type": pnode.node_type,
                    "name": pnode.name[:255],
                    "qualified_name": pnode.qualified_name,
                    "file_path": pnode.file_path,
                    "language": pnode.language,
                    "start_line": pnode.start_line,
                    "end_line": pnode.end_line,
                    "signature": pnode.signature,
                    "normalized_route": (
                        pnode.normalized_route[:255] if pnode.normalized_route else None
                    ),
                    "blob_sha": pnode.blob_sha,
                    "metadata": pnode.metadata or {},
                }
            )

        pending_refs.extend(parsed.references)

    for idx in range(0, len(blob_rows), _BLOB_INSERT_CHUNK_SIZE):
        chunk = blob_rows[idx : idx + _BLOB_INSERT_CHUNK_SIZE]
        blob_stmt = pg_insert(SourceBlob).values(chunk)
        blob_stmt = blob_stmt.on_conflict_do_update(
            index_elements=[SourceBlob.repo_id, SourceBlob.file_path],
            set_={
                "blob_sha": blob_stmt.excluded.blob_sha,
                "content_zlib": blob_stmt.excluded.content_zlib,
                "line_count": blob_stmt.excluded.line_count,
                "updated_at": func.now(),
            },
        )
        session.execute(blob_stmt)

    qname_to_node_id: dict[str, UUID] = {}
    for idx in range(0, len(node_rows), _NODE_INSERT_CHUNK_SIZE):
        chunk = node_rows[idx : idx + _NODE_INSERT_CHUNK_SIZE]
        node_stmt = (
            pg_insert(GraphNode)
            .values(chunk)
            .on_conflict_do_nothing(constraint="uq_graph_nodes_repo_qname")
            .returning(GraphNode.id, GraphNode.qualified_name)
        )
        for nid, qname in session.execute(node_stmt).all():
            qname_to_node_id[qname] = nid

    ref_rows: list[dict] = []
    for pref in pending_refs:
        src_id = qname_to_node_id.get(pref.source_qualified_name)
        if src_id is None:
            continue
        ref_rows.append(
            {
                "id": uuid.uuid4(),
                "repo_id": repo_id,
                "source_node_id": src_id,
                "ref_type": pref.ref_type,
                "raw_target": pref.raw_target,
                "http_method": pref.http_method,
                "normalized_route": (
                    pref.normalized_route[:255] if pref.normalized_route else None
                ),
                "call_site_line": pref.call_site_line,
                "metadata": pref.metadata or {},
            }
        )

    for idx in range(0, len(ref_rows), _REF_INSERT_CHUNK_SIZE):
        chunk = ref_rows[idx : idx + _REF_INSERT_CHUNK_SIZE]
        session.execute(pg_insert(UnresolvedReference).values(chunk))

    session.flush()
    return len(qname_to_node_id)


def _count_repo_edges(session: Session, repo_id: UUID) -> int:
    total = session.scalar(
        select(func.count(GraphEdge.id)).where(
            GraphEdge.source_node_id.in_(
                select(GraphNode.id).where(GraphNode.repo_id == repo_id)
            )
        )
    )
    return int(total or 0)


def _refresh_all_repo_edge_counts(session: Session, current_repo_id: UUID) -> None:
    """Keep denormalized edge_count accurate across caller repos after cross-repo stitching."""
    session.execute(
        text(
            """
            UPDATE repositories r
            SET edge_count = COALESCE(ec.cnt, 0)
            FROM (SELECT id FROM repositories WHERE id != :current_id) other
            LEFT JOIN (
                SELECT n.repo_id, COUNT(*)::INT AS cnt
                FROM graph_edges e
                JOIN graph_nodes n ON n.id = e.source_node_id
                GROUP BY n.repo_id
            ) ec ON ec.repo_id = other.id
            WHERE r.id = other.id
              AND r.edge_count IS DISTINCT FROM COALESCE(ec.cnt, 0)
            """
        ),
        {"current_id": current_repo_id},
    )


def _finalize_index_run(
    session: Session,
    repo_id: UUID,
    run_id: UUID,
    *,
    commit_sha: str,
    files_scanned: int,
    files_changed: int,
    nodes_upserted: int,
    total_repo_edges: int,
    update_commit: bool = True,
) -> IndexRun:
    repo = session.get(Repository, repo_id, populate_existing=True)
    if repo is None:
        raise ValueError(f"Repository {repo_id} not found")
    run = session.get(IndexRun, run_id, populate_existing=True)
    if run is None:
        raise ValueError(f"IndexRun {run_id} not found")

    counts_row = session.execute(
        select(
            func.count(GraphNode.id),
            func.count(case((GraphNode.node_type == "api_endpoint", GraphNode.id))),
        ).where(GraphNode.repo_id == repo_id)
    ).one()
    repo.node_count = int(counts_row[0] or 0)
    repo.endpoint_count = int(counts_row[1] or 0)
    repo.edge_count = total_repo_edges

    if update_commit:
        repo.last_indexed_commit = commit_sha
        _refresh_all_repo_edge_counts(session, repo_id)
    repo.status = "ready"
    repo.last_error = None

    run.commit_sha = commit_sha
    run.files_scanned = files_scanned
    run.files_changed = files_changed
    run.nodes_upserted = nodes_upserted
    run.edges_created = total_repo_edges
    run.status = "succeeded"
    run.finished_at = datetime.now(timezone.utc)
    session.commit()
    return run


def _record_index_failure(
    session: Session,
    repo_id: UUID,
    run_id: UUID,
    exc: Exception,
    secret: str | None,
) -> tuple[str, bool]:
    session.rollback()
    raw_err = str(exc)
    sanitized = redact_secret_text(raw_err, [secret])
    err_text = sanitized[:2000]
    logger.error("Indexing failed for repository %s: %s", repo_id, err_text)
    repo_row = session.get(Repository, repo_id)
    if repo_row is not None:
        repo_row.status = "failed"
        repo_row.last_error = err_text
    run_row = session.get(IndexRun, run_id)
    if run_row is not None:
        run_row.status = "failed"
        run_row.error_message = err_text
        run_row.finished_at = datetime.now(timezone.utc)
    session.commit()
    return err_text, sanitized != raw_err


def index_repository(
    session: Session,
    repo_id: UUID,
    run_id: UUID | None = None,
    force_full: bool = False,
) -> IndexRun:
    settings = get_settings()
    workspace = GitWorkspaceManager(storage_dir=settings.REPO_STORAGE_DIR)
    _repo, run = _prepare_index_run(session, repo_id, run_id)
    run_id_val = run.id

    decrypted_token: str | None = None
    try:
        with _repo_advisory_lock(repo_id):
            snapshot = _load_repo_snapshot(session, repo_id, run_id_val)
            decrypted_token = snapshot.auth_token

            repo_path, commit_sha = workspace.sync(
                repo_id=snapshot.repo_id,
                git_url=snapshot.git_url,
                default_branch=snapshot.default_branch,
                auth_token=decrypted_token,
            )

            current_files = workspace.discover_files(repo_path)
            files_scanned = len(current_files)

            changed_files, _removed_files, is_unchanged_skip = _compute_file_diff(
                session=session,
                repo_id=snapshot.repo_id,
                last_indexed_commit=snapshot.last_indexed_commit,
                commit_sha=commit_sha,
                current_files=current_files,
                force_full=force_full,
            )

            if is_unchanged_skip:
                total_repo_edges = _count_repo_edges(session, snapshot.repo_id)
                run = _finalize_index_run(
                    session,
                    snapshot.repo_id,
                    run_id_val,
                    commit_sha=commit_sha,
                    files_scanned=files_scanned,
                    files_changed=0,
                    nodes_upserted=0,
                    total_repo_edges=total_repo_edges,
                    update_commit=False,
                )
                logger.info(
                    "Skipped unchanged repo=%s commit=%s files=%d",
                    snapshot.repo_name,
                    commit_sha[:8],
                    files_scanned,
                )
                return run

            nodes_upserted = _upsert_parsed_files(
                session=session,
                repo_id=snapshot.repo_id,
                repo_name=snapshot.repo_name,
                repo_path=repo_path,
                changed_files=changed_files,
                current_files=current_files,
            )

            # Pass 2: Intra-repo symbol resolution & router mount propagation
            intra_edges = resolve_intra_repo_references(session, snapshot.repo_id, repo_path)
            session.flush()

            # Pass 3: Scoped cross-repo contract stitching
            api_edges = stitch_cross_repo_contracts(session, repo_id=snapshot.repo_id)

            total_repo_edges = _count_repo_edges(session, snapshot.repo_id)
            run = _finalize_index_run(
                session,
                snapshot.repo_id,
                run_id_val,
                commit_sha=commit_sha,
                files_scanned=files_scanned,
                files_changed=len(changed_files),
                nodes_upserted=nodes_upserted,
                total_repo_edges=total_repo_edges,
            )

            logger.info(
                "Indexed repo=%s commit=%s files=%d changed=%d nodes_added=%d intra_edges=%d api_edges=%d",
                snapshot.repo_name,
                commit_sha[:8],
                files_scanned,
                len(changed_files),
                nodes_upserted,
                intra_edges,
                api_edges,
            )
            return run

    except SoftTimeLimitExceeded:
        err = RuntimeError("Indexing exceeded task soft time limit")
        err_text, _ = _record_index_failure(
            session, repo_id, run_id_val, err, decrypted_token
        )
        raise RuntimeError(err_text) from None
    except Exception as exc:
        err_text, was_redacted = _record_index_failure(
            session, repo_id, run_id_val, exc, decrypted_token
        )
        if was_redacted:
            raise RuntimeError(err_text) from None
        raise


def reap_stale_index_runs(session: Session) -> int:
    """Mark timed-out or worker-lost indexing runs as failed so repositories never stay stuck."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    max_age = timedelta(
        seconds=settings.INDEX_TASK_TIME_LIMIT_SECONDS + settings.STALE_RUN_GRACE_SECONDS
    )
    cutoff = now - max_age
    msg = "Indexing run timed out or worker was lost"

    stale_runs = session.execute(
        update(IndexRun)
        .where(
            IndexRun.status.in_(["running", "queued"]),
            IndexRun.started_at < cutoff,
        )
        .values(
            status="failed",
            error_message=msg,
            finished_at=now,
        )
        .returning(IndexRun.repo_id)
    ).all()

    active_repo_subq = (
        select(IndexRun.repo_id)
        .where(IndexRun.status.in_(["running", "queued"]))
        .distinct()
    )
    session.execute(
        update(Repository)
        .where(
            Repository.status == "indexing",
            ~Repository.id.in_(active_repo_subq),
        )
        .values(status="failed", last_error=msg)
    )
    session.commit()
    return len(stale_runs)


def prune_expired_records(session: Session) -> dict[str, int]:
    """Prune expired refresh_tokens and historical index_runs past retention."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    token_cutoff = now - timedelta(days=settings.REFRESH_TOKEN_RETENTION_DAYS)
    run_cutoff = now - timedelta(days=settings.INDEX_RUN_RETENTION_DAYS)
    keep_min = settings.INDEX_RUN_KEEP_MIN_PER_REPO

    token_res = session.execute(
        delete(RefreshToken).where(RefreshToken.expires_at < token_cutoff)
    )
    tokens_deleted = int(token_res.rowcount or 0)

    ranked = (
        select(
            IndexRun.id.label("run_id"),
            IndexRun.started_at.label("started_at"),
            func.row_number()
            .over(partition_by=IndexRun.repo_id, order_by=IndexRun.started_at.desc())
            .label("rn"),
        )
        .subquery()
    )
    old_run_ids = select(ranked.c.run_id).where(
        ranked.c.rn > keep_min,
        ranked.c.started_at < run_cutoff,
    )
    run_res = session.execute(delete(IndexRun).where(IndexRun.id.in_(old_run_ids)))
    runs_deleted = int(run_res.rowcount or 0)

    session.commit()
    return {"refresh_tokens_deleted": tokens_deleted, "index_runs_deleted": runs_deleted}
