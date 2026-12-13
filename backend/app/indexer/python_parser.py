from __future__ import annotations

import threading
from typing import Any

import tree_sitter_python as tspython
from tree_sitter import Language, Node, Parser

from app.indexer.route_normalizer import join_route_prefix, normalize_path, normalize_route, strip_quotes
from app.indexer.types import ParsedNode, ParsedReference, ParseResult

PY_LANGUAGE = Language(tspython.language())
_THREAD_LOCAL = threading.local()


def _get_python_parser() -> Parser:
    parser = getattr(_THREAD_LOCAL, "py_parser", None)
    if parser is None:
        parser = Parser(PY_LANGUAGE)
        _THREAD_LOCAL.py_parser = parser
    return parser


_HTTP_DECORATOR_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
_GENERIC_ROUTE_METHODS = {"route", "api_route"}
_HTTP_CLIENT_OBJECTS = {"requests", "httpx", "aiohttp", "client", "http_client", "session"}


def _node_text(node: Node | None, source_bytes: bytes) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_string_literal(node: Node | None, source_bytes: bytes) -> str | None:
    if node is None:
        return None
    if node.type == "string":
        # Check for interpolation (f-string): reconstruct ${expr} for path normalization
        parts: list[str] = []
        has_interpolation = False
        for child in node.children:
            if child.type == "string_content":
                parts.append(_node_text(child, source_bytes))
            elif child.type == "interpolation":
                has_interpolation = True
                parts.append("${param}")
        if has_interpolation:
            return "".join(parts)
        raw = _node_text(node, source_bytes).strip()
        for prefix in ("f", "F", "r", "R", "u", "U", "fr", "rf", "FR", "RF"):
            if raw.startswith(prefix) and len(raw) > len(prefix) and raw[len(prefix)] in ("'", '"'):
                raw = raw[len(prefix) :]
                break
        if raw.startswith(('"""', "'''")) and len(raw) >= 6:
            return raw[3:-3]
        return strip_quotes(raw)
    return None


def _extract_string_list(node: Node | None, source_bytes: bytes) -> list[str]:
    if node is None:
        return []
    if node.type in ("list", "tuple", "set"):
        out: list[str] = []
        for child in node.children:
            val = _extract_string_literal(child, source_bytes)
            if val is not None:
                out.append(val)
        return out
    single = _extract_string_literal(node, source_bytes)
    return [single] if single is not None else []


def _parse_call_args(call_node: Node, source_bytes: bytes) -> tuple[list[Node], dict[str, Node]]:
    args_node = call_node.child_by_field_name("arguments")
    positional: list[Node] = []
    keyword: dict[str, Node] = {}
    if args_node is None:
        return positional, keyword
    for child in args_node.children:
        if child.type in ("(", ")", ","):
            continue
        if child.type == "keyword_argument":
            k_node = child.child_by_field_name("name")
            v_node = child.child_by_field_name("value")
            if k_node is not None and v_node is not None:
                keyword[_node_text(k_node, source_bytes)] = v_node
        else:
            positional.append(child)
    return positional, keyword


def _extract_signature(func_node: Node, source_bytes: bytes) -> str:
    text = _node_text(func_node, source_bytes)
    lines = text.splitlines()
    if not lines:
        return ""
    header_parts: list[str] = []
    for line in lines[:6]:
        stripped = line.strip()
        header_parts.append(stripped)
        if stripped.endswith(":"):
            break
    sig = " ".join(header_parts)
    if len(sig) > 300:
        sig = sig[:297] + "..."
    return sig


def _extract_route_from_decorator(
    decorator_node: Node,
    source_bytes: bytes,
    router_vars: dict[str, str],
) -> list[tuple[str, str, str, str]]:
    """Return list of (http_method, raw_path, joined_path, router_var)."""
    expr = None
    for child in decorator_node.children:
        if child.type != "@":
            expr = child
            break
    if expr is None or expr.type != "call":
        return []

    func_node = expr.child_by_field_name("function")
    if func_node is None or func_node.type != "attribute":
        return []

    obj_name = _node_text(func_node.child_by_field_name("object"), source_bytes)
    attr_name = _node_text(func_node.child_by_field_name("attribute"), source_bytes)
    attr_lower = attr_name.lower()

    if attr_lower not in _HTTP_DECORATOR_METHODS and attr_lower not in _GENERIC_ROUTE_METHODS:
        return []

    positional, keyword = _parse_call_args(expr, source_bytes)
    path_node = keyword.get("path") or keyword.get("rule") or (positional[0] if positional else None)
    raw_path = _extract_string_literal(path_node, source_bytes)
    if raw_path is None:
        return []

    local_prefix = router_vars.get(obj_name, "")
    joined_path = join_route_prefix(local_prefix, raw_path)

    if attr_lower in _HTTP_DECORATOR_METHODS:
        return [(attr_lower.upper(), raw_path, joined_path, obj_name)]

    methods_node = keyword.get("methods")
    methods = [m.upper() for m in _extract_string_list(methods_node, source_bytes)] or ["GET"]
    return [(m, raw_path, joined_path, obj_name) for m in methods]


