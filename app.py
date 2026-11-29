"""授業デザインストゥディオ v2 — 5分で回る、45分で光る。
逆向き設計×時間自動割付×つまずき先回り×実行パック×振り返りループ。
APIキーなしでもデモ生成で試せる。
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))

import streamlit as st

st.set_page_config(page_title="授業デザインストゥディオ v2", page_icon="⚡", layout="wide")

from core.lesson_spec import LessonSpec, UDL_OPTIONS
from core.timebox import auto_timebox, timebox_table_md
from core.misconceptions import misconceptions_prompt
from core.prompts_v2 import build_master_prompt, build_reflect_prompt, SYSTEM
from core.sources import Material, pdf_to_material, image_to_material, fetch_url_material, materials_to_text
from core.library_local import add_entry, list_entries
from core.demo_templates import DEMO_MD
from core.errors import friendly_error_message
from core.youtube import extract_id, fetch_transcript, to_timestamped_text, chunk_text, auto_chapters, build_summary_prompt, summarize_long
from core.classroom import coursework_from_master, build_coursework, SETUP_GUIDE
from core.tts import VOICES, narration_from_master, browser_button, clean_for_tts, synthesize_mp3

st.title("⚡ 授業デザインストゥディオ v2")
st.caption("ありそうでなかった形：チャット不要の3タップ高速設計 → 45分の実行パック → 振り返りで次時へ。キーなしでも試せます。")

# ---------- session ----------
if "mats" not in st.session_state: st.session_state.mats = []
if "master_md" not in st.session_state: st.session_state.master_md = ""
if "spec_dict" not in st.session_state: st.session_state.spec_dict = {}

with st.sidebar:
    st.header("⚙️ 設定")
    st.caption("APIキーがあれば高精度生成、なければデモ生成(オフライン見本)で動作確認できます。")
    gem_key = st.text_input("Geminiキー", type="password", placeholder="AI Studioで取得")
    claude_key = st.text_input("Claudeキー(任意)", type="password")
    openai_key = st.text_input("OpenAIキー(任意)", type="password")
    use_demo = st.toggle("デモ生成で試す(キー不要)", value=not bool(gem_key))
    st.divider()
    st.subheader("📎 教材")
    up = st.file_uploader("PDF・画像(複数可)", type=["pdf","jpg","jpeg","png"], accept_multiple_files=True)
    if up:
        for f in up:
            raw = f.getvalue()
            names = {m.name for m in st.session_state.mats}
            if f.name in names: continue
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

# ---------- spec form (共通) ----------
with st.expander("📝 ① 授業スペック(3タップ入力) — ここが高速化の核心", expanded=not bool(st.session_state.master_md)):
    c1,c2,c3,c4 = st.columns(4)
    with c1: grade = st.text_input("学年", value=st.session_state.spec_dict.get("grade","4年"))
    with c2: subject = st.selectbox("教科", ["算数","国語","理科","社会","英語","音楽","図工","体育","道徳","総合","学活"], index=0)
    with c3: unit = st.text_input("単元", value=st.session_state.spec_dict.get("unit","がい数"))
    with c4: target = st.text_input("本時", value=st.session_state.spec_dict.get("target","第3時"))
    d1,d2,d3 = st.columns(3)
    with d1: minutes = st.selectbox("1コマ", [45,50], index=0)
    with d2: style = st.selectbox("型", ["定番","探究型","講義少なめ"], index=0)
    with d3: total = st.text_input("総時数", value="45分×6時間")
    goal = st.text_input("ねらい(任意・空でもAIが補完)", placeholder="例: 目的に応じて概数の仕方を選べる")
    reality = st.text_input("実態・気になる点(任意)", placeholder="例: 計算は得意だが文章題でつまずく")
    ict = st.text_input("ICT(任意)", placeholder="例: タブレットで数直線を共有")
    udl = st.multiselect("配慮(UDL)", UDL_OPTIONS, default=[])
    boxes = auto_timebox(minutes, style)
    st.info("⏱ 自動時間割\n\n" + timebox_table_md(boxes).replace("|","\u2502"))
    st.caption(misconceptions_prompt(subject).split("\n")[0]+" ほか自動注入されます")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["⚡ ② 5分クイック生成", "🎓 ③ 深掘り・編集", "📦 ④ 実行パック・振り返り・共有", "🎬 YouTube高精度要約", "🔊 読み上げ・Classroom"])

def _generate(spec: LessonSpec, sources_text: str) -> str:
    keys = {}
    if gem_key: keys["gemini"] = gem_key
    if claude_key: keys["claude"] = claude_key
    if openai_key: keys["openai"] = openai_key
    if use_demo or not keys:
        return DEMO_MD
    from core.ai.router import AIRouter
    from core.ai.base import ChatMessage
    router = AIRouter(keys)
    avail = router.available_providers()
    if not avail: return DEMO_MD
    pid = avail[0].provider_id
    model = avail[0].models[0]
    prompt = build_master_prompt(spec, sources_text)
    hist = [ChatMessage(role="user", text=prompt)]
    try:
        full = "".join(router.stream_chat(pid, model, SYSTEM, hist))
        from exporters.docx_builder import clean_html_tags
        return clean_html_tags(full)
    except Exception as e:
        st.error(friendly_error_message(e) + " → デモ見本を表示します")
        return DEMO_MD

with tab1:
    st.subheader("⚡ ワンクリックで8点セットを一括生成")
    st.caption("逆向き設計(評価→活動→教材)で、展開・板書・ワーク・出口チケットまで一気に作ります。チャットの往復は不要です。")
    if st.button("🚀 この条件で一括生成", type="primary", use_container_width=True):
        spec = LessonSpec(grade, subject, unit, total, target, goal, reality, ict, udl, minutes, style, "")
        st.session_state.spec_dict = {"grade":grade,"unit":unit,"target":target}
        st.session_state.spec = spec
        src = materials_to_text(st.session_state.mats)
        with st.spinner("設計中…(キーなしはデモ見本を即表示)"):
            st.session_state.master_md = _generate(spec, src)
        st.rerun()
    if st.session_state.master_md:
        st.success("生成できました → ③で微調整、④で印刷・配布用に出力できます。")
        st.markdown(st.session_state.master_md[:3000] + ("\n\n…(以下③④で全文表示)" if len(st.session_state.master_md)>3000 else ""))

with tab2:
    st.subheader("🎓 深掘り・編集（高性能教師向け）")
    if not st.session_state.master_md:
        st.info("まず②で生成してください。")
    else:
        edited = st.text_area("生成結果(直接編集OK・板書や発問を自分の言葉に)", value=st.session_state.master_md, height=500)
        cc1, cc2, cc3 = st.columns(3)
        with cc1:
            if st.button("💾 編集を保存", use_container_width=True):
                st.session_state.master_md = edited; st.success("保存しました")
        with cc2:
            if st.button("🔍 厳しい指導主事レビュー", use_container_width=True):
                keys = {}
                if gem_key: keys["gemini"]=gem_key
                if claude_key: keys["claude"]=claude_key
                if openai_key: keys["openai"]=openai_key
                if not keys or use_demo:
                    st.warning("デモモードのためレビュー見本を表示します：3観点の具体化、発問の具体化、時間厳守を確認してください。")
                else:
                    from core.ai.router import AIRouter
                    from core.ai.base import ChatMessage
                    router = AIRouter(keys); avail = router.available_providers()
                    pid, model = avail[0].provider_id, avail[0].models[0]
                    rev_prompt = f"以下を新学習指導要領3観点・発問の具体性・学年適合性の観点で厳しく改善し改善後の全文のみ出力せよ:\n\n{edited[:6000]}"
                    try:
                        with st.spinner("レビュー中…"):
                            full = "".join(router.stream_chat(pid, model, SYSTEM, [ChatMessage(role="user", text=rev_prompt)]))
                        st.session_state.master_md = full; st.success("改善版に更新しました"); st.rerun()
                    except Exception as e:
                        st.error(friendly_error_message(e))
        with cc3:
            add_q = st.text_input("追加指示(例: グループ活動多めに)", key="addq")
            if st.button("✨ 追加指示で作り直し", use_container_width=True, disabled=not add_q):
                spec = st.session_state.get("spec")
                keys = {}
                if gem_key: keys["gemini"]=gem_key
                if claude_key: keys["claude"]=claude_key
                if openai_key: keys["openai"]=openai_key
                if not keys or use_demo:
                    st.session_state.master_md = edited + f"\n\n> 追加要望({add_q})はデモモードでは手編集してください。"
                    st.rerun()
                else:
                    from core.ai.router import AIRouter
                    from core.ai.base import ChatMessage
                    router = AIRouter(keys); avail = router.available_providers()
                    pid, model = avail[0].provider_id, avail[0].models[0]
                    try:
                        with st.spinner("作り直し中…"):
                            full = "".join(router.stream_chat(pid, model, SYSTEM, [ChatMessage(role="user", text=edited[:5000]+f"\n\n【追加要望】{add_q}")]))
                        st.session_state.master_md = full; st.rerun()
                    except Exception as e:
                        st.error(friendly_error_message(e))

with tab3:
    st.subheader("📦 実行パック(印刷・配布・投影をワンクリック)")
    if not st.session_state.master_md:
        st.info("まず②で生成してください。")
    else:
        md = st.session_state.master_md
        title = f"{grade} {subject} {unit} {target}"
        st.markdown("##### プレビュー全文")
        st.markdown(md)
        from exporters.docx_builder import markdown_to_docx
        from exporters.worksheet_pdf import build_worksheet_pdf
        from exporters.pptx_builder import build_slide_outline_pptx
        FOOT = "本資料は教材・参考資料をもとにAIが要約・作成したものです。一次資料の著作権にご留意の上、配布前に内容をご確認ください。"
        c1,c2,c3 = st.columns(3)
        with c1:
            try:
                buf = markdown_to_docx(title=title, subtitle=f"{grade}｜{subject}｜{unit}｜{target}｜{minutes}分", content_text=md, footer_note=FOOT)
                st.download_button("📄 Word一式を保存", data=buf.getvalue(), file_name=f"{title}.docx", use_container_width=True)
            except Exception as e:
                st.error(str(e))
        with c2:
            furigana = st.checkbox("ふりがな配慮PDF", value=("ふりがな配慮" in udl))
            ans = st.checkbox("解答つき(教師用)", value=True)
            try:
                pdf = build_worksheet_pdf(md, title=title, include_answers=ans, furigana=furigana)
                st.download_button("🖨 印刷用PDFを保存", data=pdf.getvalue(), file_name=f"{title}.pdf", use_container_width=True)
            except Exception as e:
                st.error(f"PDF失敗: {e}")
        with c3:
            try:
                pptx = build_slide_outline_pptx(md, title=title)
                st.download_button("📊 板書スライド(pptx)", data=pptx.getvalue(), file_name=f"{title}.pptx", use_container_width=True)
            except Exception as e:
                st.error(f"PPTX失敗: {e}")
        st.divider()
        st.markdown("##### 🔁 授業後リフレクション → 次時へ(ありそうでなかった循環)")
        memo = st.text_area("今日の子どもの反応・つまずきメモ", placeholder="例: 問4の理由付けで半数が詰まった", height=80)
        if st.button("次時の改善案を3点もらう"):
            keys = {}
            if gem_key: keys["gemini"]=gem_key
            if claude_key: keys["claude"]=claude_key
            if openai_key: keys["openai"]=openai_key
            if not keys or use_demo:
                st.info("1) 理由の型(〜だから、〜より)を板書に残す 2) ペアで理由を言い合ってから書く 3) 出口チケット問2を次時導入に接続する")
            else:
                from core.ai.router import AIRouter
                from core.ai.base import ChatMessage
                router = AIRouter(keys); avail = router.available_providers()
                pid, model = avail[0].provider_id, avail[0].models[0]
                try:
                    with st.spinner("提案中…"):
                        full = "".join(router.stream_chat(pid, model, SYSTEM, [ChatMessage(role="user", text=build_reflect_prompt(title, memo, md))]))
                    st.success(full)
                except Exception as e:
                    st.error(friendly_error_message(e))
        st.divider()
        st.markdown("##### 📚 校内共有(ログイン・DB不要)")
        tname = st.text_input("お名前", key="share_name")
        if st.button("この指導案を校内に共有保存", disabled=not tname):
            add_entry(tname, grade, subject, unit, title, md)
            st.success("保存しました( data/library.json )")
        q = st.text_input("共有検索", placeholder="単元・キーワード", key="libq")
        for e in list_entries(grade="", subject="", q=q)[:10]:
            with st.container(border=True):
                st.markdown(f"**{e['title']}** — {e['teacher']}｜{e.get('grade','')} {e.get('subject','')} {e.get('unit','')}")
                with st.expander("見る・取り込む"):
                    st.markdown((e.get("body_md") or "")[:4000])
                    if st.button("この案を取り込む", key=f"imp_{e['id']}"):
                        st.session_state.master_md = e["body_md"]; st.rerun()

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
                st.caption("字幕なし・埋め込み無効の動画は取得できません。概要欄のURL・手動字幕での代替をお試しください。")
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
            keys = {}
            if gem_key: keys["gemini"] = gem_key
            if claude_key: keys["claude"] = claude_key
            if openai_key: keys["openai"] = openai_key
            if yt_mode.startswith("字幕") or not keys or use_demo:
                demo_sum = f"## 要約(抜粋)\nこの動画は約{len(items)}発話で構成。導入{chs[0]['start']}〜のパートを5分視聴し、 `{chs[1]['title'][:30] if len(chs)>1 else ''}` で一時停止して発問する使い方が有効。\n\n## 授業活用案\n- 導入5分で冒頭のみ視聴→めあて提示\n- {chs[1]['start'] if len(chs)>1 else '02:00'}で停止→『なぜこうなる？』と予想させる\n- 振り返りで字幕の重要語を3つ想起させる"
                st.session_state.yt_summary = demo_sum
                st.markdown(demo_sum)
            else:
                from core.ai.router import AIRouter
                from core.ai.base import ChatMessage
                router = AIRouter(keys); avail = router.available_providers()
                pid, model = avail[0].provider_id, avail[0].models[0]
                try:
                    with st.spinner("要約中…(長尺は分割要約)"):
                        out = summarize_long(router, pid, model, SYSTEM, items)
                    st.session_state.yt_summary = out
                    st.markdown(out)
                except Exception as e:
                    st.error(friendly_error_message(e))
        if st.session_state.get("yt_summary"):
            if st.button("この要約を教材として取り込む"):
                from core.sources import Material as _M
                st.session_state.mats.append(_M(f"YouTube:{st.session_state.get('yt_vid')}", "text", "text/plain", None, st.session_state.yt_summary[:6000], yt_url))
                st.success("教材に追加しました → ②で生成に使えます")

with tab5:
    st.subheader("🔊 読み上げ・Google Classroom投稿")
    if not st.session_state.master_md:
        st.info("まず②で生成してください。読み上げ台本・課題文の素材になります。")
    else:
        md5 = st.session_state.master_md
        title5 = f"{grade} {subject} {unit} {target}"
        st.markdown("##### 🔊 音声読み上げ(特別支援・外国籍・音読配慮)")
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
                    st.download_button("MP3保存", data=mp3, file_name=f"{title5}_{pick}.mp3")
                else:
                    st.warning(f"サーバーTTS不可({eng}) → 右のブラウザ読み上げをお使いください")
        with cc_t2:
            st.caption("ネット不要・端末で読む方式(Chrome/Edge推奨)")
            import streamlit.components.v1 as comp
            comp.html(browser_button(st.session_state.get("tts_text", scripts[pick]), "日本語" if v_label.startswith("ja") else "English", "ja-JP" if v_label.startswith("ja") else "en-US", 1.0), height=60)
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

