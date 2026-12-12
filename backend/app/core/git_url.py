from __future__ import annotations

import ipaddress
import posixpath
import re
import socket
from typing import TYPE_CHECKING
from urllib.parse import quote, urlparse

from app.core.config import get_settings

if TYPE_CHECKING:
    from app.core.config import Settings

_SCP_GIT_RE = re.compile(r"^[A-Za-z0-9._-]+@([A-Za-z0-9.-]+):(.+)$")
_DEFAULT_PORTS = {
    "http": 80,
    "https": 443,
    "ssh": 22,
    "git": 9418,
}


def _is_disallowed_ip(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_private: bool,
) -> str | None:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_link_local:
        return "link-local / cloud metadata address"
    if ip.is_unspecified:
        return "unspecified address"
    if ip.is_multicast:
        return "multicast address"
    if not allow_private and not ip.is_global:
        return "non-public address"
    return None


def canonicalize_git_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        return ""

    if "://" not in cleaned:
        scp_match = _SCP_GIT_RE.match(cleaned)
        if scp_match:
            host = scp_match.group(1).lower()
            path = scp_match.group(2)
            parts = [seg for seg in path.split("/") if seg]
            clean_path = "/".join(parts)
            if clean_path.lower().endswith(".git"):
                clean_path = clean_path[:-4]
            clean_path = clean_path.lower().rstrip("/")
            return f"{host}/{clean_path}" if clean_path else host

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()

    if scheme == "file":
        raw_path = parsed.path or "/"
        norm_path = posixpath.normpath(raw_path)
        if norm_path != "/" and norm_path.lower().endswith(".git") and len(norm_path) > 4:
            norm_path = norm_path[:-4]
        return f"file://{norm_path}"

    if scheme in ("http", "https", "ssh", "git"):
        host = (parsed.hostname or "").strip().lower()
        try:
            port = parsed.port
        except ValueError:
            port = None
        if port is not None and port != _DEFAULT_PORTS.get(scheme):
            host = f"{host}:{port}"
        parts = [seg for seg in parsed.path.split("/") if seg]
        clean_path = "/".join(parts)
        if clean_path.lower().endswith(".git"):
            clean_path = clean_path[:-4]
        clean_path = clean_path.lower().rstrip("/")
        return f"{host}/{clean_path}" if clean_path else host

    norm = posixpath.normpath(cleaned).rstrip("/")
    if norm.lower().endswith(".git") and len(norm) > 4:
        norm = norm[:-4]
    return norm.lower()


def validate_git_url_syntax(raw_url: str, settings: Settings | None = None) -> str:
    if settings is None:
        settings = get_settings()

    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("git_url must not be empty.")
    if len(cleaned) > 2048:
        raise ValueError("git_url exceeds maximum length of 2048 characters.")
    if cleaned.startswith("-"):
        raise ValueError("git_url must not start with '-'.")
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in cleaned):
        raise ValueError("git_url must not contain whitespace or control characters.")
    if "?" in cleaned or "#" in cleaned:
        raise ValueError("git_url must not contain query parameters or fragments.")

    parsed = urlparse(cleaned)
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("Do not embed credentials in git_url; provide auth_token instead.")
    if parsed.query or parsed.fragment:
        raise ValueError("git_url must not contain query parameters or fragments.")

    scheme = parsed.scheme.lower()
    is_prod = settings.APP_ENV.lower() == "production"
    allow_local = settings.ALLOW_LOCAL_GIT_URLS and not is_prod
    allow_private = settings.ALLOW_PRIVATE_GIT_HOSTS and not is_prod

    if scheme == "file":
        if not allow_local:
            raise ValueError("file:// git_url is disabled in this environment.")
        if parsed.netloc not in ("", "localhost"):
            raise ValueError("file:// git_url must reference a local path.")
        if not parsed.path or not parsed.path.startswith("/"):
            raise ValueError("file:// git_url must specify an absolute path.")
        if ".." in parsed.path.split("/"):
            raise ValueError("file:// git_url must not contain '..' path segments.")
    elif scheme in ("https", "http"):
        if scheme == "http" and not allow_private:
            raise ValueError("Plaintext http:// git_url is not allowed; use https://.")

        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            raise ValueError("git_url must include a valid hostname.")
        if "%" in hostname:
            raise ValueError("git_url hostname must not contain zone identifiers.")

        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("git_url contains an invalid port.") from exc

        if not allow_private and (
            hostname == "localhost"
            or hostname.endswith(".localhost")
            or hostname.endswith(".local")
        ):
            raise ValueError("Private/local hostnames are not allowed in git_url.")

        try:
            ip_obj = ipaddress.ip_address(hostname)
        except ValueError:
            ip_obj = None
        if ip_obj is not None:
            reason = _is_disallowed_ip(ip_obj, allow_private=allow_private)
            if reason:
                raise ValueError(f"Disallowed git_url host IP ({reason}).")

        segments = [seg for seg in parsed.path.split("/") if seg]
        if not segments or any(seg in (".", "..") for seg in segments):
            raise ValueError("git_url must include a valid repository path.")
    else:
        raise ValueError("Unsupported git_url scheme; only https:// URLs are allowed.")

    if len(canonicalize_git_url(cleaned)) > 512:
        raise ValueError("git_url canonical path exceeds 512 characters.")

    return cleaned


