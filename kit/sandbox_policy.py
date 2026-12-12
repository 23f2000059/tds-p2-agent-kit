"""
Sanitised path traversal / symlink safety guards, public-URL SSRF / IMDS validator,
and Linux `bwrap` allowlist command builder for provider isolation.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse


def check_path_safety(target_path: Path | str, allowed_roots: Iterable[Path | str]) -> Path:
    """Resolve `target_path`, rejecting symlinks, `..` escapes, and paths outside `allowed_roots`."""
    raw = Path(target_path)
    if raw.is_symlink():
        raise PermissionError(f"Symlink access blocked: {target_path}")
    resolved = raw.resolve(strict=False)
    for cur in [raw, *raw.parents]:
        if cur.is_symlink():
            raise PermissionError(f"Parent symlink blocked: {cur}")

    roots = [Path(r).resolve(strict=False) for r in allowed_roots]
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise PermissionError(f"Path outside allowed roots blocked: {resolved}")
    return resolved


def validate_ip_public(ip_str: str) -> None:
    ip = ipaddress.ip_address(ip_str)
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or ip_str == "169.254.169.254"
    ):
        raise PermissionError(f"Non-public IP blocked: {ip_str}")


def validate_public_url(url: str, *, resolve_dns: bool = False) -> str:
    """Allow only public http(s) URLs; block localhost, private ranges, and cloud metadata IPs."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"}:
        raise PermissionError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "metadata.google.internal"}:
        raise PermissionError(f"Restricted hostname blocked: {host}")

    try:
        validate_ip_public(host)
    except ValueError:
        pass

    if resolve_dns:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            addr = info[4][0]
            validate_ip_public(addr)

    return url


def build_bwrap_args(
    *,
    task_dir: str,
    home_dir: str,
    runtime_dirs: Iterable[str] = (),
    cmd: list[str],
) -> list[str]:
    """Build Linux bubblewrap (`bwrap`) allowlist mount-namespace arguments."""
    args = [
        "bwrap",
        "--die-with-parent",
        "--unshare-pid",
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--ro-bind-try", "/usr", "/usr",
        "--ro-bind-try", "/bin", "/bin",
        "--ro-bind-try", "/lib", "/lib",
        "--ro-bind-try", "/lib64", "/lib64",
        "--ro-bind-try", "/etc/ssl", "/etc/ssl",
        "--ro-bind-try", "/etc/resolv.conf", "/etc/resolv.conf",
        "--tmpfs", home_dir,
    ]
    for rd in runtime_dirs:
        if rd:
            args.extend(["--bind-try", rd, rd])
    args.extend([
        "--bind", task_dir, task_dir,
        "--chdir", task_dir,
        "--",
        *cmd,
    ])
    return args
