from __future__ import annotations

import re
import threading
from typing import Any

import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser

from app.indexer.route_normalizer import join_route_prefix, normalize_path, normalize_route, strip_quotes
from app.indexer.types import ParsedNode, ParsedReference, ParseResult

TS_LANGUAGE = Language(tsts.language_typescript())
TSX_LANGUAGE = Language(tsts.language_tsx())
JS_LANGUAGE = Language(tsjs.language())
_THREAD_LOCAL = threading.local()


def _get_ts_parser(lang: Language, lang_label: str) -> Parser:
    cache: dict[str, Parser] | None = getattr(_THREAD_LOCAL, "ts_parsers", None)
    if cache is None:
        cache = {}
        _THREAD_LOCAL.ts_parsers = cache
    parser = cache.get(lang_label)
    if parser is None:
        parser = Parser(lang)
        cache[lang_label] = parser
    return parser


_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
_NAMED_CLIENT_OBJECTS = {"axios", "api", "apiclient", "http", "httpclient", "client", "request"}
_TEMPLATE_IDENT_RE = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_.]*)\}")


def _node_text(node: Node | None, source_bytes: bytes) -> str:
    if node is None:
        return ""
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _get_language_and_label(rel_path: str) -> tuple[Language, str]:
    lower = rel_path.lower()
    if lower.endswith(".tsx"):
        return TSX_LANGUAGE, "tsx"
    if lower.endswith(".ts"):
        return TS_LANGUAGE, "typescript"
    if lower.endswith(".jsx"):
        return JS_LANGUAGE, "jsx"
    return JS_LANGUAGE, "javascript"


def _extract_url_string(
    node: Node | None,
    source_bytes: bytes,
    base_urls: dict[str, str],
) -> str | None:
    if node is None:
        return None
    if node.type == "string":
        return strip_quotes(_node_text(node, source_bytes))
    if node.type == "template_string":
        parts: list[str] = []
        for idx, child in enumerate(node.children):
            if child.type == "string_fragment":
                parts.append(_node_text(child, source_bytes))
            elif child.type == "template_substitution":
                inner = _node_text(child, source_bytes)
                # If leading substitution references a known base URL constant, expand it
                if idx <= 1 and inner.startswith("${") and inner.endswith("}"):
                    expr_name = inner[2:-1].strip()
                    if expr_name in base_urls:
                        parts.append(base_urls[expr_name].rstrip("/"))
                        continue
                parts.append("${param}")
        return "".join(parts)
    if node.type == "binary_expression":
        left = _extract_url_string(node.child_by_field_name("left"), source_bytes, base_urls)
        right = _extract_url_string(node.child_by_field_name("right"), source_bytes, base_urls)
        if left is not None and right is not None:
            return f"{left}{right}"
        if right is not None:
            left_text = _node_text(node.child_by_field_name("left"), source_bytes).strip()
            if left_text in base_urls:
                return join_route_prefix(base_urls[left_text], right)
            return right
    if node.type == "identifier":
        ident = _node_text(node, source_bytes).strip()
        if ident in base_urls:
            return base_urls[ident]
    return None


def _extract_object_props(obj_node: Node | None, source_bytes: bytes) -> dict[str, Node]:
    props: dict[str, Node] = {}
    if obj_node is None or obj_node.type != "object":
        return props
    for child in obj_node.children:
        if child.type == "pair":
            key_node = child.child_by_field_name("key")
            val_node = child.child_by_field_name("value")
            if key_node is not None and val_node is not None:
                k = strip_quotes(_node_text(key_node, source_bytes))
                props[k] = val_node
    return props


def _contains_jsx(node: Node | None) -> bool:
    if node is None:
        return False
    stack: list[Node] = [node]
    while stack:
        cur = stack.pop()
        if cur.type in ("jsx_element", "jsx_self_closing_element", "jsx_fragment"):
            return True
        if cur.children:
            stack.extend(reversed(cur.children))
    return False


def _extract_signature(node: Node, source_bytes: bytes, fallback_name: str = "") -> str:
    text = _node_text(node, source_bytes)
    lines = text.splitlines()
    if not lines:
        return fallback_name
    header: list[str] = []
    for line in lines[:5]:
        stripped = line.strip()
        header.append(stripped)
        if "{" in stripped or "=>" in stripped:
            break
    sig = " ".join(header)
    if "{" in sig:
        sig = sig.split("{", 1)[0].strip() + " { ... }"
    if len(sig) > 300:
        sig = sig[:297] + "..."
    return sig


