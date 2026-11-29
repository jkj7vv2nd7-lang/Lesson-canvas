"""授業デザインストゥディオ v2 — 5分で回る、45分で光る。
逆向き設計×時間自動割付×つまずき先回り×単元ツリー×根拠RAG×3段階ワーク×Ollamaローカル対応。
"""
from __future__ import annotations

import io
import os
import sys
import zipfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))

import streamlit as st

st.set_page_config(page_title="授業デザインストゥディオ v2", page_icon="⚡", layout="wide")

from core.ai.ollama_provider import list_local_models
from core.classroom import SETUP_GUIDE, coursework_from_master
from core.demo_templates import DEMO_MD
from core.errors import friendly_error_message
from core.lesson_spec import LessonSpec, UDL_OPTIONS
from core.library_local import add_entry, delete_entry, list_entries
from core.misconceptions import misconceptions_prompt
from core.privacy import mask_pii
from core.prompts_v2 import (
    SYSTEM,
    build_differentiated_prompt,
    build_master_prompt,
    build_reflect_prompt,
    demo_differentiated_tiers,
    parse_differentiated_tiers,
)
from core.rag import format_cited_context
from core.sources import (
    Material,
    fetch_url_material,
    image_to_material,
    materials_to_text,
    pdf_to_material,
)
from core.theme import COLOR_MODES, DESIGN_STYLES, build_theme_css
from core.timebox import auto_timebox, timebox_table_md
from core.tts import (
    VOICES,
    browser_button,
    browser_dialogue_button,
    dialogue_from_master,
    narration_from_master,
    synthesize_dialogue_mp3,
    synthesize_mp3,
)
from core.unit_planner import (
    build_unit_plan_prompt,
    demo_unit_plan_md,
    parse_unit_tree,
)
from core.youtube import auto_chapters, extract_id, fetch_transcript, summarize_long, to_timestamped_text
from exporters.diagram_builder import DiagramError, build_board_image_svg, build_unit_map_svg
from exporters.docx_builder import clean_html_tags, markdown_to_docx, sanitize_filename
from exporters.pptx_builder import build_slide_outline_pptx
from exporters.worksheet_pdf import build_worksheet_pdf

# ---------- session ----------
for k, v in {
    "mats": [],
    "master_md": "",
    "unit_md": "",
    "spec_dict": {},
    "cited_refs": [],
    "pii_masked": [],
    "tiers": None,
}.items():
    if k not in st.session_state:
        st.session_state[k] = v


def _get_keys() -> dict[str, str]:
    keys = {}
    if gem_key:
        keys["gemini"] = gem_key
    if claude_key:
        keys["claude"] = claude_key
    if openai_key:
        keys["openai"] = openai_key
    if use_ollama and ollama_url:
        keys["ollama"] = ollama_url.strip()
    return keys


def _pick_router_and_model():
    from core.ai.router import AIRouter
    router = AIRouter(_get_keys())
    avail = router.available_providers()
    if not avail:
        return None, "", ""
    pid = st.session_state.get("selected_provider")
    model = st.session_state.get("selected_model")
    matched = next((p for p in avail if p.provider_id == pid), None)
    if matched is None:
        matched = avail[0]
        model = matched.models[0]
    if matched.provider_id == "ollama":
        custom = st.session_state.get("ollama_custom_model", "").strip()
        if custom:
            model = custom
        elif not model:
            model = matched.models[0]
    elif model not in matched.models:
        model = matched.models[0]
    return router, matched.provider_id, model


def _build_attachments() -> list[dict]:
    atts = []
    for m in st.session_state.mats:
        if m.data and (m.mime_type.startswith("image/") or m.mime_type == "application/pdf"):
            if len(m.data) <= 10 * 1024 * 1024:
                atts.append({"name": m.name, "mime_type": m.mime_type, "data": m.data})
    return atts


