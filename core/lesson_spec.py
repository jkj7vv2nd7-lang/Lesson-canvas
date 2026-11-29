"""授業スペック: 高性能教師が3タップで入れられる統一入力。"""

from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class LessonSpec:
    grade: str = ""
    subject: str = "算数"
    unit: str = ""
    hour_total: str = "45分×6時間"
    target_hour: str = "第3時"
    goal: str = ""
    reality: str = ""
    ict: str = ""
    udl: list[str] = field(default_factory=list)  # ふりがな/英語/大文字/読み上げ等
    minutes: int = 45
    style: str = "定番"  # 定番/探究型/講義少なめ
    sources_text: str = ""

    def label(self) -> str:
        bits = [b for b in [self.grade, self.subject, self.unit, self.target_hour] if b]
        return "・".join(bits) if bits else "授業スペック"


UDL_OPTIONS = ["ふりがな配慮", "やさしい日本語", "英語併記(ALT向け)", "大文字・行間広め", "読み上げ用テキスト同梱"]
