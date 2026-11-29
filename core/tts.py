"""音声読み上げ: サーバーTTS(edge-tts/gTTS)＋ブラウザTTS＋2人掛け合い導入音声。"""
from __future__ import annotations

import html
import io
import json
import re


VOICES = [
    ("ja-JP-NanamiNeural", "ななみ(女性・標準)"),
    ("ja-JP-KeitaNeural", "けいた(男性・標準)"),
    ("ja-JP-AoiNeural", "あおい(女性・明るめ)"),
    ("en-US-AriaNeural", "Aria(英語・女性)"),
]


def clean_for_tts(md: str, max_chars: int = 1500) -> str:
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"[#|>*\\-]", " ", t)
    t = re.sub(r"\[.*?\]\(.*?\)", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:max_chars]


def narration_from_master(master_md: str) -> dict[str, str]:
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


def dialogue_from_master(title: str, master_md: str) -> list[tuple[str, str]]:
    """NotebookLM風の『先生＋児童』2人掛け合い導入台本(各行: (話者, セリフ))を生成。"""
    m_goal = re.search(r"## 2\. 本時の目標([\s\S]*?)(?=## |$)", master_md)
    goal_txt = clean_for_tts(m_goal.group(1), 160) if m_goal else "今日のテーマをいっしょに考えます"
    m_flow = re.search(r"## 4\. 展開([\s\S]*?)(?=## |$)", master_md)
    intro_hint = "身近な場面から考えてみよう"
    if m_flow:
        lines = [ln for ln in m_flow.group(1).split("\n") if "|" in ln and not ln.strip().startswith("|時間") and "---" not in ln]
        if lines:
            cells = [c.strip() for c in lines[0].strip("|").split("|")]
            if len(cells) >= 2 and cells[1]:
                intro_hint = clean_for_tts(cells[1], 100)
    return [
        ("先生", f"みなさんこんにちは！今日は「{title}」の授業を始めます。"),
        ("児童", "先生、今日はどんなことを調べるんですか？"),
        ("先生", f"いい質問だね。まずは「{intro_hint}」から考えてみよう。"),
        ("児童", "なるほど！生活の中でも関係がありそうですね。"),
        ("先生", f"その通り！今日のゴールは、{goal_txt}。さあ、ペアやグループでも予想を話し合ってみよう！"),
    ]


def browser_button(text: str, label: str = "日本語", lang: str = "ja-JP", rate: float = 1.0) -> str:
    safe_text_js = json.dumps((text or "")[:2000])
    safe_lang_js = json.dumps(lang)
    safe_rate = max(0.5, min(2.0, float(rate)))
    safe_label = html.escape(label)
    return (
        f"<button id='ttsBtn' style='padding:8px 16px;border-radius:8px;border:1px solid #ccc;cursor:pointer'>"
        f"🔊 ブラウザで読み上げ({safe_label})</button>"
        f"<script>document.getElementById('ttsBtn').onclick=function(){{"
        f"const u=new SpeechSynthesisUtterance({safe_text_js});"
        f"u.lang={safe_lang_js};u.rate={safe_rate};"
        f"speechSynthesis.cancel();speechSynthesis.speak(u);}};</script>"
    )


def browser_dialogue_button(turns: list[tuple[str, str]], rate: float = 1.0) -> str:
    """2人掛け合い台本をブラウザのWeb Speech APIで連続再生（声の高さで話者を表現）。"""
    payload = json.dumps([{"speaker": s, "text": t} for s, t in turns])
    safe_rate = max(0.5, min(2.0, float(rate)))
    return (
        "<button id='dlgBtn' style='padding:8px 16px;border-radius:8px;border:1px solid #2B5876;background:#f0f6fa;cursor:pointer'>"
        "🎙️ ブラウザで2人掛け合い再生</button>"
        f"<script>document.getElementById('dlgBtn').onclick=function(){{"
        f"const turns={payload};speechSynthesis.cancel();"
        f"turns.forEach(function(item){{"
        f"const u=new SpeechSynthesisUtterance(item.text);"
        f"u.lang='ja-JP';u.rate={safe_rate};"
        f"u.pitch=(item.speaker==='先生')?0.95:1.25;"
        f"speechSynthesis.speak(u);}});}};</script>"
    )


async def _edge_synthesize(text: str, voice: str, rate: str = "+0%") -> bytes:
    import edge_tts
    buf = io.BytesIO()
    comm = edge_tts.Communicate(text, voice, rate=rate)
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    buf.seek(0)
    return buf.getvalue()


def _run_async(coro):
    import asyncio
    try:
        asyncio.get_running_loop()
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(asyncio.run, coro).result()
    except RuntimeError:
        return asyncio.run(coro)


def synthesize_mp3(text: str, voice: str = "ja-JP-NanamiNeural", rate_pct: int = 0) -> tuple[bytes | None, str]:
    text = (text or "").strip()
    if not text:
        return None, "empty"
    rate = f"{rate_pct:+d}%"
    try:
        import edge_tts  # noqa
        mp3 = _run_async(_edge_synthesize(text[:2000], voice, rate))
        if mp3 and len(mp3) > 1000:
            return mp3, f"edge-tts:{voice}"
    except Exception:
        pass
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


def synthesize_dialogue_mp3(
    turns: list[tuple[str, str]],
    teacher_voice: str = "ja-JP-KeitaNeural",
    student_voice: str = "ja-JP-AoiNeural",
    rate_pct: int = 0,
) -> tuple[bytes | None, str]:
    """2人掛け合い台本を交互音声の単一MP3に結合する。"""
    chunks: list[bytes] = []
    eng_used = ""
    for speaker, line in turns:
        v = teacher_voice if speaker == "先生" else student_voice
        mp3, eng = synthesize_mp3(line, v, rate_pct)
        if not mp3:
            return None, eng
        chunks.append(mp3)
        eng_used = eng.split(":")[0]
    return b"".join(chunks), f"{eng_used}(2人掛け合い)"