with st.sidebar:
    st.header("🎨 デザイン・テーマ")
    color_mode = st.selectbox("カラーモード", COLOR_MODES, index=0, key="ui_color_mode")
    design_style = st.selectbox("デザイン", list(DESIGN_STYLES.keys()), index=0, key="ui_design_style")
    st.markdown(build_theme_css(color_mode, design_style), unsafe_allow_html=True)

    st.divider()
    st.header("⚙️ AI設定")
    st.caption("クラウドAPIまたはOllama（完全ローカル・無料）を選択できます。")
    gem_key = st.text_input("Geminiキー", type="password", placeholder="AI Studioで取得")
    claude_key = st.text_input("Claudeキー(任意)", type="password")
    openai_key = st.text_input("OpenAIキー(任意)", type="password")

    use_ollama = st.toggle("🦙 Ollamaを使う(完全ローカル・無料)", value=False)
    ollama_url = "http://localhost:11434"
    ollama_models_detected: list[str] = []
    if use_ollama:
        ollama_url = st.text_input("Ollama URL", value="http://localhost:11434")
        ollama_models_detected = list_local_models(ollama_url)
        if ollama_models_detected:
            st.caption(f"検出モデル: {', '.join(ollama_models_detected[:4])}")
        else:
            st.caption("Ollama未起動またはモデル未取得（例: `ollama run gemma3:4b`）")

    _keys_now = _get_keys()
    if _keys_now:
        from core.ai.router import AIRouter
        _r = AIRouter(_keys_now)
        _avail = _r.available_providers()
        _p_map = {p.provider_id: p for p in _avail}
        _sel_p = st.selectbox(
            "優先AI",
            options=list(_p_map.keys()),
            format_func=lambda k: _p_map[k].display_name,
            key="selected_provider",
        )
        _model_opts = (
            ollama_models_detected
            if (_sel_p == "ollama" and ollama_models_detected)
            else _p_map[_sel_p].models
        )
        st.selectbox("モデル", options=_model_opts, key="selected_model")
        if _sel_p == "ollama":
            st.text_input("モデル名を手入力(任意)", placeholder="例: gemma3:4b", key="ollama_custom_model")

    auto_switch = st.toggle("🔄 失敗・上限時に他AIへ自動切替", value=True)
    use_demo = st.toggle("デモ生成で試す(キー・Ollama不要)", value=not bool(_keys_now))
    pii_guard = st.toggle("🛡️ 個人情報自動マスキング(推奨)", value=True)

    st.divider()
    st.subheader("📎 教材")
    up = st.file_uploader("PDF・画像(複数可)", type=["pdf", "jpg", "jpeg", "png"], accept_multiple_files=True)
    if up:
        for f in up:
            raw = f.getvalue()
            names = {m.name for m in st.session_state.mats}
            if f.name in names:
                continue
            if f.type == "application/pdf":
                st.session_state.mats.append(pdf_to_material(f.name, raw))
            else:
                st.session_state.mats.append(image_to_material(f.name, raw, f.type or "image/png"))
    url = st.text_input("参考URL・YouTube", placeholder="https://…")
    if st.button("URL取込", disabled=not url):
        try:
            with st.spinner("取得中…"):
                st.session_state.mats.append(fetch_url_material(url))
            st.success("取り込みました")
        except Exception as e:
            st.error(friendly_error_message(e))
    paste = st.text_area("テキスト貼付(教科書・指導書の抜粋など)", height=80, placeholder="ここに貼ると教材として使えます")
    if st.button("貼付を追加", disabled=not paste):
        st.session_state.mats.append(Material(f"貼付{len(st.session_state.mats)+1}", "text", "text/plain", None, paste[:6000]))
    if st.session_state.mats:
        st.caption("登録済み:")
        for m in st.session_state.mats:
            st.caption(f"・{m.name}({m.kind})")
        if st.button("教材クリア"):
            st.session_state.mats = []
            st.rerun()

    st.divider()
    if st.button("⏻ アプリを完全終了", use_container_width=True, help="バックグラウンドサーバーを停止して終了します"):
        st.success("アプリを終了しています…ブラウザのタブを閉じてください。")
        os._exit(0)

st.title("⚡ 授業デザインストゥディオ v2")
st.caption("単元ツリー × 根拠RAG × 3段階ワーク × 板書SVG × 2人掛け合い音声 × Ollamaローカル対応。")

