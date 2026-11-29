"""Google Classroom連携: API投稿＋コピペ fallback の二段構え。"""
from __future__ import annotations
import re


def build_coursework(title: str, description: str, max_points: int = 100,
                     due_date: str = "", materials_links: list[str] | None = None) -> dict:
    body: dict = {
        "title": title[:200],
        "description": description[:5000],
        "workType": "ASSIGNMENT",
        "state": "PUBLISHED",
        "maxPoints": max_points,
    }
    if due_date:
        m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", due_date.strip())
        if m:
            body["dueDate"] = {"year": int(m.group(1)), "month": int(m.group(2)), "day": int(m.group(3))}
            body["dueTime"] = {"hours": 23, "minutes": 59}
    mats = []
    for u in (materials_links or []):
        u = u.strip()
        if u.startswith("http"):
            mats.append({"link": {"url": u}})
    if mats:
        body["materials"] = mats
    return body


def coursework_from_master(title: str, master_md: str, max_points: int = 100, due_date: str = "") -> dict:
    # 出口チケット部分を抜き出して課題文に
    m = re.search(r"## 7\. 出口チケット([\s\S]{0,1500})", master_md)
    exit_part = m.group(1).strip()[:1200] if m else ""
    desc = (
        f"【授業課題】{title}\n\n"
        f"めあてと手順は配布プリント/スライドを確認してください。\n\n"
        f"--- 出口チケット ---\n{exit_part}\n\n"
        f"提出: この課題に回答を入力/写真添付で提出。"
    )
    return build_coursework(title, desc, max_points, due_date)


def get_classroom_service():
    """st.secrets['google'] に service_account_info か OAuth があれば接続。なければ例外(呼出側でfallback)。"""
    import streamlit as st
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except Exception as e:
        raise RuntimeError(f"Google連携ライブラリ未導入: pip install google-api-python-client google-auth ({e})")
    sec = st.secrets.get("google", {})
    if "service_account_info" in sec:
        creds = service_account.Credentials.from_service_account_info(
            dict(sec["service_account_info"]),
            scopes=["https://www.googleapis.com/auth/classroom.coursework.students",
                    "https://www.googleapis.com/auth/classroom.announcements",
                    "https://www.googleapis.com/auth/classroom.courses.readonly"],
            subject=sec.get("impersonate_teacher_email", None) or None,
        )
        return build("classroom", "v1", credentials=creds)
    raise RuntimeError("st.secrets['google'] 未設定。管理者は .streamlit/secrets.toml に [google] を設定してください。")


def list_courses_fallback() -> list[dict]:
    try:
        svc = get_classroom_service()
        res = svc.courses().list(pageSize=50, courseStates=["ACTIVE"]).execute()
        return res.get("courses", [])
    except Exception as e:
        raise e


SETUP_GUIDE = """### Google Classroom連携セットアップ(管理者1回のみ)
1. Google Cloudで Classroom API を有効化
2. サービスアカウント作成→ドメイン全体の委任(Workspaceの場合) or OAuthクライアント作成
3. `.streamlit/secrets.toml` に以下を追加:
```toml
[google]
impersonate_teacher_email = "teacher@school.ed.jp"
[google.service_account_info]
# サービスアカウントJSONの中身を貼付
```
4. 要件追加: `pip install google-api-python-client google-auth google-auth-oauthlib`
※ 未設定でも「コピペ用課題文＋リンク生成」で今日から使えます。
"""
