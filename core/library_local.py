"""ローカル共有ライブラリ: Supabase不要。data/library.json に保存。"""

from __future__ import annotations
import json, os, time
from pathlib import Path

LIB_PATH = Path(__file__).resolve().parent.parent / "data" / "library.json"


def _load() -> list[dict]:
    if not LIB_PATH.exists():
        return []
    try:
        return json.loads(LIB_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save(items: list[dict]) -> None:
    LIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIB_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def add_entry(teacher: str, grade: str, subject: str, unit: str, title: str, body_md: str) -> dict:
    items = _load()
    e = {"id": str(int(time.time()*1000)), "teacher": teacher, "grade": grade,
         "subject": subject, "unit": unit, "title": title, "body_md": body_md}
    items.insert(0, e)
    _save(items)
    return e


def list_entries(grade: str = "", subject: str = "", q: str = "") -> list[dict]:
    items = _load()
    out = []
    for e in items:
        if grade and grade != "すべて" and e.get("grade") != grade:
            continue
        if subject and subject != "すべて" and e.get("subject") != subject:
            continue
        if q and q not in (e.get("title","")+e.get("body_md","")+e.get("unit","")):
            continue
        out.append(e)
    return out