def _parse_call_args(call_node: Node) -> list[Node]:
    args_node = call_node.child_by_field_name("arguments")
    if args_node is None:
        return []
    return [c for c in args_node.children if c.type not in ("(", ")", ",")]


def parse_typescript_file(
    repo_name: str,
    rel_path: str,
    source_bytes: bytes,
    blob_sha: str,
) -> ParseResult:
    lang, lang_label = _get_language_and_label(rel_path)
    parser = _get_ts_parser(lang, lang_label)
    tree = parser.parse(source_bytes)
    root = tree.root_node

    lines_count = max(1, len(source_bytes.splitlines()))
    file_qname = f"{repo_name}:{rel_path}"
    result = ParseResult()

    base_urls: dict[str, str] = {}
    express_mounts: list[dict[str, str]] = []
    exported_names: set[str] = set()

    # Pass A: gather top-level base URLs (axios.create, API_BASE constants), Express mounts, export { ... }
    prescan_stack: list[Node] = [root]
    while prescan_stack:
        node = prescan_stack.pop()
        if node.type == "export_statement":
            for ch in node.children:
                if ch.type == "export_clause":
                    for spec in ch.children:
                        if spec.type == "export_specifier":
                            nm = _node_text(spec.child_by_field_name("name"), source_bytes).strip()
                            if nm:
                                exported_names.add(nm)
                elif ch.type == "identifier":
                    nm = _node_text(ch, source_bytes).strip()
                    if nm:
                        exported_names.add(nm)
        elif node.type == "variable_declarator":
            var_name = _node_text(node.child_by_field_name("name"), source_bytes).strip()
            val = node.child_by_field_name("value")
            if var_name and val is not None:
                if val.type == "string":
                    sval = strip_quotes(_node_text(val, source_bytes))
                    if sval.startswith("/") or sval.startswith("http"):
                        base_urls[var_name] = sval
                elif val.type == "call_expression":
                    callee = _node_text(val.child_by_field_name("function"), source_bytes).strip()
                    if callee.endswith("axios.create") or callee == "createClient":
                        args = _parse_call_args(val)
                        if args and args[0].type == "object":
                            props = _extract_object_props(args[0], source_bytes)
                            bnode = props.get("baseURL") or props.get("baseUrl")
                            if bnode is not None:
                                bval = _extract_url_string(bnode, source_bytes, base_urls)
                                if bval:
                                    base_urls[var_name] = bval
        elif node.type == "call_expression":
            func_node = node.child_by_field_name("function")
            if func_node is not None and func_node.type == "member_expression":
                prop = _node_text(func_node.child_by_field_name("property"), source_bytes).strip()
                if prop == "use":
                    args = _parse_call_args(node)
                    if len(args) >= 2:
                        prefix_val = _extract_url_string(args[0], source_bytes, base_urls)
                        if prefix_val and prefix_val.startswith("/"):
                            target_expr = _node_text(args[1], source_bytes).strip()
                            express_mounts.append({"router_expr": target_expr, "prefix": prefix_val})
        if node.children:
            prescan_stack.extend(reversed(node.children))

    file_node = ParsedNode(
        node_type="file",
        name=rel_path.rsplit("/", 1)[-1],
        qualified_name=file_qname,
        file_path=rel_path,
        language=lang_label,
        start_line=1,
        end_line=lines_count,
        blob_sha=blob_sha,
        signature=rel_path,
        metadata={
            "base_urls": base_urls,
            "router_mounts": express_mounts,
            "is_exported": True,
        },
    )
    result.nodes.append(file_node)

    def _record_http_call(owner_qname: str, method: str, raw_url: str, line_no: int) -> None:
        norm_route = normalize_route(method, raw_url)
        result.references.append(
            ParsedReference(
                source_qualified_name=owner_qname,
                ref_type="HTTP_CALL",
                raw_target=raw_url,
                http_method=method.upper(),
                normalized_route=norm_route,
                call_site_line=line_no,
            )
        )

    def _unwrap_callee(expr: Node | None) -> Node | None:
        while expr is not None:
            if expr.type in (
                "await_expression",
                "parenthesized_expression",
                "non_null_expression",
                "as_expression",
                "instantiation_expression",
            ):
                inner = expr.child_by_field_name("expression") or expr.child_by_field_name("argument")
                if inner is None:
                    # e.g. await_expression has ['await', <expr>]
                    candidates = [
                        c
                        for c in expr.children
                        if c.type not in ("await", "(", ")", "!", "as", "type_arguments")
                    ]
                    inner = candidates[0] if candidates else None
                expr = inner
            else:
                break
        return expr

    def _collect_calls(start_node: Node, owner_qname: str) -> None:
        stack: list[Node] = [start_node]
        while stack:
            node = stack.pop()
            if node.type in ("class_declaration", "method_definition"):
                continue
            if owner_qname == file_qname and node.type in (
                "function_declaration",
                "generator_function_declaration",
            ):
                continue

            if node.type in ("jsx_opening_element", "jsx_self_closing_element"):
                tag_node = node.child_by_field_name("name")
                tag_name = _node_text(tag_node, source_bytes).strip()
                if tag_name and tag_name[0].isupper():
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=owner_qname,
                            ref_type="CALL",
                            raw_target=tag_name,
                            call_site_line=node.start_point[0] + 1,
                            metadata={"jsx": True},
                        )
                    )

            if node.type == "call_expression":
                raw_func_node = node.child_by_field_name("function")
                func_node = _unwrap_callee(raw_func_node)
                callee = _node_text(func_node, source_bytes).strip()
                line_no = node.start_point[0] + 1
                args = _parse_call_args(node)

                if callee:
                    result.references.append(
                        ParsedReference(
                            source_qualified_name=owner_qname,
                            ref_type="CALL",
                            raw_target=callee,
                            call_site_line=line_no,
                        )
                    )

                # 1. fetch(url, opts)
                if callee == "fetch" or callee.endswith(".fetch"):
                    if args:
                        raw_url = _extract_url_string(args[0], source_bytes, base_urls)
                        if raw_url:
                            method = "GET"
                            if len(args) >= 2 and args[1].type == "object":
                                props = _extract_object_props(args[1], source_bytes)
                                m_node = props.get("method")
                                if m_node is not None:
                                    m_str = _extract_url_string(m_node, source_bytes, base_urls)
                                    if m_str:
                                        method = m_str.upper()
                            _record_http_call(owner_qname, method, raw_url, line_no)

                # 2. axios({ method, url }) or axios.request({ method, url })
                elif callee in ("axios", "axios.request"):
                    if args and args[0].type == "object":
                        props = _extract_object_props(args[0], source_bytes)
                        url_node = props.get("url")
                        raw_url = (
                            _extract_url_string(url_node, source_bytes, base_urls)
                            if url_node
                            else None
                        )
                        if raw_url:
                            m_node = props.get("method")
                            method = (
                                _extract_url_string(m_node, source_bytes, base_urls)
                                if m_node
                                else None
                            ) or "GET"
                            _record_http_call(owner_qname, method.upper(), raw_url, line_no)

                # 3. client.get/post/put/patch/delete(url)
                elif func_node is not None and func_node.type == "member_expression":
                    obj_text = _node_text(
                        func_node.child_by_field_name("object"), source_bytes
                    ).strip()
                    prop_text = (
                        _node_text(func_node.child_by_field_name("property"), source_bytes)
                        .strip()
                        .lower()
                    )
                    if prop_text in _HTTP_METHODS and args:
                        raw_url = _extract_url_string(args[0], source_bytes, base_urls)
                        obj_key = obj_text.split(".")[-1]
                        if raw_url and (
                            obj_text in base_urls
                            or obj_key.lower() in _NAMED_CLIENT_OBJECTS
                            or "client" in obj_key.lower()
                            or "api" in obj_key.lower()
                            or raw_url.startswith(("/", "http://", "https://"))
                        ):
                            prefix = base_urls.get(obj_text) or base_urls.get(obj_key) or ""
                            full_url = join_route_prefix(prefix, raw_url) if prefix else raw_url
                            _record_http_call(owner_qname, prop_text.upper(), full_url, line_no)

                # 4. Dynamic import / require('...')
                if callee == "require" and args:
                    req_target = _extract_url_string(args[0], source_bytes, base_urls)
                    if req_target:
                        result.references.append(
                            ParsedReference(
                                source_qualified_name=file_qname,
                                ref_type="IMPORT",
                                raw_target=req_target,
                                call_site_line=line_no,
                                metadata={"kind": "require", "symbols": []},
                            )
                        )

            if node.children:
                stack.extend(reversed(node.children))

    def _visit_import(node: Node) -> None:
        source_node = node.child_by_field_name("source")
        target = strip_quotes(_node_text(source_node, source_bytes))
        if not target:
            return
        line_no = node.start_point[0] + 1
        symbols: list[dict[str, str]] = []
        for ch in node.children:
            if ch.type == "import_clause":
                for sub in ch.children:
                    if sub.type == "identifier":
                        nm = _node_text(sub, source_bytes).strip()
                        symbols.append({"name": "default", "alias": nm})
                    elif sub.type == "named_imports":
                        for spec in sub.children:
                            if spec.type == "import_specifier":
                                nm = _node_text(spec.child_by_field_name("name"), source_bytes).strip()
                                al = _node_text(spec.child_by_field_name("alias"), source_bytes).strip()
                                if nm:
                                    symbols.append({"name": nm, "alias": al or nm})
                    elif sub.type == "namespace_import":
                        for nch in sub.children:
                            if nch.type == "identifier":
                                al = _node_text(nch, source_bytes).strip()
                                symbols.append({"name": "*", "alias": al})
        result.references.append(
            ParsedReference(
                source_qualified_name=file_qname,
                ref_type="IMPORT",
                raw_target=target,
                call_site_line=line_no,
                metadata={"kind": "esm", "symbols": symbols},
            )
        )

    def _emit_function_or_component(
        name: str,
        fn_node: Node,
        outer_start_line: int,
        outer_end_line: int,
        is_exported: bool,
        class_name: str | None = None,
    ) -> None:
        if not name:
            return
        body = fn_node.child_by_field_name("body")
        has_jsx = _contains_jsx(body)
        is_component = bool(class_name is None and name[0].isupper() and has_jsx)
        node_type = "component" if is_component else "function"
        qname = f"{file_qname}:{class_name}.{name}" if class_name else f"{file_qname}:{name}"
        effective_export = is_exported or (name in exported_names)
        sig = _extract_signature(fn_node, source_bytes, fallback_name=name)

        result.nodes.append(
            ParsedNode(
                node_type=node_type,
                name=f"{class_name}.{name}" if class_name else name,
                qualified_name=qname,
                file_path=rel_path,
                language=lang_label,
                start_line=outer_start_line,
                end_line=outer_end_line,
                blob_sha=blob_sha,
                signature=sig,
                metadata={
                    "class_name": class_name,
                    "is_exported": effective_export,
                    "is_hook": name.startswith("use") and len(name) > 3 and name[3].isupper(),
                },
            )
        )
        if body is not None:
            for ch in body.children:
                _collect_calls(ch, qname)

    def _try_extract_express_route(call_node: Node) -> bool:
        func_node = call_node.child_by_field_name("function")
        if func_node is None or func_node.type != "member_expression":
            return False
        obj_name = _node_text(func_node.child_by_field_name("object"), source_bytes).strip()
        method_name = _node_text(func_node.child_by_field_name("property"), source_bytes).strip().lower()
        if method_name not in _HTTP_METHODS:
            return False
        if obj_name not in ("app", "router", "api", "server") and not obj_name.endswith("Router"):
            return False
        args = _parse_call_args(call_node)
        if len(args) < 2:
            return False
        raw_path = _extract_url_string(args[0], source_bytes, base_urls)
        if raw_path is None or not raw_path.startswith("/"):
            return False
        handler = args[-1]
        handler_name = (
            _node_text(handler, source_bytes).strip()
            if handler.type == "identifier"
            else f"{method_name}_{normalize_path(raw_path).strip('/').replace('/', '_') or 'root'}"
        )
        line_start = call_node.start_point[0] + 1
        line_end = call_node.end_point[0] + 1
        base_norm_path = normalize_path(raw_path)
        qname = f"{file_qname}:{handler_name}[{method_name.upper()}@{line_start}]"

        result.nodes.append(
            ParsedNode(
                node_type="api_endpoint",
                name=f"{handler_name} [{method_name.upper()}]",
                qualified_name=qname,
                file_path=rel_path,
                language=lang_label,
                start_line=line_start,
                end_line=line_end,
                blob_sha=blob_sha,
                signature=f"{obj_name}.{method_name}('{raw_path}', ...)",
                normalized_route=normalize_route(method_name.upper(), raw_path),
                metadata={
                    "raw_route": raw_path,
                    "base_normalized_path": base_norm_path,
                    "http_method": method_name.upper(),
                    "router_var": obj_name,
                    "is_exported": True,
                },
            )
        )
        if handler.type in ("arrow_function", "function_expression"):
            body = handler.child_by_field_name("body")
            if body is not None:
                for ch in body.children:
                    _collect_calls(ch, qname)
        elif handler.type == "identifier":
            result.references.append(
                ParsedReference(
                    source_qualified_name=qname,
                    ref_type="CALL",
                    raw_target=handler_name,
                    call_site_line=line_start,
                )
            )
        return True

    def _visit_class(class_node: Node, is_exported: bool) -> None:
        name = _node_text(class_node.child_by_field_name("name"), source_bytes).strip()
        if not name:
            return
        class_qname = f"{file_qname}:{name}"
        header = _node_text(class_node, source_bytes).splitlines()[0].strip()
        result.nodes.append(
            ParsedNode(
                node_type="class",
                name=name,
                qualified_name=class_qname,
                file_path=rel_path,
                language=lang_label,
                start_line=class_node.start_point[0] + 1,
                end_line=class_node.end_point[0] + 1,
                blob_sha=blob_sha,
                signature=header,
                metadata={"is_exported": is_exported or (name in exported_names)},
            )
        )

        # Inheritance (extends BaseClass)
        for ch in class_node.children:
            if ch.type == "class_heritage":
                for hch in ch.children:
                    if hch.type == "extends_clause":
                        for sub in hch.children:
                            if sub.type in ("identifier", "type_identifier", "member_expression"):
                                base_name = _node_text(sub, source_bytes).strip()
                                if base_name and base_name != "extends":
                                    result.references.append(
                                        ParsedReference(
                                            source_qualified_name=class_qname,
                                            ref_type="INHERIT",
                                            raw_target=base_name,
                                            call_site_line=sub.start_point[0] + 1,
                                        )
                                    )

        body = class_node.child_by_field_name("body")
        if body is not None:
            for item in body.children:
                if item.type == "method_definition":
                    mname = _node_text(item.child_by_field_name("name"), source_bytes).strip()
                    _emit_function_or_component(
                        mname,
                        item,
                        item.start_point[0] + 1,
                        item.end_point[0] + 1,
                        is_exported=not mname.startswith("_"),
                        class_name=name,
                    )

    def _visit_statement(stmt: Node, is_exported: bool = False) -> None:
        if stmt.type == "import_statement":
            _visit_import(stmt)
        elif stmt.type == "export_statement":
            for ch in stmt.children:
                if ch.type in (
                    "function_declaration",
                    "generator_function_declaration",
                    "class_declaration",
                    "lexical_declaration",
                    "variable_declaration",
                ):
                    _visit_statement(ch, is_exported=True)
        elif stmt.type in ("function_declaration", "generator_function_declaration"):
            name = _node_text(stmt.child_by_field_name("name"), source_bytes).strip()
            _emit_function_or_component(
                name,
                stmt,
                stmt.start_point[0] + 1,
                stmt.end_point[0] + 1,
                is_exported=is_exported,
            )
        elif stmt.type == "class_declaration":
            _visit_class(stmt, is_exported=is_exported)
        elif stmt.type in ("lexical_declaration", "variable_declaration"):
            for ch in stmt.children:
                if ch.type == "variable_declarator":
                    name = _node_text(ch.child_by_field_name("name"), source_bytes).strip()
                    val = ch.child_by_field_name("value")
                    if val is not None and val.type in ("arrow_function", "function_expression"):
                        _emit_function_or_component(
                            name,
                            val,
                            stmt.start_point[0] + 1,
                            stmt.end_point[0] + 1,
                            is_exported=is_exported,
                        )
                    elif val is not None:
                        _collect_calls(val, file_qname)
        elif stmt.type == "expression_statement":
            expr = stmt.children[0] if stmt.children else None
            if expr is not None and expr.type == "call_expression":
                if not _try_extract_express_route(expr):
                    _collect_calls(expr, file_qname)
            else:
                _collect_calls(stmt, file_qname)
        else:
            _collect_calls(stmt, file_qname)

    for child in root.children:
        _visit_statement(child, is_exported=False)

    return result
