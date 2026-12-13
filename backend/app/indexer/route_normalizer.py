import re
from urllib.parse import urlparse

_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_NUMERIC_RE = re.compile(r"^\d+$")
_VERSION_RE = re.compile(r"^v\d+$", re.IGNORECASE)
_LEADING_TEMPLATE_BASE_RE = re.compile(r"^\$\{[^}]+\}")
_LEADING_PY_BASE_RE = re.compile(r"^\{[^}]*(?:base|url|host|prefix|origin)[^}]*\}", re.IGNORECASE)
_DYNAMIC_SEGMENT_RE = re.compile(
    r"^(\{[^}]+\}|<[^>]+>|:[A-Za-z_][A-Za-z0-9_]*|\$\{[^}]+\})$"
)
_INLINE_TEMPLATE_RE = re.compile(r"\$\{[^}]+\}|\{[^}]+\}|<[^>]+>")
_API_PREFIX_RE = re.compile(r"^/api(?:/v\d+)?(?=/|$)")


def strip_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"', "`"):
        return text[1:-1]
    return text


def normalize_path(raw_path: str) -> str:
    path = raw_path.strip()
    if not path:
        return "/"

    # Strip scheme + authority if full URL (e.g. https://api.example.com/api/v1/users)
    if path.startswith(("http://", "https://", "ws://", "wss://")):
        parsed = urlparse(path)
        path = parsed.path or "/"
    else:
        # Strip leading template variable like ${API_BASE}/invoices or {base_url}/users
        path = _LEADING_TEMPLATE_BASE_RE.sub("", path)
        path = _LEADING_PY_BASE_RE.sub("", path)

    # Strip query string and fragment
    path = path.split("?", 1)[0].split("#", 1)[0].strip()
    if not path:
        return "/"

    if not path.startswith("/"):
        path = "/" + path

    raw_segments = [seg for seg in path.split("/") if seg]
    norm_segments: list[str] = []

    for seg in raw_segments:
        if _DYNAMIC_SEGMENT_RE.match(seg):
            norm_segments.append(":param")
        elif _INLINE_TEMPLATE_RE.search(seg):
            norm_segments.append(":param")
        elif _UUID_RE.match(seg) or _NUMERIC_RE.match(seg):
            norm_segments.append(":param")
        elif _VERSION_RE.match(seg):
            norm_segments.append(seg.lower())
        else:
            norm_segments.append(seg)

    if not norm_segments:
        return "/"

    return "/" + "/".join(norm_segments)


def normalize_route(method: str, raw_path: str) -> str:
    clean_method = (method or "GET").strip().upper()
    return f"{clean_method} {normalize_path(raw_path)}"


def join_route_prefix(prefix: str | None, path: str | None) -> str:
    p1 = (prefix or "").strip()
    p2 = (path or "").strip()

    if p1 and not p1.startswith("/") and not p1.startswith("${"):
        p1 = "/" + p1
    if p2 and not p2.startswith("/") and not p2.startswith("${"):
        p2 = "/" + p2

    p1 = p1.rstrip("/")
    if not p1:
        return p2 or "/"
    if not p2 or p2 == "/":
        return p1 or "/"
    return f"{p1}{p2}"


def split_route(route: str) -> tuple[str, str]:
    parts = route.strip().split(" ", 1)
    if len(parts) == 2:
        return parts[0].upper(), normalize_path(parts[1])
    return "GET", normalize_path(parts[0])


def strip_api_prefix(path: str) -> str:
    return _API_PREFIX_RE.sub("", path) or "/"


def _split_route(route: str) -> tuple[str, str]:
    return split_route(route)


def routes_match(client_route: str, server_route: str) -> tuple[bool, float]:
    c_method, c_path = split_route(client_route)
    s_method, s_path = split_route(server_route)

    if c_method != s_method and c_method != "ANY" and s_method != "ANY":
        return False, 0.0

    if c_path == s_path:
        return True, 1.00

    # Match when one side includes an /api or /api/vN prefix and the other omits it
    s_stripped = strip_api_prefix(s_path)
    c_stripped = strip_api_prefix(c_path)

    if c_path == s_stripped or s_path == c_stripped:
        return True, 0.85

    return False, 0.0
