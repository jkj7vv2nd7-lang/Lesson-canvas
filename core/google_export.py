"""Google Docs / Slides エクスポート: サービスアカウント設定時に直接書き出し。"""
from __future__ import annotations

from core.md_parse import extract_code_blocks, extract_tables, split_into_sections


def _get_google_creds(scopes: list[str]):
    import streamlit as st
    from google.oauth2 import service_account

    sec = st.secrets.get("google", {})
    if "service_account_info" not in sec:
        raise RuntimeError(
            "st.secrets['google'] 未設定です。Classroomタブの管理者セットアップガイドを参照してください。"
        )
    return service_account.Credentials.from_service_account_info(
        dict(sec["service_account_info"]),
        scopes=scopes,
        subject=sec.get("impersonate_teacher_email", None) or None,
    )


def export_to_google_doc(title: str, content_md: str) -> str:
    """Google Docs を新規作成して本文を書き込み、URLを返す。"""
    from googleapiclient.discovery import build

    creds = _get_google_creds(["https://www.googleapis.com/auth/documents"])
    docs = build("docs", "v1", credentials=creds)
    doc = docs.documents().create(body={"title": title[:120]}).execute()
    doc_id = doc["documentId"]
    docs.documents().batchUpdate(
        documentId=doc_id,
        body={"requests": [{"insertText": {"location": {"index": 1}, "text": content_md}}]},
    ).execute()
    return f"https://docs.google.com/document/d/{doc_id}/edit"


def export_to_google_slides(title: str, content_md: str) -> str:
    """Google Slides を新規作成してセクションごとのスライドを追加し、URLを返す。"""
    from googleapiclient.discovery import build

    creds = _get_google_creds(["https://www.googleapis.com/auth/presentations"])
    slides_api = build("slides", "v1", credentials=creds)
    pres = slides_api.presentations().create(body={"title": title[:120]}).execute()
    pres_id = pres["presentationId"]

    sections = split_into_sections(content_md)
    requests = []
    for idx, sec in enumerate(sections[:8], 1):
        slide_id = f"lesson_slide_{idx}"
        title_id = f"lesson_title_{idx}"
        body_id = f"lesson_body_{idx}"
        code_blocks = extract_code_blocks(sec.body_lines)
        tables = extract_tables(sec.body_lines)
        if code_blocks:
            body_txt = code_blocks[0]
        elif tables and len(tables[0]) >= 2:
            body_txt = "\n".join("｜".join(r[:3]) for r in tables[0][1:])
        else:
            body_txt = "\n".join(sec.body_lines[:8])

        requests.extend([
            {
                "createSlide": {
                    "objectId": slide_id,
                    "slideLayoutReference": {"predefinedLayout": "TITLE_AND_BODY"},
                    "placeholderIdMappings": [
                        {"layoutPlaceholder": {"type": "TITLE", "index": 0}, "objectId": title_id},
                        {"layoutPlaceholder": {"type": "BODY", "index": 0}, "objectId": body_id},
                    ],
                }
            },
            {"insertText": {"objectId": title_id, "text": sec.heading[:100]}},
            {"insertText": {"objectId": body_id, "text": (body_txt or "（内容なし）")[:1500]}},
        ])

    if requests:
        slides_api.presentations().batchUpdate(
            presentationId=pres_id, body={"requests": requests}
        ).execute()
    return f"https://docs.google.com/presentation/d/{pres_id}/edit"
