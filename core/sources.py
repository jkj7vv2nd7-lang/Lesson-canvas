"""教材ソース拡張: PDF/画像/URLに加え YouTube・テキスト貼付に対応。"""

from __future__ import annotations
import io, re
from dataclasses import dataclass

import requests


@dataclass
class Material:
    name: str
    kind: str
    mime_type: str
    data: bytes | None = None
    extracted_text: str = ""
    source: str = ""


MAX_CHARS = 6000


def pdf_to_material(name: str, raw: bytes) -> Material:
    text = ""
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        parts = [p.extract_text() or "" for p in reader.pages]
        text = "\n".join(parts)[:MAX_CHARS]
    except Exception:
        pass
    return Material(name, "pdf", "application/pdf", raw, text)


def image_to_material(name: str, raw: bytes, mime: str) -> Material:
    return Material(name, "image", mime, raw, "")


def fetch_url_material(url: str, timeout: int = 12) -> Material:
    # YouTubeは watch?v=ID → transcript 取得を試みる(失敗時は通常HTML取得にフォールバック)
    if "youtube.com" in url or "youtu.be" in url:
        try:
            tid = _youtube_id(url)
            txt = _youtube_transcript(tid)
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


def _youtube_id(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/)([\w-]{6,})", url)
    return m.group(1) if m else url


def _youtube_transcript(video_id: str) -> str:
    # youtube-transcript-api があれば使う(任意依存)。なければ空文字。
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        items = YouTubeTranscriptApi.get_transcript(video_id, languages=["ja", "en"])
        return " ".join(x.get("text", "") for x in items)
    except Exception:
        return ""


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