# ---------- spec form (共通) ----------
SUBJECTS = ["算数", "国語", "理科", "社会", "英語", "音楽", "図工", "体育", "道徳", "総合", "学活"]
with st.expander("📝 ① 授業スペック(3タップ入力) — ここが高速化の核心", expanded=not bool(st.session_state.master_md)):
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        grade = st.text_input("学年", value=st.session_state.spec_dict.get("grade", "4年"))
    with c2:
        subject = st.selectbox("教科", SUBJECTS, index=0)
    with c3:
        unit = st.text_input("単元", value=st.session_state.spec_dict.get("unit", "がい数"))
    with c4:
        target = st.text_input("本時", value=st.session_state.spec_dict.get("target", "第3時"))
    d1, d2, d3 = st.columns(3)
    with d1:
        minutes = st.selectbox("1コマ", [45, 50], index=0)
    with d2:
        style = st.selectbox("型", ["定番", "探究型", "講義少なめ"], index=0)
    with d3:
        total = st.text_input("総時数", value="45分×6時間")
    goal = st.text_input("ねらい(任意・空でもAIが補完)", value=st.session_state.spec_dict.get("goal", ""), placeholder="例: 目的に応じて概数の仕方を選べる")
    reality = st.text_input("実態・気になる点(任意)", placeholder="例: 計算は得意だが文章題でつまずく")
    ict = st.text_input("ICT(任意)", placeholder="例: タブレットで数直線を共有")
    udl = st.multiselect("配慮(UDL)", UDL_OPTIONS, default=[])
    boxes = auto_timebox(minutes, style)
    st.info("⏱ 自動時間割\n\n" + timebox_table_md(boxes).replace("|", "\u2502"))
    st.caption(misconceptions_prompt(subject).split("\n")[0] + " ほか自動注入されます")

tab1, tab2, tab_unit, tab3, tab4, tab5 = st.tabs([
    "⚡ ② 5分クイック生成",
    "🎓 ③ 深掘り・編集",
    "🗺️ 単元ツリー",
    "📦 ④ 実行パック・3段階ワーク・共有",
    "🎬 YouTube高精度要約",
    "🔊 音声・Classroom・Google連携",
])


def _prepare_sources_and_privacy(spec: LessonSpec) -> tuple[LessonSpec, str, list[dict], list[str]]:
    masked_notes: list[str] = []
    safe_reality = spec.reality
    if pii_guard and safe_reality:
        safe_reality, det = mask_pii(safe_reality)
        masked_notes.extend(det)

    safe_spec = LessonSpec(
        spec.grade, spec.subject, spec.unit, spec.hour_total, spec.target_hour,
        spec.goal, safe_reality, spec.ict, spec.udl, spec.minutes, spec.style, "",
    )
    query = f"{spec.grade} {spec.subject} {spec.unit} {spec.target_hour} {spec.goal}"
    cited_ctx, refs = format_cited_context(st.session_state.mats, query, top_k=6)
    src_text = cited_ctx or materials_to_text(st.session_state.mats)
    if pii_guard and src_text:
        src_text, det2 = mask_pii(src_text)
        masked_notes.extend(det2)
    return safe_spec, src_text, refs, sorted(set(masked_notes))


def _call_ai(prompt: str, attachments: list[dict] | None = None) -> str:
    from core.ai.base import ChatMessage
    router, pid, model = _pick_router_and_model()
    if router is None:
        raise RuntimeError("利用可能なAIプロバイダーがありません")
    return router.chat_with_retry(
        pid,
        model,
        SYSTEM,
        [ChatMessage(role="user", text=prompt, attachments=attachments or [])],
        allow_provider_fallback=auto_switch,
    )


def _generate(spec: LessonSpec) -> str:
    safe_spec, src_text, refs, masked_notes = _prepare_sources_and_privacy(spec)
    st.session_state.cited_refs = refs
    st.session_state.pii_masked = masked_notes

    if use_demo or not _get_keys():
        return DEMO_MD
    prompt = build_master_prompt(safe_spec, src_text)
    try:
        return clean_html_tags(_call_ai(prompt, _build_attachments()))
    except Exception as e:
        st.error(friendly_error_message(e) + " → デモ見本を表示します")
        return DEMO_MD


