"""時間割付エンジン: 総時数(45/50分)から導入・展開・まとめを自動配分する。"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class TimeBox:
    phase: str
    minutes: int
    purpose: str


PRESETS = {
    "45分_定番": [("導入", 5, "課題把握・見通し"), ("展開①", 10, "自力解決"), ("展開②", 15, "対話・練り上げ"), ("まとめ", 10, "適用・振り返り"), ("予備", 5, "緩衝・個別支援")],
    "45分_探究型": [("導入", 8, "問い立て"), ("探究", 22, "実験・対話"), ("まとめ", 10, "一般化"), ("予備", 5, "次時予告")],
    "50分_定番": [("導入", 5, "課題把握"), ("展開①", 12, "自力解決"), ("展開②", 18, "対話・練り上げ"), ("まとめ", 10, "適用・振り返り"), ("予備", 5, "緩衝")],
    "50分_講義少なめ": [("導入", 7, "問い"), ("活動1", 15, "個人→ペア"), ("活動2", 15, "全体練り上げ"), ("まとめ", 13, "評価・振り返り")],
}


def auto_timebox(total_min: int = 45, style: str = "定番") -> list[TimeBox]:
    key = f"{total_min}分_{style}"
    if key in PRESETS:
        return [TimeBox(p, m, u) for p, m, u in PRESETS[key]]
    # 汎用配分: 導入10%・展開70%・まとめ20%
    intro = max(5, round(total_min * 0.12))
    summary = max(8, round(total_min * 0.22))
    main = total_min - intro - summary - 5
    return [
        TimeBox("導入", intro, "課題把握・見通し"),
        TimeBox("展開①", main // 2, "自力解決"),
        TimeBox("展開②", main - main // 2, "対話・練り上げ"),
        TimeBox("まとめ", summary, "適用・振り返り"),
        TimeBox("予備", 5, "緩衝・個別支援"),
    ]


def timebox_table_md(boxes: list[TimeBox]) -> str:
    lines = ["|展開|時間|ねらい|", "|---|---|---|"]
    t = 0
    for b in boxes:
        lines.append(f"|{b.phase}|{t+1}〜{t+b.minutes}分（{b.minutes}分）|{b.purpose}|")
        t += b.minutes
    return "\n".join(lines)
