from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_secret, redact_secret_text
from app.indexer.contract_linker import stitch_cross_repo_contracts
from app.indexer.git_sync import discover_files_with_hashes, sync_repository
from app.indexer.python_parser import parse_python_file
from app.indexer.resolver import resolve_intra_repo_references
from app.indexer.types import ParseResult
from app.indexer.typescript_parser import parse_typescript_file
from app.models.graph import GraphEdge, GraphNode, UnresolvedReference
from app.models.repository import IndexRun, Repository

logger = logging.getLogger(__name__)

_REPO_INDEX_LOCK_NS = 101


def _repo_lock_key(repo_id: UUID) -> int:
    digest = hashlib.sha256(repo_id.bytes).digest()
    return int.from_bytes(digest[:4], "big", signed=True)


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


def index_repository(
    session: Session,
    repo_id: UUID,
    run_id: UUID | None = None,
    force_full: bool = False,
) -> IndexRun:
    settings = get_settings()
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
    run_id_val = run.id

    decrypted_token: str | None = None
    try:
        session.execute(
            text("SELECT pg_advisory_xact_lock(:ns, :key)"),
            {"ns": _REPO_INDEX_LOCK_NS, "key": _repo_lock_key(repo_id)},
        )
        repo = session.get(Repository, repo_id, populate_existing=True)
        if repo is None:
            raise ValueError(f"Repository {repo_id} not found")
        run = session.get(IndexRun, run_id_val, populate_existing=True)
        if run is None:
            raise ValueError(f"IndexRun {run_id_val} not found")

        decrypted_token = decrypt_secret(repo.auth_token)
        repo_path, commit_sha = sync_repository(
            repo_id=repo.id,
            git_url=repo.git_url,
            default_branch=repo.default_branch,
            auth_token=decrypted_token,
            storage_dir=settings.REPO_STORAGE_DIR,
        )
        run.commit_sha = commit_sha

        current_files = discover_files_with_hashes(repo_path)
        run.files_scanned = len(current_files)

        # Load existing file blob hashes
        existing_rows = session.execute(
            select(GraphNode.file_path, GraphNode.blob_sha).where(
                GraphNode.repo_id == repo.id,
                GraphNode.node_type == "file",
            )
        ).all()
        existing_hashes: dict[str, str] = {row[0]: row[1] for row in existing_rows}

        if force_full:
            session.execute(delete(GraphNode).where(GraphNode.repo_id == repo.id))
            session.flush()
            changed_files = list(current_files.keys())
            removed_files: list[str] = []
        else:
            removed_files = [fp for fp in existing_hashes if fp not in current_files]
            changed_files = [
                fp for fp, sha in current_files.items() if existing_hashes.get(fp) != sha
            ]

            if (
                repo.last_indexed_commit == commit_sha
                and not changed_files
                and not removed_files
                and existing_hashes
            ):
                total_repo_edges = session.scalar(
                    select(func.count(GraphEdge.id)).where(
                        GraphEdge.source_node_id.in_(
                            select(GraphNode.id).where(GraphNode.repo_id == repo.id)
                        )
                    )
                ) or 0
                repo.status = "ready"
                repo.last_error = None
                run.files_changed = 0
                run.nodes_upserted = 0
                run.edges_created = int(total_repo_edges)
                run.status = "succeeded"
                run.finished_at = datetime.now(timezone.utc)
                session.commit()
                logger.info(
                    "Skipped unchanged repo=%s commit=%s files=%d",
                    repo.name,
                    commit_sha[:8],
                    run.files_scanned,
                )
                return run

            stale_files = removed_files + [fp for fp in changed_files if fp in existing_hashes]
            if stale_files:
                session.execute(
                    delete(GraphNode).where(
                        GraphNode.repo_id == repo.id,
                        GraphNode.file_path.in_(stale_files),
                    )
                )
                session.flush()

        run.files_changed = len(changed_files)

        # Pass 1: Parse only new/modified files
        qname_to_node: dict[str, GraphNode] = {}
        pending_refs = []
        nodes_upserted = 0
        repo_root = repo_path.resolve()

        for rel_path in changed_files:
            full_path = repo_path / rel_path
            if full_path.is_symlink() or not full_path.resolve().is_relative_to(repo_root):
                logger.warning("Skipping unsafe path outside repository root: %s", rel_path)
                continue
            try:
                source_bytes = full_path.read_bytes()
            except OSError as exc:
                logger.warning("Failed reading %s: %s", full_path, exc)
                continue

            parsed = _parse_file(
                repo_name=repo.name,
                rel_path=rel_path,
                source_bytes=source_bytes,
                blob_sha=current_files[rel_path],
            )
            for pnode in parsed.nodes:
                if pnode.qualified_name in qname_to_node:
                    continue
                db_node = GraphNode(
                    repo_id=repo.id,
                    node_type=pnode.node_type,
                    name=pnode.name[:255],
                    qualified_name=pnode.qualified_name,
                    file_path=pnode.file_path,
                    language=pnode.language,
                    start_line=pnode.start_line,
                    end_line=pnode.end_line,
                    signature=pnode.signature,
                    normalized_route=pnode.normalized_route[:255] if pnode.normalized_route else None,
                    blob_sha=pnode.blob_sha,
                    metadata_=pnode.metadata,
                )
                session.add(db_node)
                qname_to_node[pnode.qualified_name] = db_node
                nodes_upserted += 1

            pending_refs.extend(parsed.references)

        session.flush()

        for pref in pending_refs:
            src_node = qname_to_node.get(pref.source_qualified_name)
            if src_node is None:
                continue
            session.add(
                UnresolvedReference(
                    repo_id=repo.id,
                    source_node_id=src_node.id,
                    ref_type=pref.ref_type,
                    raw_target=pref.raw_target,
                    http_method=pref.http_method,
                    normalized_route=pref.normalized_route[:255] if pref.normalized_route else None,
                    call_site_line=pref.call_site_line,
                    metadata_=pref.metadata,
                )
            )
        session.flush()

        # Pass 2: Intra-repo symbol resolution & router mount propagation
        intra_edges = resolve_intra_repo_references(session, repo.id, repo_path)
        session.flush()

        # Pass 3: Scoped cross-repo contract stitching
        api_edges = stitch_cross_repo_contracts(session, repo_id=repo.id)

        total_repo_edges = session.scalar(
            select(func.count(GraphEdge.id)).where(
                GraphEdge.source_node_id.in_(
                    select(GraphNode.id).where(GraphNode.repo_id == repo.id)
                )
            )
        ) or 0

        repo.last_indexed_commit = commit_sha
        repo.status = "ready"
        repo.last_error = None

        run.nodes_upserted = nodes_upserted
        run.edges_created = int(total_repo_edges)
        run.status = "succeeded"
        run.finished_at = datetime.now(timezone.utc)
        session.commit()

        logger.info(
            "Indexed repo=%s commit=%s files=%d changed=%d nodes_added=%d intra_edges=%d api_edges=%d",
            repo.name,
            commit_sha[:8],
            run.files_scanned,
            run.files_changed,
            nodes_upserted,
            intra_edges,
            api_edges,
        )
        return run

    except Exception as exc:
        session.rollback()
        raw_err = str(exc)
        sanitized = redact_secret_text(raw_err, [decrypted_token])
        err_text = sanitized[:2000]
        logger.error("Indexing failed for repository %s: %s", repo_id, err_text)
        repo_row = session.get(Repository, repo_id)
        if repo_row is not None:
            repo_row.status = "failed"
            repo_row.last_error = err_text
        run_row = session.get(IndexRun, run_id_val)
        if run_row is not None:
            run_row.status = "failed"
            run_row.error_message = err_text
            run_row.finished_at = datetime.now(timezone.utc)
        session.commit()
        if sanitized != raw_err:
            raise RuntimeError(err_text) from None
        raise