with tab1:
    st.subheader("⚡ ワンクリックで8点セットを一括生成")
    st.caption("逆向き設計(評価→活動→教材)で、展開・板書・ワーク・出口チケットまで一気に作ります。添付資料は自動で根拠付きRAG参照されます。")
    if st.button("🚀 この条件で一括生成", type="primary", use_container_width=True):
        spec = LessonSpec(grade, subject, unit, total, target, goal, reality, ict, udl, minutes, style, "")
        st.session_state.spec_dict = {"grade": grade, "unit": unit, "target": target, "goal": goal}
        st.session_state.spec = spec
        st.session_state.tiers = None
        with st.spinner("設計中…(キーなしはデモ見本を即表示)"):
            st.session_state.master_md = _generate(spec)
        st.rerun()
    if st.session_state.pii_masked:
        st.info(f"🛡️ 個人情報保護: {', '.join(st.session_state.pii_masked)} を自動マスキングして処理しました。")
    if st.session_state.cited_refs:
        with st.expander(f"📚 参照した根拠ソース（上位{len(st.session_state.cited_refs)}チャンク）"):
            for r in st.session_state.cited_refs:
                st.markdown(f"- **[{r['tag']}] {r['source']} ({r['page']})** : {r['excerpt']}")
    if st.session_state.master_md:
        st.success("生成できました → ③で微調整、④で印刷・3段階ワーク・板書SVGに出力できます。")
        st.markdown(st.session_state.master_md[:3000] + ("\n\n…(以下③④で全文表示)" if len(st.session_state.master_md) > 3000 else ""))

with tab2:
    st.subheader("🎓 深掘り・編集（高性能教師向け）")
    if not st.session_state.master_md:
        st.info("まず②で生成してください。")
    else:
        edited = st.text_area("生成結果(直接編集OK・板書や発問を自分の言葉に)", value=st.session_state.master_md, height=500)
        cc1, cc2, cc3 = st.columns(3)
        with cc1:
            if st.button("💾 編集を保存", use_container_width=True):
                st.session_state.master_md = edited
                st.success("保存しました")
        with cc2:
            if st.button("🔍 厳しい指導主事レビュー", use_container_width=True):
                if not _get_keys() or use_demo:
                    st.warning("デモモードのためレビュー見本を表示します：3観点の具体化、発問の具体化、時間厳守を確認してください。")
                else:
                    rev_prompt = f"以下を新学習指導要領3観点・発問の具体性・学年適合性の観点で厳しく改善し改善後の全文のみ出力せよ:\n\n{edited[:6000]}"
                    try:
                        with st.spinner("レビュー中…"):
                            full = _call_ai(rev_prompt)
                        st.session_state.master_md = clean_html_tags(full)
                        st.success("改善版に更新しました")
                        st.rerun()
                    except Exception as e:
                        st.error(friendly_error_message(e))
        with cc3:
            add_q = st.text_input("追加指示(例: グループ活動多めに)", key="addq")
            if st.button("✨ 追加指示で作り直し", use_container_width=True, disabled=not add_q):
                if not _get_keys() or use_demo:
                    st.session_state.master_md = edited + f"\n\n> 追加要望({add_q})はデモモードでは手編集してください。"
                    st.rerun()
                else:
                    try:
                        with st.spinner("作り直し中…"):
                            full = _call_ai(edited[:5000] + f"\n\n【追加要望】{add_q}")
                        st.session_state.master_md = clean_html_tags(full)
                        st.rerun()
                    except Exception as e:
                        st.error(friendly_error_message(e))

