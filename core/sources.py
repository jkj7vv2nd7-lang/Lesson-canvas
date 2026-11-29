"""教材ソース拡張: PDF(ページ番号付き)/画像/URL(SSRF対策済み)に加え YouTube・テキスト貼付に対応。"""

from __future__ import annotations

import io
import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import requests


@dataclass
class Material:
    name: str
    kind: str
    mime_type: str
    data: bytes | None = None
    extracted_text: str = ""
    source: str = ""


MAX_CHARS = 24000


def _validate_public_url(url: str) -> None:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URLは http:// または https:// で始まる有効なアドレスを指定してください。")
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("ローカルアドレスへのアクセスは禁止されています。")
    try:
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise ValueError("校内プライベートIPへのアクセスは禁止されています。")
    except socket.gaierror:
        pass


def pdf_to_material(name: str, raw: bytes) -> Material:
    text = ""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        parts = []
        for idx, p in enumerate(reader.pages, 1):
            t = (p.extract_text() or "").strip()
            if t:
                parts.append(f"[p.{idx}] {t}")
        text = "\n".join(parts)[:MAX_CHARS]
    except Exception:
        pass
    return Material(name, "pdf", "application/pdf", raw, text)


def image_to_material(name: str, raw: bytes, mime: str) -> Material:
    return Material(name, "image", mime, raw, "")


def fetch_url_material(url: str, timeout: int = 12) -> Material:
    _validate_public_url(url)
    if "youtube.com" in url or "youtu.be" in url:
        try:
            from core.youtube import extract_id, fetch_transcript, to_timestamped_text
            vid = extract_id(url)
            if vid:
                txt = to_timestamped_text(fetch_transcript(vid))
                if txt:
                    return Material(url, "url", "text/plain", None, txt[:MAX_CHARS], url)
        except Exception:
            pass
    r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    t = re.sub(r"<script.*?</script>", " ", r.text, flags=re.S | re.I)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return Material(url, "url", "text/plain", None, t[:MAX_CHARS], url)


def materials_to_text(mats: list[Material], per: int = 2000) -> str:
    blocks = []
    for m in mats:
        if m.kind == "url":
            blocks.append(f"[参考URL:{m.source}]\n{m.extracted_text[:per]}")
        elif m.kind == "pdf" and m.extracted_text:
            blocks.append(f"[PDF:{m.name}]\n{m.extracted_text[:per]}")
        elif m.kind == "image":
            blocks.append(f"[画像:{m.name}](画像はモデルに直接渡されます)")
        elif m.kind == "text":
            blocks.append(f"[貼付:{m.name}]\n{m.extracted_text[:per]}")
    return "\n\n".join(blocks)
