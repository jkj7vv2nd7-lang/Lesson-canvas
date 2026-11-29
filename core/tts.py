"""音声読み上げ: サーバーTTS(edge-tts/gTTS)＋ブラウザTTS fallback。"""
from __future__ import annotations
import io, re, html


VOICES = [
    ("ja-JP-NanamiNeural", "ななみ(女性・標準)"),
    ("ja-JP-KeitaNeural", "けいた(男性・標準)"),
    ("ja-JP-AoiNeural", "あおい(女性・明るめ)"),
    ("en-US-AriaNeural", "Aria(英語・女性)"),
]

BROWSER_TTS_HTML = """<button onclick='(()=>{{const t=`{TEXT}`;const u=new SpeechSynthesisUtterance(t);u.lang='{LANG}';u.rate={RATE};speechSynthesis.cancel();speechSynthesis.speak(u);}})()'
style='padding:8px 16px;border-radius:8px;border:1px solid #ccc;cursor:pointer'>🔊 ブラウザで読み上げ({LABEL})</button>
""".strip()


def clean_for_tts(md: str, max_chars: int = 1500) -> str:
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#|>*\\-]", " ", t)
    t = re.sub(r"\[.*?\]\(.*?\)", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:max_chars]


def narration_from_master(master_md: str) -> dict[str, str]:
    """めあて・展開・振り返りを読み上げ台本化。"""
    def grab(pat: str) -> str:
        m = re.search(pat, master_md, flags=re.S)
        return (m.group(1).strip()[:600] if m else "")
    goal = grab(r"## 2\. 本時の目標([\s\S]*?)(?=## |$)")
    flow = grab(r"## 4\. 展開([\s\S]*?)(?=## |$)")
    wrap = grab(r"## 6\. ワークシート設問([\s\S]*?)(?=## |$)")
    full = f"今日のめあてです。{goal} 次に流れです。{flow} 最後にワークの確認です。{wrap}"
    return {
        "めあて": clean_for_tts(goal or master_md[:600], 800),
        "全体ナレーション": clean_for_tts(full, 1500),
        "ワーク読み上げ": clean_for_tts(wrap or master_md[:800], 1000),
    }


def browser_button(text: str, label: str = "日本語", lang: str = "ja-JP", rate: float = 1.0) -> str:
    safe = html.escape(text.replace("`", " ").replace("\\", " "))[:2000]
    return BROWSER_TTS_HTML.format(TEXT=safe, LANG=lang, RATE=rate, LABEL=html.escape(label))


async def _edge_synthesize(text: str, voice: str, rate: str = "+0%") -> bytes:
    import edge_tts
    buf = io.BytesIO()
    comm = edge_tts.Communicate(text, voice, rate=rate)
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    buf.seek(0)
    return buf.getvalue()


def synthesize_mp3(text: str, voice: str = "ja-JP-NanamiNeural", rate_pct: int = 0) -> tuple[bytes | None, str]:
    """(mp3_bytes or None, engine名) を返す。失敗時は None。"""
    text = (text or "").strip()
    if not text:
        return None, "empty"
    rate = f"{rate_pct:+d}%"
    # 1) edge-tts
    try:
        import asyncio, edge_tts  # noqa
        mp3 = asyncio.run(_edge_synthesize(text[:2000], voice, rate))
        if mp3 and len(mp3) > 1000:
            return mp3, f"edge-tts:{voice}"
    except Exception:
        pass
    # 2) gTTS
    try:
        from gtts import gTTS
        lang = "en" if voice.startswith("en-") else "ja"
        buf = io.BytesIO()
        gTTS(text[:1000], lang=lang).write_to_fp(buf)
        buf.seek(0)
        data = buf.getvalue()
        if len(data) > 1000:
            return data, "gTTS"
    except Exception:
        pass
    return None, "unavailable(ブラウザ読み上げを利用)"