with tab_unit:
    st.subheader("🗺️ 1単元まるごと設計 → 本時へ展開（単元ツリー）")
    st.caption("まず単元全体の見通しを作成し、任意の1時間を選んで本時案8点セットへワンクリック展開できます。")
    if st.button("🧭 単元指導計画を生成", type="primary"):
        spec_u = LessonSpec(grade, subject, unit, total, target, goal, reality, ict, udl, minutes, style, "")
        if use_demo or not _get_keys():
            st.session_state.unit_md = demo_unit_plan_md(spec_u)
        else:
            _, src_txt, _, _ = _prepare_sources_and_privacy(spec_u)
            try:
                with st.spinner("単元ツリーを作成中…"):
                    out = _call_ai(build_unit_plan_prompt(spec_u, src_txt))
                st.session_state.unit_md = clean_html_tags(out)
            except Exception as e:
                st.error(friendly_error_message(e))
                st.session_state.unit_md = demo_unit_plan_md(spec_u)
        st.rerun()

    if st.session_state.unit_md:
        st.markdown(st.session_state.unit_md)
        try:
            unit_svg = build_unit_map_svg(st.session_state.unit_md, title=f"{unit} 単元マップ")
            with st.expander("🗺️ 単元マップSVGプレビュー"):
                import streamlit.components.v1 as comp
                comp.html(unit_svg, height=480, scrolling=True)
                st.download_button("単元マップ(.svg)を保存", data=unit_svg.encode("utf-8"), file_name=f"{sanitize_filename(unit)}_map.svg")
        except DiagramError:
            pass

        tree = parse_unit_tree(st.session_state.unit_md)
        if tree:
            st.markdown("##### 各時を本時案へ展開")
            for idx, row in enumerate(tree):
                c_u1, c_u2 = st.columns([4, 1])
                with c_u1:
                    st.markdown(f"**{row['hour']}**: {row['goal']}（{row['activity']} / 観点: {row['view']}）")
                with c_u2:
                    if st.button("本時案を作成", key=f"ut_{idx}"):
                        spec_h = LessonSpec(grade, subject, unit, total, row["hour"], row["goal"], reality, ict, udl, minutes, style, "")
                        st.session_state.spec_dict = {"grade": grade, "unit": unit, "target": row["hour"], "goal": row["goal"]}
                        st.session_state.tiers = None
                        with st.spinner(f"{row['hour']}を生成中…"):
                            st.session_state.master_md = _generate(spec_h)
                        st.success(f"{row['hour']}の本時案を作成しました → ②・④タブで確認できます")
                        st.rerun()