def validate_git_url_network(raw_url: str, settings: Settings | None = None) -> None:
    if settings is None:
        settings = get_settings()

    cleaned = validate_git_url_syntax(raw_url, settings)
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme == "file":
        return

    hostname = (parsed.hostname or "").strip()
    port = parsed.port or (443 if scheme == "https" else 80)
    allow_private = settings.ALLOW_PRIVATE_GIT_HOSTS and settings.APP_ENV.lower() != "production"

    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"Unable to resolve git_url host '{hostname}'.") from exc

    if not addr_infos:
        raise ValueError(f"Unable to resolve git_url host '{hostname}'.")

    for _family, _socktype, _proto, _canonname, sockaddr in addr_infos:
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise ValueError(f"Invalid resolved IP for git_url host '{hostname}'.") from exc
        reason = _is_disallowed_ip(ip_obj, allow_private=allow_private)
        if reason:
            raise ValueError(f"Resolved git_url host IP is disallowed ({reason}).")


_SCP_GIT_URL_RE = re.compile(r"^(?:[^@/\s]+@)?([^:/\s]+):([^/\s].*)$")


def validate_branch_name(branch: str) -> str:
    cleaned = branch.strip()
    if not cleaned:
        raise ValueError("Invalid git branch name.")
    if cleaned.startswith(("-", "/")) or cleaned.endswith(("/", ".", ".lock")):
        raise ValueError("Invalid git branch name.")
    if ".." in cleaned or "@{" in cleaned or "\\" in cleaned or "//" in cleaned:
        raise ValueError("Invalid git branch name.")
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() or ch in "~^:?*[" for ch in cleaned):
        raise ValueError("Invalid git branch name.")
    return cleaned


def build_remote_file_url(
    git_url: str,
    ref: str | None,
    file_path: str,
    start_line: int | None = None,
    end_line: int | None = None,
) -> str | None:
    """Build a provider-aware browser source link (without leaking embedded credentials)."""
    if not git_url or not ref or not ref.strip() or not file_path:
        return None

    raw_url = git_url.strip()
    if raw_url.startswith("/"):
        return None

    clean_path = posixpath.normpath(file_path.strip().lstrip("/"))
    if not clean_path or clean_path == "." or clean_path.startswith(".."):
        return None

    clean_ref = ref.strip()

    scheme = "https"
    host = ""
    port: int | None = None
    repo_path = ""

    if "://" in raw_url:
        parsed = urlparse(raw_url)
        if parsed.scheme in {"file", ""}:
            return None
        if parsed.scheme in {"http", "https"}:
            scheme = parsed.scheme
        elif parsed.scheme not in {"ssh", "git", "git+ssh"}:
            return None
        host = (parsed.hostname or "").strip().lower()
        if parsed.scheme in {"http", "https"} and parsed.port:
            port = parsed.port
        repo_path = parsed.path.strip("/")
    else:
        scp_match = _SCP_GIT_URL_RE.match(raw_url)
        if not scp_match:
            return None
        host = scp_match.group(1).strip().lower()
        repo_path = scp_match.group(2).strip("/")

    if not host or not repo_path:
        return None

    if repo_path.endswith(".git"):
        repo_path = repo_path[:-4]
    repo_path = repo_path.strip("/")
    if not repo_path:
        return None

    netloc = f"{host}:{port}" if port else host
    base_repo_url = f"{scheme}://{netloc}/{quote(repo_path, safe='/')}"
    encoded_ref = quote(clean_ref, safe="/")
    encoded_path = quote(clean_path, safe="/")

    valid_start = start_line if (start_line is not None and start_line >= 1) else None
    valid_end = (
        end_line
        if (valid_start is not None and end_line is not None and end_line > valid_start)
        else None
    )

    if "gitlab" in host:
        anchor = ""
        if valid_start is not None:
            anchor = f"#L{valid_start}-{valid_end}" if valid_end is not None else f"#L{valid_start}"
        return f"{base_repo_url}/-/blob/{encoded_ref}/{encoded_path}{anchor}"

    if "bitbucket" in host:
        anchor = ""
        if valid_start is not None:
            anchor = (
                f"#lines-{valid_start}:{valid_end}"
                if valid_end is not None
                else f"#lines-{valid_start}"
            )
        return f"{base_repo_url}/src/{encoded_ref}/{encoded_path}{anchor}"

    anchor = ""
    if valid_start is not None:
        anchor = f"#L{valid_start}-L{valid_end}" if valid_end is not None else f"#L{valid_start}"
    return f"{base_repo_url}/blob/{encoded_ref}/{encoded_path}{anchor}"

