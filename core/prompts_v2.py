"""逆向き設計(UbD)プロンプト + 根拠リンク(Citation) + 3段階レベル別ワークシート生成。"""

from __future__ import annotations

import re

from .lesson_spec import LessonSpec
from .misconceptions import misconceptions_prompt
from .timebox import auto_timebox, timebox_table_md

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
    cite_rule = (
        "\n- 参考教材に `[出典N: ...]` がある場合は、該当記述の末尾に `[出典N]` の形で根拠番号を必ず付記すること。"
        if "[出典" in (sources_text or "")
        else ""
    )
    return f"""【授業スペック】
- {spec.label()} / 総時数:{spec.hour_total} / 本時:{spec.target_hour}({spec.minutes}分・{spec.style})
- ねらい: {spec.goal or '未記入(学習指導要領から補完)'}
- 実態: {spec.reality or '特記なし'}
- ICT: {spec.ict or '特になし'} / 配慮(UDL): {udl}{cite_rule}

【時間割(厳守)】
{tb}

{mis}

【参考教材(要約して使うこと)】
{sources_text[:6000] if sources_text else 'なし'}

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


def build_differentiated_prompt(title: str, master_md: str) -> str:
    return f"""以下の本時指導案をもとに、同じ単元・同じねらいのまま難易度と足場かけを変えた**3段階のワークシート**を同時作成してください。
必ず以下の3つの見出しをそのまま使い、各レベルで番号付き設問(1. 〜 4.)と振り返り1行を出力してください。

===基礎===
(ヒント・穴埋め・やさしい語彙を中心にした4問)

===標準===
(本時の標準的な定着を測る4問)

===発展===
(理由説明・比較・生活応用を含む思考力重視の4問)

【授業】{title}
【指導案】
{master_md[:4000]}
""".strip()


def parse_differentiated_tiers(raw_text: str) -> dict[str, str]:
    tiers = {"基礎": "", "標準": "", "発展": ""}
    for name in ("基礎", "標準", "発展"):
        m = re.search(rf"===\s*{name}\s*===\s*([\s\S]*?)(?====\s*(?:基礎|標準|発展)\s*===|$)", raw_text)
        if m:
            tiers[name] = f"## ワークシート（{name}コース）\n" + m.group(1).strip()
    return tiers


def demo_differentiated_tiers(title: str) -> dict[str, str]:
    return {
        "基礎": f"""## {title} ワークシート（基礎コース）
1. 【ヒント: 3けた目を見て切り上げ・切り捨てを決めよう】3278を上から2けたのがい数にすると（　　　）になります。
2. 5129を千の位までのがい数にしましょう。答え：（　　　）
3. 「だいたい」でよい場面に〇をつけましょう。（ ア: テストの点数　イ: おまつりの人数 ）
4. 今日わかったことを1つ書きましょう。
振り返り: 今日できたこと（　　　　　　　　　　）""",
        "標準": f"""## {title} ワークシート（標準コース）
1. 3278を上から2桁の概数にしなさい。
2. 5129を千の位までの概数にしなさい。
3. 身の回りで「概数」が使われている場面を1つ書きなさい。
4. 問1でその桁に決めた理由を「〜だから」を使って書きなさい。
振り返り: 分かったこと / まだもやもやすること""",
        "発展": f"""## {title} ワークシート（発展コース）
1. 3278人を「約3000人」と言う場合と「約3300人」と言う場合では、それぞれどんな場面がふさわしいか比べなさい。
2. 買い物で「予算1000円以内で買えるか」確かめるとき、切り上げ・切り捨て・四捨五入のどれを使うと安全か理由とともに説明しなさい。
3. 四捨五入して上から2桁の概数にしたとき「4700」になる整数の範囲を「以上・未満」を使って答えなさい。
4. 友だちに概数の良さを説明するならどんな言葉で伝えますか。
振り返り: 自分の考えが深まった点 / 次に試したいこと""",
    }
