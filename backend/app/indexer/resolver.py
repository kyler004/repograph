from __future__ import annotations

import json
import posixpath
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.indexer.route_normalizer import join_route_prefix, normalize_path
from app.models.graph import GraphEdge, GraphNode, UnresolvedReference

_TS_EXTENSIONS = ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js", "/index.jsx")
_JSONC_LINE_COMMENT_RE = re.compile(r"//.*?$", re.MULTILINE)
_JSONC_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def _load_tsconfig_paths(repo_path: Path) -> tuple[str, dict[str, list[str]]]:
    for cfg_name in ("tsconfig.json", "jsconfig.json"):
        cfg_file = repo_path / cfg_name
        if not cfg_file.is_file():
            continue
        try:
            raw = cfg_file.read_text(encoding="utf-8", errors="replace")
            cleaned = _JSONC_BLOCK_COMMENT_RE.sub("", raw)
            cleaned = _JSONC_LINE_COMMENT_RE.sub("", cleaned)
            # Remove trailing commas before } or ]
            cleaned = re.sub(r",(\s*[}\]])", r"\1", cleaned)
            data = json.loads(cleaned)
            compiler_opts = data.get("compilerOptions", {}) or {}
            base_url = (compiler_opts.get("baseUrl") or ".").strip().lstrip("./")
            paths = compiler_opts.get("paths") or {}
            if isinstance(paths, dict):
                return base_url, paths
        except Exception:
            continue
    return "", {}


def _resolve_ts_import(
    source_file: str,
    raw_target: str,
    file_set: set[str],
    base_url: str,
    ts_paths: dict[str, list[str]],
) -> str | None:
    candidates: list[str] = []
    source_dir = posixpath.dirname(source_file)

    if raw_target.startswith("."):
        joined = posixpath.normpath(posixpath.join(source_dir, raw_target))
        candidates.append(joined)
    else:
        # Check tsconfig paths e.g. "@/*": ["src/*"]
        matched_alias = False
        for pattern, targets in ts_paths.items():
            if "*" in pattern:
                prefix, suffix = pattern.split("*", 1)
                if raw_target.startswith(prefix) and raw_target.endswith(suffix):
                    wildcard = raw_target[len(prefix) : len(raw_target) - len(suffix) if suffix else None]
                    for tgt in targets:
                        mapped = tgt.replace("*", wildcard)
                        if base_url:
                            mapped = posixpath.normpath(posixpath.join(base_url, mapped))
                        else:
                            mapped = posixpath.normpath(mapped)
                        candidates.append(mapped.lstrip("./"))
                        matched_alias = True
            elif raw_target == pattern:
                for tgt in targets:
                    mapped = posixpath.normpath(posixpath.join(base_url, tgt) if base_url else tgt)
                    candidates.append(mapped.lstrip("./"))
                    matched_alias = True
        if not matched_alias and base_url:
            candidates.append(posixpath.normpath(posixpath.join(base_url, raw_target)).lstrip("./"))
        elif not matched_alias:
            candidates.append(raw_target.lstrip("./"))

    for cand in candidates:
        for ext in _TS_EXTENSIONS:
            probe = f"{cand}{ext}" if not cand.endswith(ext) else cand
            if probe in file_set:
                return probe
    return None


def _build_python_module_map(file_set: set[str]) -> dict[str, str]:
    mod_map: dict[str, str] = {}
    for rel_path in file_set:
        if not rel_path.endswith(".py"):
            continue
        if rel_path.endswith("/__init__.py"):
            mod = rel_path[: -len("/__init__.py")].replace("/", ".")
            mod_map[mod] = rel_path
        elif rel_path == "__init__.py":
            mod_map[""] = rel_path
        else:
            mod = rel_path[: -len(".py")].replace("/", ".")
            mod_map[mod] = rel_path
        # Also map without leading src. if src/ layout is used
        if rel_path.startswith("src/"):
            trimmed = rel_path[len("src/") :]
            if trimmed.endswith("/__init__.py"):
                mod_map.setdefault(trimmed[: -len("/__init__.py")].replace("/", "."), rel_path)
            else:
                mod_map.setdefault(trimmed[: -len(".py")].replace("/", "."), rel_path)
    return mod_map


