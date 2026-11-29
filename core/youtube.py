"""YouTube高精度化: 字幕取得→章立て→授業活用要約 (map-reduce対応)。"""
from __future__ import annotations
import re


def extract_id(url: str) -> str | None:
    pats = [
        r"(?:v=|youtu\.be/|shorts/|embed/|live/)([\w-]{6,})",
        r"^([\w-]{11})$",
    ]
    for p in pats:
        m = re.search(p, url.strip())
        if m:
            return m.group(1)[:11]
    return None


def fmt_ts(sec: float) -> str:
    sec = int(sec)
    h, sec = divmod(sec, 3600)
    m, s = divmod(sec, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _normalize_transcript_items(raw) -> list[dict]:
    if hasattr(raw, "to_raw_data"):
        return raw.to_raw_data()
    out = []
    for item in raw:
        if isinstance(item, dict):
            out.append(item)
        else:
            out.append({
                "text": getattr(item, "text", ""),
                "start": getattr(item, "start", 0.0),
                "duration": getattr(item, "duration", 0.0),
            })
    return out


def fetch_transcript(video_id: str) -> list[dict]:
    """[{text,start,duration}] を返す。youtube-transcript-api v0.6系とv1.x系の両対応。"""
    from youtube_transcript_api import YouTubeTranscriptApi
    try:
        api = YouTubeTranscriptApi()
        if hasattr(api, "list"):
            lst = api.list(video_id)
            for lang in (["ja"], ["ja", "en"], None):
                try:
                    tr = next(iter(lst)) if lang is None else lst.find_transcript(lang)
                    try:
                        if tr.language_code != "ja" and tr.is_translatable:
                            tr = tr.translate("ja")
                    except Exception:
                        pass
                    return _normalize_transcript_items(tr.fetch())
                except Exception:
                    continue
            raise RuntimeError("字幕が見つかりません")
        # 旧API (<1.0) フォールバック
        for langs in (["ja"], ["ja", "en"], ["en"]):
            try:
                return _normalize_transcript_items(
                    YouTubeTranscriptApi.get_transcript(video_id, languages=langs)
                )
            except Exception:
                continue
        return _normalize_transcript_items(YouTubeTranscriptApi.get_transcript(video_id))
    except Exception as e:
        raise RuntimeError(f"字幕取得失敗(非公開・字幕なし等の可能性): {e}") from e


def to_timestamped_text(items: list[dict]) -> str:
    lines = []
    for it in items:
        t = fmt_ts(float(it.get("start", 0)))
        tx = re.sub(r"\s+", " ", it.get("text", "")).strip()
        if tx:
            lines.append(f"[{t}] {tx}")
    return "\n".join(lines)


def chunk_text(text: str, max_chars: int = 3500) -> list[str]:
    lines = text.split("\n")
    chunks, cur = [], ""
    for ln in lines:
        if len(cur) + len(ln) + 1 > max_chars and cur:
            chunks.append(cur)
            cur = ln
        else:
            cur = (cur + "\n" + ln) if cur else ln
    if cur:
        chunks.append(cur)
    return chunks


def auto_chapters(items: list[dict], n: int = 5) -> list[dict]:
    if not items:
        return []
    total = float(items[-1].get("start", 0)) + float(items[-1].get("duration", 0))
    per = max(60, total / max(1, n))
    chapters = []
    idx = 0
    for i in range(n):
        start = i * per
        buf = []
        while idx < len(items) and float(items[idx].get("start", 0)) < start + per:
            buf.append(items[idx].get("text", ""))
            idx += 1
        head = re.sub(r"\s+", " ", " ".join(buf)[:60]).strip()
        chapters.append({"start": fmt_ts(start), "title": head or f"パート{i+1}", "chars": len(" ".join(buf))})
    return chapters


YOUTUBE_SUMMARY_PROMPT = """あなたは授業動画の教材化アシスタントです。以下のYouTube字幕(時刻付き)を、
先生が授業で使える形に高精度要約してください。丸写し禁止、要約・言い換え、重要数値は保持。

【出力】
## 要約(5行)
## 章立て(表: 開始時刻|内容|授業での使い方)
## 授業活用案(導入何分で見せるか・止めて発問するポイント3つ・板書への転写一言)
## 注意(誤情報・著作権の確認点1行)

【字幕】
{transcript}
""".strip()


def build_summary_prompt(transcript_text: str, max_chars: int = 9000) -> str:
    return YOUTUBE_SUMMARY_PROMPT.format(transcript=transcript_text[:max_chars])


def summarize_long(router, provider_id: str, model: str, system: str, items: list[dict]) -> str:
    full = to_timestamped_text(items)
    chunks = chunk_text(full, 3500)
    if len(chunks) == 1:
        from core.ai.base import ChatMessage
        p = build_summary_prompt(full)
        return "".join(router.stream_chat(provider_id, model, system, [ChatMessage(role="user", text=p)]))
    from core.ai.base import ChatMessage
    partials = []
    for c in chunks:
        p = f"以下は動画の一部字幕です。3行で要点のみ要約してください(前置きなし):\n\n{c[:3500]}"
        partials.append("".join(router.stream_chat(provider_id, model, system, [ChatMessage(role="user", text=p)])))
    joined = "\n".join(f"・{x}" for x in partials)
    final = build_summary_prompt(joined + "\n\n(上は部分要約の束ね。全体として整合させよ)", 9000)
    return "".join(router.stream_chat(provider_id, model, system, [ChatMessage(role="user", text=final)]))