with tab3:
    st.subheader("📦 実行パック(印刷・配布・投影・3段階ワーク)")
    if not st.session_state.master_md:
        st.info("まず②または単元ツリーで生成してください。")
    else:
        md = st.session_state.master_md
        title = f"{grade} {subject} {unit} {target}"
        safe_title = sanitize_filename(title) or "lesson"
        subtitle = f"{grade}｜{subject}｜{unit}｜{target}｜{minutes}分"
        with st.expander("📄 プレビュー全文", expanded=False):
            st.markdown(md)

        FOOT = "本資料は教材・参考資料をもとにAIが要約・作成したものです。一次資料の著作権にご留意の上、配布前に内容をご確認ください。"
        c1, c2, c3 = st.columns(3)
        with c1:
            try:
                buf = markdown_to_docx(title=title, subtitle=subtitle, content_text=md, footer_note=FOOT)
                st.download_button("📄 Word一式を保存", data=buf.getvalue(), file_name=f"{safe_title}.docx", use_container_width=True)
            except Exception as e:
                st.error(str(e))
        with c2:
            furigana = st.checkbox("ふりがな配慮PDF", value=("ふりがな配慮" in udl))
            ans = st.checkbox("解答つき(教師用)", value=True)
            try:
                pdf = build_worksheet_pdf(
                    title=title,
                    subtitle=subtitle,
                    content_text=md,
                    footer_note=FOOT,
                    include_answer_lines=True,
                    exclude_answer_sections=not ans,
                    furigana=furigana,
                )
                st.download_button("🖨 印刷用PDFを保存", data=pdf.getvalue(), file_name=f"{safe_title}.pdf", use_container_width=True)
            except Exception as e:
                st.error(f"PDF失敗: {e}")
        with c3:
            try:
                pptx = build_slide_outline_pptx(deck_title=title, content_text=md, footer_note=FOOT)
                st.download_button("📊 板書スライド(pptx)", data=pptx.getvalue(), file_name=f"{safe_title}.pptx", use_container_width=True)
            except Exception as e:
                st.error(f"PPTX失敗: {e}")

        st.divider()
        st.markdown("##### 🎨 黒板風 板書イメージ図（SVG）")
        try:
            board_svg = build_board_image_svg(md, title=f"{title} 板書")
            import streamlit.components.v1 as comp
            comp.html(board_svg, height=280, scrolling=True)
            st.download_button("🖼️ 板書SVGを保存", data=board_svg.encode("utf-8"), file_name=f"{safe_title}_board.svg")
        except DiagramError as de:
            st.caption(str(de))

        st.divider()
        st.markdown("##### 🎯 Diffit型 3段階レベル別ワークシート（基礎／標準／発展）")
        if st.button("✨ 3段階ワークシートを一括生成", use_container_width=True):
            if use_demo or not _get_keys():
                st.session_state.tiers = demo_differentiated_tiers(title)
            else:
                try:
                    with st.spinner("基礎・標準・発展の3コースを作成中…"):
                        raw_t = _call_ai(build_differentiated_prompt(title, md))
                    st.session_state.tiers = parse_differentiated_tiers(raw_t)
                except Exception as e:
                    st.error(friendly_error_message(e))
                    st.session_state.tiers = demo_differentiated_tiers(title)
            st.rerun()

        if st.session_state.tiers:
            t_cols = st.columns(3)
            z_buf = io.BytesIO()
            with zipfile.ZipFile(z_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for idx, (lvl, body) in enumerate(st.session_state.tiers.items()):
                    pdf_tier = build_worksheet_pdf(
                        title=f"{title}（{lvl}）",
                        subtitle=subtitle,
                        content_text=body or "（未生成）",
                        footer_note=FOOT,
                        include_answer_lines=True,
                        exclude_answer_sections=True,
                        furigana=(lvl == "基礎"),
                    )
                    zf.writestr(f"{safe_title}_{lvl}.pdf", pdf_tier.getvalue())
                    with t_cols[idx]:
                        st.caption(f"**{lvl}コース**" + ("（ふりがな自動付与）" if lvl == "基礎" else ""))
                        st.download_button(
                            f"📥 {lvl}PDF",
                            data=pdf_tier.getvalue(),
                            file_name=f"{safe_title}_{lvl}.pdf",
                            use_container_width=True,
                            key=f"tier_dl_{lvl}",
                        )
            z_buf.seek(0)
            st.download_button("📦 3段階PDFをまとめてZIP保存", data=z_buf.getvalue(), file_name=f"{safe_title}_3levels.zip")

        st.divider()
        st.markdown("##### 🔁 授業後リフレクション → 次時へ")
        memo = st.text_area("今日の子どもの反応・つまずきメモ", placeholder="例: 問4の理由付けで半数が詰まった", height=80)
        if st.button("次時の改善案を3点もらう"):
            safe_memo = mask_pii(memo)[0] if pii_guard else memo
            if not _get_keys() or use_demo:
                st.info("1) 理由の型(〜だから、〜より)を板書に残す 2) ペアで理由を言い合ってから書く 3) 出口チケット問2を次時導入に接続する")
            else:
                try:
                    with st.spinner("提案中…"):
                        full = _call_ai(build_reflect_prompt(title, safe_memo, md))
                    st.success(full)
                except Exception as e:
                    st.error(friendly_error_message(e))

        st.divider()
        st.markdown("##### 📚 校内共有（SQLite安全保存・ログイン不要）")
        tname = st.text_input("お名前", key="share_name")
        if st.button("この指導案を校内に共有保存", disabled=not tname):
            add_entry(tname, grade, subject, unit, title, md)
            st.success("SQLiteライブラリ( data/library.db )に保存しました")
        q = st.text_input("共有検索", placeholder="単元・キーワード", key="libq")
        for e in list_entries(grade="", subject="", q=q)[:10]:
            with st.container(border=True):
                st.markdown(f"**{e['title']}** — {e['teacher']}｜{e.get('grade','')} {e.get('subject','')} {e.get('unit','')}")
                with st.expander("見る・取り込む・削除"):
                    st.markdown((e.get("body_md") or "")[:4000])
                    bc1, bc2 = st.columns(2)
                    with bc1:
                        if st.button("この案を取り込む", key=f"imp_{e['id']}"):
                            st.session_state.master_md = e["body_md"]
                            st.rerun()
                    with bc2:
                        if st.button("🗑️ 削除", key=f"del_{e['id']}"):
                            delete_entry(e["id"])
                            st.rerun()

with tab4:
    st.subheader("🎬 YouTube高精度要約 — 時刻付き・章立て・授業活用案")
    st.caption("字幕を時刻付きで取得→長い動画は分割要約(map-reduce)→導入で何分見せるかまで提案。著作権は要約・リンク利用が前提です。")
    yt_url = st.text_input("YouTube URL", placeholder="https://www.youtube.com/watch?v=… / shortsも可", key="yt_url")
    c_yt1, c_yt2 = st.columns([1, 1])
    with c_yt1:
        n_ch = st.slider("章数", 3, 8, 5)
    with c_yt2:
        yt_mode = st.selectbox("要約モード", ["AI要約(キー必要)", "字幕＋章立てのみ(キー不要)"])
    if st.button("📥 字幕取得", type="primary", disabled=not yt_url):
        vid = extract_id(yt_url)
        if not vid:
            st.error("URLから動画IDを抽出できませんでした")
        else:
            try:
                with st.spinner("字幕取得中…"):
                    items = fetch_transcript(vid)
                    st.session_state.yt_items = items
                    st.session_state.yt_vid = vid
                st.success(f"取得成功: {len(items)}行")
            except Exception as e:
                st.error(friendly_error_message(e))
                st.caption("字幕なし・埋め込み無効の動画は取得できません。")
    if st.session_state.get("yt_items"):
        items = st.session_state.yt_items
        txt = to_timestamped_text(items)
        st.markdown(f"**動画ID**: `{st.session_state.get('yt_vid')}` / **字幕行数**: {len(items)} / **文字数**: 約{len(txt)}")
        chs = auto_chapters(items, n_ch)
        st.markdown("##### 章立て(自動)")
        st.table([{"開始": c["start"], "内容": c["title"]} for c in chs])
        with st.expander("字幕プレビュー(時刻付き)"):
            st.text(txt[:6000])
        if st.button("📝 授業活用要約を作る"):
            if yt_mode.startswith("字幕") or not _get_keys() or use_demo:
                demo_sum = f"## 要約(抜粋)\nこの動画は約{len(items)}発話で構成。導入{chs[0]['start']}〜のパートを5分視聴し、 `{chs[1]['title'][:30] if len(chs)>1 else ''}` で一時停止して発問する使い方が有効。\n\n## 授業活用案\n- 導入5分で冒頭のみ視聴→めあて提示\n- {chs[1]['start'] if len(chs)>1 else '02:00'}で停止→『なぜこうなる？』と予想させる\n- 振り返りで字幕の重要語を3つ想起させる"
                st.session_state.yt_summary = demo_sum
                st.markdown(demo_sum)
            else:
                router, pid, model = _pick_router_and_model()
                try:
                    with st.spinner("要約中…(長尺は分割要約)"):
                        out = summarize_long(router, pid, model, SYSTEM, items)
                    st.session_state.yt_summary = out
                    st.markdown(out)
                except Exception as e:
                    st.error(friendly_error_message(e))
        if st.session_state.get("yt_summary"):
            if st.button("この要約を教材として取り込む"):
                st.session_state.mats.append(Material(f"YouTube:{st.session_state.get('yt_vid')}", "text", "text/plain", None, st.session_state.yt_summary[:6000], yt_url))
                st.success("教材に追加しました → ②で生成に使えます")

with tab5:
    st.subheader("🔊 音声読み上げ・2人掛け合い導入音声・Google連携")
    if not st.session_state.master_md:
        st.info("まず②で生成してください。読み上げ台本・課題文の素材になります。")
    else:
        md5 = st.session_state.master_md
        title5 = f"{grade} {subject} {unit} {target}"
        safe_title5 = sanitize_filename(title5) or "lesson"

        st.markdown("##### 🎙️ NotebookLM風・2人掛け合い導入音声（先生＋児童）")
        turns = dialogue_from_master(title5, md5)
        with st.expander("掛け合い台本を見る"):
            for sp, line in turns:
                st.markdown(f"- **{sp}**: {line}")
        dc1, dc2 = st.columns(2)
        with dc1:
            if st.button("🎧 2人掛け合いMP3を生成"):
                with st.spinner("2役を合成中…"):
                    dmp3, deng = synthesize_dialogue_mp3(turns)
                if dmp3:
                    st.success(f"生成成功({deng}・{len(dmp3)//1024}KB)")
                    st.audio(dmp3, format="audio/mp3")
                    st.download_button("掛け合いMP3を保存", data=dmp3, file_name=f"{safe_title5}_dialogue.mp3")
                else:
                    st.warning(f"サーバーTTS不可({deng}) → 右のブラウザ再生をお使いください")
        with dc2:
            import streamlit.components.v1 as comp
            comp.html(browser_dialogue_button(turns, rate=1.0), height=56)

        st.divider()
        st.markdown("##### 🔊 個別読み上げ(特別支援・外国籍・音読配慮)")
        scripts = narration_from_master(md5)
        v_label = st.selectbox("声", options=[v[0] for v in VOICES], format_func=lambda v: dict(VOICES)[v])
        rate = st.slider("速さ", -20, 20, 0, format="%d%%")
        pick = st.selectbox("台本", list(scripts.keys()))
        st.text_area("読み上げ文(編集可)", value=scripts[pick], height=120, key="tts_text")
        cc_t1, cc_t2 = st.columns(2)
        with cc_t1:
            if st.button("🎧 MP3生成(サーバーTTS)", type="primary"):
                with st.spinner("合成中…"):
                    mp3, eng = synthesize_mp3(st.session_state.tts_text, v_label, rate)
                if mp3:
                    st.success(f"生成成功({eng}・{len(mp3)//1024}KB)")
                    st.audio(mp3, format="audio/mp3")
                    st.download_button("MP3保存", data=mp3, file_name=f"{safe_title5}_{pick}.mp3")
                else:
                    st.warning(f"サーバーTTS不可({eng}) → 右のブラウザ読み上げをお使いください")
        with cc_t2:
            st.caption("ネット不要・端末で読む方式(Chrome/Edge推奨)")
            comp.html(
                browser_button(
                    st.session_state.get("tts_text", scripts[pick]),
                    "日本語" if v_label.startswith("ja") else "English",
                    "ja-JP" if v_label.startswith("ja") else "en-US",
                    1.0 + rate / 100.0,
                ),
                height=60,
            )

        st.divider()
        st.markdown("##### 📄 Google Docs / Slides 直接書き出し")
        gc1, gc2 = st.columns(2)
        with gc1:
            if st.button("📝 Google Docs に書き出す", use_container_width=True):
                try:
                    from core.google_export import export_to_google_doc
                    url_doc = export_to_google_doc(title5, md5)
                    st.success(f"作成しました: {url_doc}")
                except Exception as e:
                    st.error(friendly_error_message(e))
        with gc2:
            if st.button("📊 Google Slides に書き出す", use_container_width=True):
                try:
                    from core.google_export import export_to_google_slides
                    url_sl = export_to_google_slides(title5, md5)
                    st.success(f"作成しました: {url_sl}")
                except Exception as e:
                    st.error(friendly_error_message(e))

        st.divider()
        st.markdown("##### 🏫 Google Classroom投稿(API＋コピペの二段構え)")
        due = st.text_input("期限(YYYY-MM-DD・空でも可)", placeholder="2026-12-05")
        pts = st.number_input("満点", 1, 200, 100)
        payload = coursework_from_master(title5, md5, int(pts), due)
        st.json(payload, expanded=False)
        st.text_area("コピペ用課題文(キー・連携なしでも今日使える)", value=payload["description"], height=160, key="cls_copy")
        cc_c1, cc_c2 = st.columns(2)
        with cc_c1:
            course_id = st.text_input("コースID(分かる場合)", placeholder="123456789")
            if st.button("📤 Classroomに直接投稿(API)", disabled=not course_id):
                try:
                    from core.classroom import get_classroom_service
                    svc = get_classroom_service()
                    res = svc.courses().courseWork().create(courseId=course_id, body=payload).execute()
                    st.success(f"投稿成功: {res.get('alternateLink','ID '+res.get('id',''))}")
                except Exception as e:
                    st.error(friendly_error_message(e))
                    st.caption("未設定の場合は管理者ガイドを参照してください")
        with cc_c2:
            with st.expander("管理者セットアップガイド"):
                st.markdown(SETUP_GUIDE)
