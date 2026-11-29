"""単元単位RAG & 根拠リンク(Citation)生成: 外部重依存なしの高速BM25風検索。"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass


@dataclass
class SourceChunk:
    source_name: str
    page_label: str
    text: str


def _tokenize(text: str) -> list[str]:
    """日本語2-gram + 英数字単語の軽量トークナイザ。"""
    words = re.findall(r"[A-Za-z0-9]+|[一-龥ァ-ヶー]+", text or "")
    tokens: list[str] = []
    for w in words:
        if re.match(r"^[A-Za-z0-9]+$", w):
            tokens.append(w.lower())
        else:
            if len(w) <= 2:
                tokens.append(w)
            else:
                tokens.extend(w[i : i + 2] for i in range(len(w) - 1))
    return tokens


def chunk_materials(mats: list, chunk_size: int = 500) -> list[SourceChunk]:
    """Materialリストをページ・見出し単位のチャンクに分割する。"""
    chunks: list[SourceChunk] = []
    for m in mats:
        txt = (getattr(m, "extracted_text", "") or "").strip()
        if not txt:
            continue
        # [p.N] タグがあればページ単位で分割
        page_blocks = re.split(r"(?=\[p\.\d+\])", txt)
        for pb in page_blocks:
            pb = pb.strip()
            if not pb:
                continue
            pm = re.match(r"^\[(p\.\d+)\]\s*(.*)$", pb, flags=re.S)
            page_label = pm.group(1) if pm else "本文"
            body = pm.group(2) if pm else pb
            for i in range(0, len(body), chunk_size):
                piece = body[i : i + chunk_size].strip()
                if piece:
                    chunks.append(SourceChunk(m.name, page_label, piece))
    return chunks


def retrieve_cited_chunks(
    mats: list,
    query: str,
    top_k: int = 6,
) -> list[tuple[SourceChunk, float]]:
    """クエリに関連度の高い上位チャンクをBM25風スコアで返す。"""
    chunks = chunk_materials(mats)
    if not chunks:
        return []
    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return [(c, 1.0) for c in chunks[:top_k]]

    N = len(chunks)
    doc_tokens = [_tokenize(c.text) for c in chunks]
    df: dict[str, int] = {}
    for toks in doc_tokens:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1

    scored: list[tuple[SourceChunk, float]] = []
    for chunk, toks in zip(chunks, doc_tokens):
        if not toks:
            continue
        tf_map: dict[str, int] = {}
        for t in toks:
            tf_map[t] = tf_map.get(t, 0) + 1
        score = 0.0
        for qt in q_tokens:
            if qt in tf_map:
                idf = math.log((N - df.get(qt, 0) + 0.5) / (df.get(qt, 0) + 0.5) + 1.0)
                tf = tf_map[qt]
                score += idf * (tf * 2.2) / (tf + 1.2)
        scored.append((chunk, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]


def format_cited_context(mats: list, query: str, top_k: int = 6) -> tuple[str, list[dict]]:
    """プロンプト注入用の引用コンテキストと、UI表示用の根拠リストを返す。"""
    hits = retrieve_cited_chunks(mats, query, top_k=top_k)
    if not hits:
        return "", []
    lines = []
    refs = []
    for idx, (ch, sc) in enumerate(hits, 1):
        cite_tag = f"[出典{idx}: {ch.source_name} {ch.page_label}]"
        lines.append(f"{cite_tag}\n{ch.text}")
        refs.append({
            "tag": f"出典{idx}",
            "source": ch.source_name,
            "page": ch.page_label,
            "score": round(sc, 2),
            "excerpt": ch.text[:160] + ("…" if len(ch.text) > 160 else ""),
        })
    return "\n\n".join(lines), refs