def parse_python_file(
    repo_name: str,
    rel_path: str,
    source_bytes: bytes,
    blob_sha: str,
) -> ParseResult:
    parser = _get_python_parser()
    tree = parser.parse(source_bytes)
    root = tree.root_node

    lines_count = max(1, len(source_bytes.splitlines()))
    file_qname = f"{repo_name}:{rel_path}"

    result = ParseResult()
    router_vars: dict[str, str] = {}
    router_mounts: list[dict[str, Any]] = []
    explicit_all: set[str] | None = None

    # Pre-scan module top-level assignments for __all__, APIRouter(prefix=...), Blueprint(..., url_prefix=...)
    for child in root.children:
        stmt = child
        if stmt.type == "expression_statement" and stmt.children:
            stmt = stmt.children[0]
        if stmt.type == "assignment":
            left_text = _node_text(stmt.child_by_field_name("left"), source_bytes).strip()
            right_node = stmt.child_by_field_name("right")
            if left_text == "__all__" and right_node is not None:
                names = _extract_string_list(right_node, source_bytes)
                if names:
                    explicit_all = set(names)
            elif right_node is not None and right_node.type == "call":
                callee = _node_text(right_node.child_by_field_name("function"), source_bytes)
                if callee.endswith(("APIRouter", "Blueprint")):
                    _, kw = _parse_call_args(right_node, source_bytes)
                    prefix_node = kw.get("prefix") or kw.get("url_prefix")
                    prefix_val = _extract_string_literal(prefix_node, source_bytes) or ""
                    router_vars[left_text] = prefix_val
        elif stmt.type == "call":
            callee = _node_text(stmt.child_by_field_name("function"), source_bytes)
            if callee.endswith((".include_router", ".register_blueprint")):
                pos, kw = _parse_call_args(stmt, source_bytes)
                if pos:
                    router_expr = _node_text(pos[0], source_bytes).strip()
                    prefix_node = kw.get("prefix") or kw.get("url_prefix")
                    prefix_val = _extract_string_literal(prefix_node, source_bytes) or ""
                    router_mounts.append({"router_expr": router_expr, "prefix": prefix_val})

    # Also catch include_router inside helper functions (e.g. create_app) iteratively
    mount_stack: list[Node] = [root]
    while mount_stack:
        cur = mount_stack.pop()
        if cur.type == "call":
            callee = _node_text(cur.child_by_field_name("function"), source_bytes)
            if callee.endswith((".include_router", ".register_blueprint")):
                pos, kw = _parse_call_args(cur, source_bytes)
                if pos:
                    router_expr = _node_text(pos[0], source_bytes).strip()
                    prefix_node = kw.get("prefix") or kw.get("url_prefix")
                    prefix_val = _extract_string_literal(prefix_node, source_bytes) or ""
                    entry = {"router_expr": router_expr, "prefix": prefix_val}
                    if entry not in router_mounts:
                        router_mounts.append(entry)
        if cur.children:
            mount_stack.extend(reversed(cur.children))

    file_node = ParsedNode(
        node_type="file",
        name=rel_path.rsplit("/", 1)[-1],
        qualified_name=file_qname,
        file_path=rel_path,
        language="python",
        start_line=1,
        end_line=lines_count,
        blob_sha=blob_sha,
        signature=rel_path,
        metadata={
            "router_vars": router_vars,
            "router_mounts": router_mounts,
            "is_exported": True,
        },
    )
    result.nodes.append(file_node)

    def _collect_calls(start_node: Node, owner_qname: str) -> None:
        stack: list[Node] = [start_node]
        while stack:
            node = stack.pop()
            if node.type == "class_definition":
                continue
            if owner_qname == file_qname and node.type in (
                "function_definition",
                "decorated_definition",
            ):
                continue
            if node.type == "call":
                func_node = node.child_by_field_name("function")
                callee = _node_text(func_node, source_bytes).strip()
                line_no = node.start_point[0] + 1
                if callee:
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=owner_qname,
                            ref_type="CALL",
                            raw_target=callee,
                            call_site_line=line_no,
                        )
                    )
                # Detect Python HTTP client calls
                if func_node is not None and func_node.type == "attribute":
                    obj_text = _node_text(
                        func_node.child_by_field_name("object"), source_bytes
                    ).strip()
                    method_text = (
                        _node_text(func_node.child_by_field_name("attribute"), source_bytes)
                        .strip()
                        .lower()
                    )
                    obj_root = obj_text.split(".")[-1].lower()
                    if method_text in _HTTP_DECORATOR_METHODS and (
                        obj_root in _HTTP_CLIENT_OBJECTS
                        or "client" in obj_root
                        or "http" in obj_root
                    ):
                        pos, kw = _parse_call_args(node, source_bytes)
                        url_node = kw.get("url") or (pos[0] if pos else None)
                        raw_url = _extract_string_literal(url_node, source_bytes)
                        if raw_url:
                            result.references.append(
                                ParsedReference(
                                    source_qualified_name=owner_qname,
                                    ref_type="HTTP_CALL",
                                    raw_target=raw_url,
                                    http_method=method_text.upper(),
                                    normalized_route=normalize_route(method_text.upper(), raw_url),
                                    call_site_line=line_no,
                                )
                            )
            if node.children:
                stack.extend(reversed(node.children))

    def _visit_imports(node: Node) -> None:
        line_no = node.start_point[0] + 1
        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    mod = _node_text(child, source_bytes)
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=file_qname,
                            ref_type="IMPORT",
                            raw_target=mod,
                            call_site_line=line_no,
                            metadata={"kind": "module", "alias": mod.split(".")[0], "symbols": []},
                        )
                    )
                elif child.type == "aliased_import":
                    mod = _node_text(child.child_by_field_name("name"), source_bytes)
                    alias = _node_text(child.child_by_field_name("alias"), source_bytes)
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=file_qname,
                            ref_type="IMPORT",
                            raw_target=mod,
                            call_site_line=line_no,
                            metadata={"kind": "module", "alias": alias or mod, "symbols": []},
                        )
                    )
        elif node.type == "import_from_statement":
            mod_node = node.child_by_field_name("module_name")
            mod_name = _node_text(mod_node, source_bytes)
            imported_symbols: list[dict[str, str]] = []
            # In tree-sitter-python, imported items appear after 'import' keyword
            seen_import_kw = False
            for child in node.children:
                if child.type == "import":
                    seen_import_kw = True
                    continue
                if not seen_import_kw:
                    continue
                if child.type == "dotted_name":
                    sym = _node_text(child, source_bytes)
                    imported_symbols.append({"name": sym, "alias": sym})
                elif child.type == "aliased_import":
                    sym = _node_text(child.child_by_field_name("name"), source_bytes)
                    alias = _node_text(child.child_by_field_name("alias"), source_bytes)
                    imported_symbols.append({"name": sym, "alias": alias or sym})
            if mod_name:
                result.references.append(
                    ParsedReference(
                        source_qualified_name=file_qname,
                        ref_type="IMPORT",
                        raw_target=mod_name,
                        call_site_line=line_no,
                        metadata={"kind": "from", "symbols": imported_symbols},
                    )
                )

    def _visit_function(
        func_node: Node,
        decorators: list[Node],
        class_name: str | None = None,
    ) -> None:
        name = _node_text(func_node.child_by_field_name("name"), source_bytes).strip()
        if not name:
            return
        start_line = (decorators[0].start_point[0] + 1) if decorators else (func_node.start_point[0] + 1)
        end_line = func_node.end_point[0] + 1
        sig = _extract_signature(func_node, source_bytes)

        route_defs: list[tuple[str, str, str, str]] = []
        for dec in decorators:
            route_defs.extend(_extract_route_from_decorator(dec, source_bytes, router_vars))

        if route_defs and class_name is None:
            for idx, (method, raw_path, joined_path, router_var) in enumerate(route_defs):
                qname = (
                    f"{file_qname}:{name}"
                    if idx == 0
                    else f"{file_qname}:{name}[{method}]"
                )
                base_norm_path = normalize_path(joined_path)
                result.nodes.append(
                    ParsedNode(
                        node_type="api_endpoint",
                        name=name if idx == 0 else f"{name} [{method}]",
                        qualified_name=qname,
                        file_path=rel_path,
                        language="python",
                        start_line=start_line,
                        end_line=end_line,
                        blob_sha=blob_sha,
                        signature=sig,
                        normalized_route=normalize_route(method, joined_path),
                        metadata={
                            "raw_route": raw_path,
                            "base_normalized_path": base_norm_path,
                            "http_method": method,
                            "router_var": router_var,
                            "is_exported": True,
                        },
                    )
                )
                body = func_node.child_by_field_name("body")
                if body is not None and idx == 0:
                    _collect_calls(body, qname)
        else:
            qname = f"{file_qname}:{class_name}.{name}" if class_name else f"{file_qname}:{name}"
            if explicit_all is not None and class_name is None:
                is_exported = name in explicit_all
            elif name.startswith("__") and name.endswith("__"):
                is_exported = True
            else:
                is_exported = not name.startswith("_")

            result.nodes.append(
                ParsedNode(
                    node_type="function",
                    name=f"{class_name}.{name}" if class_name else name,
                    qualified_name=qname,
                    file_path=rel_path,
                    language="python",
                    start_line=start_line,
                    end_line=end_line,
                    blob_sha=blob_sha,
                    signature=sig,
                    metadata={
                        "class_name": class_name,
                        "is_exported": is_exported,
                    },
                )
            )
            body = func_node.child_by_field_name("body")
            if body is not None:
                _collect_calls(body, qname)

    def _visit_class(class_node: Node, decorators: list[Node]) -> None:
        name = _node_text(class_node.child_by_field_name("name"), source_bytes).strip()
        if not name:
            return
        start_line = (decorators[0].start_point[0] + 1) if decorators else (class_node.start_point[0] + 1)
        end_line = class_node.end_point[0] + 1
        class_qname = f"{file_qname}:{name}"

        header_line = _node_text(class_node, source_bytes).splitlines()[0].strip()
        is_exported = (name in explicit_all) if explicit_all is not None else (not name.startswith("_"))

        result.nodes.append(
            ParsedNode(
                node_type="class",
                name=name,
                qualified_name=class_qname,
                file_path=rel_path,
                language="python",
                start_line=start_line,
                end_line=end_line,
                blob_sha=blob_sha,
                signature=header_line,
                metadata={"is_exported": is_exported},
            )
        )

        # Base classes (inheritance)
        superclasses = class_node.child_by_field_name("superclasses")
        if superclasses is not None:
            for arg in superclasses.children:
                if arg.type in ("(", ")", ","):
                    continue
                if arg.type == "keyword_argument":
                    continue
                base_name = _node_text(arg, source_bytes).strip()
                if base_name:
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=class_qname,
                            ref_type="INHERIT",
                            raw_target=base_name,
                            call_site_line=arg.start_point[0] + 1,
                        )
                    )

        body = class_node.child_by_field_name("body")
        if body is not None:
            for item in body.children:
                if item.type == "decorated_definition":
                    sub_decs = [c for c in item.children if c.type == "decorator"]
                    sub_def = item.child_by_field_name("definition")
                    if sub_def is not None and sub_def.type == "function_definition":
                        _visit_function(sub_def, sub_decs, class_name=name)
                elif item.type == "function_definition":
                    _visit_function(item, [], class_name=name)

    for child in root.children:
        if child.type in ("import_statement", "import_from_statement"):
            _visit_imports(child)
        elif child.type == "decorated_definition":
            decs = [c for c in child.children if c.type == "decorator"]
            defn = child.child_by_field_name("definition")
            if defn is not None:
                if defn.type == "function_definition":
                    _visit_function(defn, decs)
                elif defn.type == "class_definition":
                    _visit_class(defn, decs)
        elif child.type == "function_definition":
            _visit_function(child, [])
        elif child.type == "class_definition":
            _visit_class(child, [])
        else:
            _collect_calls(child, file_qname)

    return result
