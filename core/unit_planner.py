"""単元ツリー設計: 1単元まるごと計画→各時の本時案へ連続展開する。"""
from __future__ import annotations

import re

from core.lesson_spec import LessonSpec
from core.md_parse import extract_tables


def parse_hour_count(hour_total: str, default: int = 6) -> int:
    m = re.search(r"(\d+)\s*時間", hour_total or "")
    if m:
        return max(1, min(20, int(m.group(1))))
    return default


def build_unit_plan_prompt(spec: LessonSpec, sources_text: str = "") -> str:
    n_hours = parse_hour_count(spec.hour_total, 6)
    return f"""あなたは学習指導要領に精通した授業デザイナーです。以下の単元を{n_hours}時間構成の「単元指導計画」として設計してください。

【単元スペック】
- 学年・教科・単元: {spec.grade} {spec.subject}「{spec.unit}」
- 総時数: {n_hours}時間（1コマ{spec.minutes}分・{spec.style}）
- 単元のねらい: {spec.goal or '学習指導要領に基づき補完'}
- 児童生徒の実態: {spec.reality or '特記なし'}

【参考資料】
{sources_text[:3000] if sources_text else 'なし'}

【出力形式(厳守)】
## 単元の目標(3観点)
- 知識・技能: ...
- 思考・判断・表現: ...
- 主体的に学習に取り組む態度: ...

## 単元指導計画
|時限|本時のねらい|主な学習活動|評価観点|次時への接続|
|---|---|---|---|---|
第1時〜第{n_hours}時まで{n_hours}行すべて出力すること。セル内改行は禁止。
""".strip()


def demo_unit_plan_md(spec: LessonSpec) -> str:
    n_hours = parse_hour_count(spec.hour_total, 6)
    rows = [
        "|時限|本時のねらい|主な学習活動|評価観点|次時への接続|",
        "|---|---|---|---|---|",
    ]
    samples = [
        ("場面から概数の必要性を捉える", "生活の大きな数を比べる", "主体性", "切り捨て・切り上げへ"),
        ("四捨五入の意味と手続きを知る", "数直線で近い方を探す", "知識・技能", "上から2桁の概数へ"),
        ("目的に応じて概数の仕方を選ぶ", "見積りの場面を比較する", "思考・判断・表現", "和・差の見積りへ"),
        ("概数を使って和や差を見積もる", "買い物計算で確かめる", "知識・技能", "積・商の見積りへ"),
        ("生活課題に概数を活用し説明する", "グループで条件を議論", "思考・判断・表現", "単元まとめへ"),
        ("単元のまとめと振り返りを行う", "確認テストと自己評価", "主体性", "次の単元へ"),
    ]
    for i in range(n_hours):
        g, a, v, nxt = samples[i % len(samples)]
        rows.append(f"|第{i+1}時|{spec.unit}：{g}|{a}|{v}|{nxt}|")
    return f"""## 単元の目標(3観点)
- 知識・技能: {spec.unit}の基本的な仕組みと手続きを身につける。
- 思考・判断・表現: 目的に応じて適切な方法を選び理由を説明できる。
- 主体的に学習に取り組む態度: 生活とのつながりを考え粘り強く取り組む。

## 単元指導計画
""" + "\n".join(rows)


def parse_unit_tree(unit_md: str) -> list[dict]:
    """単元指導計画のMarkdown表を [{hour, goal, activity, view, next}] に変換。"""
    tables = extract_tables(unit_md.split("\n"))
    if not tables:
        return []
    rows = tables[0]
    if len(rows) < 2:
        return []
    out = []
    for r in rows[1:]:
        out.append({
            "hour": r[0] if len(r) > 0 else "",
            "goal": r[1] if len(r) > 1 else "",
            "activity": r[2] if len(r) > 2 else "",
            "view": r[3] if len(r) > 3 else "",
            "next": r[4] if len(r) > 4 else "",
        })
    return out
