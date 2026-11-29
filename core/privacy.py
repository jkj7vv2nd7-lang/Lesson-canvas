"""個人情報(PII)自動検出・マスキング: 文科省生成AIガイドライン準拠支援。"""
from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:0\d{1,4}[-\s]?\d{1,4}[-\s]?\d{3,4})")
_HONORIFIC_NAME_RE = re.compile(r"([一-龥ぁ-んァ-ヶ]{1,5})(?:さん|くん|ちゃん|君|氏)")
_STUDENT_ID_RE = re.compile(r"(?:\d年\d組\d+番|学籍番号[:：]?\s*\w+|出席番号[:：]?\s*\d+)")


def mask_pii(text: str) -> tuple[str, list[str]]:
    """テキスト内の個人情報らしき記述をマスキングし、(masked_text, 検出種別リスト) を返す。"""
    if not text:
        return "", []
    found: list[str] = []
    out = text

    if _EMAIL_RE.search(out):
        found.append("メールアドレス")
        out = _EMAIL_RE.sub("[メール]", out)

    if _PHONE_RE.search(out):
        found.append("電話番号")
        out = _PHONE_RE.sub("[電話番号]", out)

    if _STUDENT_ID_RE.search(out):
        found.append("クラス・出席番号")
        out = _STUDENT_ID_RE.sub("[児童番号]", out)

    name_map: dict[str, str] = {}

    def _repl_name(m: re.Match) -> str:
        raw = m.group(1)
        if raw in ("みな", "皆", "お父", "お母", "お兄", "お姉", "先生", "お友"):
            return m.group(0)
        if raw not in name_map:
            idx = len(name_map)
            label = chr(ord("A") + (idx % 26))
            name_map[raw] = f"[児童{label}]"
        return name_map[raw]

    new_out = _HONORIFIC_NAME_RE.sub(_repl_name, out)
    if name_map:
        found.append(f"児童名({len(name_map)}件)")
        out = new_out

    return out, found
