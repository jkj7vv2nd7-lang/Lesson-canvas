"""逆向き設計(UbD)プロンプト: 評価→活動→教材の順で一気に設計する。"""

from __future__ import annotations
from .lesson_spec import LessonSpec
from .timebox import auto_timebox, timebox_table_md
from .misconceptions import misconceptions_prompt

COPYRIGHT = "本資料は教材・参考資料をもとにAIが要約・作成したものです。一次資料の著作権にご留意の上、配布前に内容をご確認ください。"

SYSTEM = """あなたは日本の学習指導要領に精通したベテラン授業デザイナー兼指導主事です。
逆向き設計で考えます: ①評価規準→②証拠(ワーク・発言・小テスト)→③学習活動→④教材・板書。
3観点(知識・技能/思考・判断・表現/主体的に学習に取り組む態度)を必ず明示。
教科書の丸写し禁止、要約・言い換え、出典明記。長大な前置き禁止、実用本文のみ。
""".strip()


def build_master_prompt(spec: LessonSpec, sources_text: str = "") -> str:
    boxes = auto_timebox(spec.minutes, spec.style)
    tb = timebox_table_md(boxes)
    mis = misconceptions_prompt(spec.subject)
    udl = "、".join(spec.udl) if spec.udl else "なし"
    return f"""{SYSTEM}

【授業スペック】
- {spec.label()} / 総時数:{spec.hour_total} / 本時:{spec.target_hour}({spec.minutes}分・{spec.style})
- ねらい: {spec.goal or '未記入(学習指導要領から補完)'}
- 実態: {spec.reality or '特記なし'}
- ICT: {spec.ict or '特になし'} / 配慮(UDL): {udl}

【時間割(厳守)】
{tb}

{mis}

【参考教材(要約して使うこと)】
{sources_text[:4000] if sources_text else 'なし'}

【一括出力せよ(すべてMarkdown、表は|で始め|で終われ、セル内改行禁止)】
## 1. 単元の位置づけ(3行)
## 2. 本時の目標(3観点で箇条書き)
## 3. 評価規準と証拠(表: 観点|規準|証拠の集め方)
## 4. 展開(表: 時間|学習活動|教師の発問・手立て|評価・つまずき対応)
## 5. 板書計画(```textで囲む)
## 6. ワークシート設問(番号付き5問＋振り返り2行)
## 7. 出口チケット(3分小テスト3問＋解答・配点)
## 8. 個別配慮(基礎/標準/発展への振り分け一言ずつ)
末尾に「{COPYRIGHT}」を付すこと。
""".strip()


def build_reflect_prompt(spec_label: str, memo: str, artifact_md: str) -> str:
    return f"""あなたは授業リフレクションの伴走者です。以下を踏まえ、次時の改善案を具体的に3点だけ提案してください。
前置きなし、箇条書き＋各30字以内の実行手順つきで。

【授業】{spec_label}
【授業後メモ(子どもの反応・つまずき)】{memo}
【今回の指導案抜粋】{artifact_md[:3000]}
""".strip()