def _resolve_python_import(
    source_file: str,
    raw_target: str,
    py_mod_map: dict[str, str],
) -> tuple[str | None, str]:
    """Return (resolved_file_path, base_module_name)."""
    if raw_target.startswith("."):
        dots = len(raw_target) - len(raw_target.lstrip("."))
        remainder = raw_target[dots:]
        parts = posixpath.dirname(source_file).split("/") if posixpath.dirname(source_file) else []
        up = max(0, dots - 1)
        if up > 0:
            parts = parts[: max(0, len(parts) - up)]
        base_pkg = ".".join([p for p in parts if p])
        full_mod = f"{base_pkg}.{remainder}".strip(".") if remainder else base_pkg
        return py_mod_map.get(full_mod), full_mod

    if raw_target in py_mod_map:
        return py_mod_map[raw_target], raw_target

    # Fallback: strip progressive leading segments in case package root is nested
    parts = raw_target.split(".")
    for idx in range(1, len(parts)):
        sub = ".".join(parts[idx:])
        if sub in py_mod_map:
            return py_mod_map[sub], sub
    return None, raw_target


def resolve_intra_repo_references(
    session: Session,
    repo_id: UUID,
    repo_path: Path,
) -> int:
    # Clear existing intra-repo edges so re-resolution stays consistent after partial updates
    repo_node_ids_subq = select(GraphNode.id).where(GraphNode.repo_id == repo_id)
    session.execute(
        delete(GraphEdge).where(
            GraphEdge.is_cross_repo.is_(False),
            GraphEdge.edge_type.in_(["IMPORTS", "INHERITS", "CALLS"]),
            GraphEdge.source_node_id.in_(repo_node_ids_subq),
        )
    )

    nodes: list[GraphNode] = list(
        session.scalars(select(GraphNode).where(GraphNode.repo_id == repo_id)).all()
    )
    if not nodes:
        return 0

    refs: list[UnresolvedReference] = list(
        session.scalars(
            select(UnresolvedReference).where(
                UnresolvedReference.repo_id == repo_id,
                UnresolvedReference.ref_type.in_(["IMPORT", "INHERIT", "CALL"]),
            )
        ).all()
    )

    nodes_by_id: dict[UUID, GraphNode] = {n.id: n for n in nodes}
    file_nodes: dict[str, GraphNode] = {n.file_path: n for n in nodes if n.node_type == "file"}
    file_set = set(file_nodes.keys())

    # Symbol lookup tables
    symbols_by_file_name: dict[tuple[str, str], list[GraphNode]] = defaultdict(list)
    symbols_by_name: dict[str, list[GraphNode]] = defaultdict(list)
    endpoints_by_file: dict[str, list[GraphNode]] = defaultdict(list)
    exported_default_by_file: dict[str, list[GraphNode]] = defaultdict(list)

    for n in nodes:
        if n.node_type == "file":
            continue
        symbols_by_file_name[(n.file_path, n.name)].append(n)
        symbols_by_name[n.name].append(n)
        if n.node_type == "api_endpoint":
            endpoints_by_file[n.file_path].append(n)
        if n.metadata_.get("is_exported"):
            exported_default_by_file[n.file_path].append(n)

    base_url, ts_paths = _load_tsconfig_paths(repo_path)
    py_mod_map = _build_python_module_map(file_set)

    # Track per-file import bindings
    file_imported_files: dict[str, set[str]] = defaultdict(set)
    # file_symbol_bindings[src_file][local_alias] = (target_file, original_symbol_name_or_star)
    file_symbol_bindings: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)

    edges_to_insert: dict[tuple[UUID, UUID, str, int | None], dict[str, Any]] = {}

    def _queue_edge(
        src_id: UUID,
        tgt_id: UUID,
        edge_type: str,
        call_site_line: int | None,
        confidence: Decimal = Decimal("1.00"),
        metadata: dict[str, Any] | None = None,
    ) -> None:
        if src_id == tgt_id:
            return
        key = (src_id, tgt_id, edge_type, call_site_line)
        if key not in edges_to_insert:
            edges_to_insert[key] = {
                "source_node_id": src_id,
                "target_node_id": tgt_id,
                "edge_type": edge_type,
                "is_cross_repo": False,
                "call_site_line": call_site_line,
                "confidence": confidence,
                "metadata": metadata or {},
            }

    # Step 1: Resolve IMPORT references
    for ref in refs:
        if ref.ref_type != "IMPORT":
            continue
        src_node = nodes_by_id.get(ref.source_node_id)
        if src_node is None:
            continue
        src_file = src_node.file_path
        meta = ref.metadata_ or {}
        symbols = meta.get("symbols") or []

        if src_node.language == "python":
            target_file, base_mod = _resolve_python_import(src_file, ref.raw_target, py_mod_map)
            kind = meta.get("kind", "from")
            if kind == "module":
                alias = meta.get("alias") or ref.raw_target.split(".")[0]
                if target_file:
                    file_imported_files[src_file].add(target_file)
                    file_symbol_bindings[src_file][alias] = (target_file, "*")
                    tgt_fnode = file_nodes.get(target_file)
                    if tgt_fnode:
                        _queue_edge(src_node.id, tgt_fnode.id, "IMPORTS", ref.call_site_line)
            else:
                if target_file:
                    file_imported_files[src_file].add(target_file)
                    tgt_fnode = file_nodes.get(target_file)
                    if tgt_fnode:
                        _queue_edge(src_node.id, tgt_fnode.id, "IMPORTS", ref.call_site_line)
                for sym in symbols:
                    sym_name = sym.get("name", "")
                    sym_alias = sym.get("alias") or sym_name
                    if not sym_name:
                        continue
                    # Handle `from app.routes import invoices` where invoices is a submodule file
                    submod_file = py_mod_map.get(f"{base_mod}.{sym_name}".strip("."))
                    if submod_file:
                        file_imported_files[src_file].add(submod_file)
                        file_symbol_bindings[src_file][sym_alias] = (submod_file, "*")
                        sub_fnode = file_nodes.get(submod_file)
                        if sub_fnode:
                            _queue_edge(src_node.id, sub_fnode.id, "IMPORTS", ref.call_site_line)
                    elif target_file:
                        file_symbol_bindings[src_file][sym_alias] = (target_file, sym_name)
        else:
            target_file = _resolve_ts_import(src_file, ref.raw_target, file_set, base_url, ts_paths)
            if target_file:
                file_imported_files[src_file].add(target_file)
                tgt_fnode = file_nodes.get(target_file)
                if tgt_fnode:
                    _queue_edge(src_node.id, tgt_fnode.id, "IMPORTS", ref.call_site_line)
                for sym in symbols:
                    sym_name = sym.get("name", "")
                    sym_alias = sym.get("alias") or sym_name
                    if sym_name and sym_alias:
                        file_symbol_bindings[src_file][sym_alias] = (target_file, sym_name)

    # Step 2: Propagate router mount prefixes (include_router / register_blueprint / app.use)
    mounted_prefixes_by_file: dict[str, list[str]] = defaultdict(list)
    for fpath, fnode in file_nodes.items():
        mounts = (fnode.metadata_ or {}).get("router_mounts") or []
        bindings = file_symbol_bindings.get(fpath, {})
        for mount in mounts:
            router_expr = (mount.get("router_expr") or "").strip()
            prefix = (mount.get("prefix") or "").strip()
            if not router_expr or not prefix:
                continue
            root_ident = router_expr.split(".")[0].strip()
            binding = bindings.get(root_ident)
            if binding:
                target_file, _ = binding
                if prefix not in mounted_prefixes_by_file[target_file]:
                    mounted_prefixes_by_file[target_file].append(prefix)

    # Apply prefixes idempotently using base_normalized_path
    for fpath, ep_list in endpoints_by_file.items():
        prefixes = mounted_prefixes_by_file.get(fpath, [])
        mount_prefix = prefixes[0] if prefixes else ""
        for ep in ep_list:
            ep_meta = dict(ep.metadata_ or {})
            base_path = ep_meta.get("base_normalized_path")
            method = ep_meta.get("http_method") or "GET"
            if not base_path and ep.normalized_route:
                parts = ep.normalized_route.split(" ", 1)
                if len(parts) == 2:
                    method, base_path = parts[0], parts[1]
                    ep_meta["base_normalized_path"] = base_path
            if base_path:
                full_path = join_route_prefix(mount_prefix, base_path) if mount_prefix else base_path
                ep.normalized_route = f"{method} {normalize_path(full_path)}"
                ep_meta["mounted_prefix"] = mount_prefix
                ep.metadata_ = ep_meta

    # Step 3: Resolve INHERIT and CALL references
    def _find_in_file(fpath: str, sym_name: str, prefer_types: set[str] | None = None) -> GraphNode | None:
        cands = symbols_by_file_name.get((fpath, sym_name), [])
        if prefer_types:
            filtered = [c for c in cands if c.node_type in prefer_types]
            if filtered:
                return filtered[0]
        if cands:
            return cands[0]
        if sym_name == "default":
            exported = exported_default_by_file.get(fpath, [])
            if exported:
                return exported[0]
        return None

    for ref in refs:
        if ref.ref_type not in ("INHERIT", "CALL"):
            continue
        src_node = nodes_by_id.get(ref.source_node_id)
        if src_node is None:
            continue
        src_file = src_node.file_path
        bindings = file_symbol_bindings.get(src_file, {})
        imported_files = file_imported_files.get(src_file, set())
        raw = ref.raw_target.strip()
        if not raw:
            continue

        prefer_types = {"class"} if ref.ref_type == "INHERIT" else None
        target_node: GraphNode | None = None

        if "." in raw:
            parts = raw.split(".")
            head = parts[0]
            tail = parts[-1]
            # Handle self.method() / this.method() inside a class
            if head in ("self", "this"):
                cls_name = (src_node.metadata_ or {}).get("class_name")
                if cls_name:
                    target_node = _find_in_file(src_file, f"{cls_name}.{tail}", prefer_types)
            # Handle module_or_symbol.member()
            if target_node is None and head in bindings:
                tgt_file, orig_sym = bindings[head]
                if orig_sym == "*":
                    target_node = _find_in_file(tgt_file, tail, prefer_types)
                    if target_node is None and len(parts) >= 2:
                        target_node = _find_in_file(tgt_file, ".".join(parts[1:]), prefer_types)
                else:
                    target_node = _find_in_file(tgt_file, f"{orig_sym}.{tail}", prefer_types)
                    if target_node is None:
                        target_node = _find_in_file(tgt_file, tail, prefer_types)
            # Handle imported ClassName.method or file-local ClassName.method
            if target_node is None:
                target_node = _find_in_file(src_file, raw, prefer_types)
            if target_node is None:
                for imp_f in imported_files:
                    target_node = _find_in_file(imp_f, raw, prefer_types) or _find_in_file(
                        imp_f, tail, prefer_types
                    )
                    if target_node is not None:
                        break
        else:
            # 1. Explicit import binding
            if raw in bindings:
                tgt_file, orig_sym = bindings[raw]
                if orig_sym != "*":
                    target_node = _find_in_file(tgt_file, orig_sym, prefer_types)
                if target_node is None:
                    target_node = _find_in_file(tgt_file, raw, prefer_types)
            # 2. Same file symbol
            if target_node is None:
                target_node = _find_in_file(src_file, raw, prefer_types)
            # 3. Imported files
            if target_node is None:
                for imp_f in imported_files:
                    target_node = _find_in_file(imp_f, raw, prefer_types)
                    if target_node is not None:
                        break
            # 4. Unique repo-wide match (e.g. barrel exports or global helpers)
            if target_node is None:
                repo_matches = symbols_by_name.get(raw, [])
                if prefer_types:
                    repo_matches = [m for m in repo_matches if m.node_type in prefer_types]
                if len(repo_matches) == 1:
                    target_node = repo_matches[0]

        if target_node is not None:
            edge_type = "INHERITS" if ref.ref_type == "INHERIT" else "CALLS"
            _queue_edge(src_node.id, target_node.id, edge_type, ref.call_site_line)

    if not edges_to_insert:
        return 0

    rows = list(edges_to_insert.values())
    chunk_size = 1000
    for idx in range(0, len(rows), chunk_size):
        chunk = rows[idx : idx + chunk_size]
        stmt = pg_insert(GraphEdge).values(chunk).on_conflict_do_nothing(
            constraint="uq_graph_edges_src_tgt_type_line"
        )
        session.execute(stmt)
    return len(rows)
