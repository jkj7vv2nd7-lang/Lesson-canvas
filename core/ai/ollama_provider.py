"""Ollama プロバイダー: 完全ローカル・無料のLLM実行に対応。"""
from __future__ import annotations

import base64
import json
from typing import Generator, Iterable

import requests

from .base import AIProvider, ChatMessage, ProviderError, ProviderInfo


def list_local_models(base_url: str = "http://localhost:11434", timeout: float = 1.5) -> list[str]:
    """ローカルで起動中のOllamaから利用可能なモデル一覧を取得する。"""
    try:
        r = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout)
        r.raise_for_status()
        data = r.json()
        models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        return models
    except Exception:
        return []


class OllamaProvider(AIProvider):
    info = ProviderInfo(
        provider_id="ollama",
        display_name="Ollama（完全ローカル・無料）",
        models=["gemma3:4b", "qwen2.5:7b", "llama3.1:8b"],
        supports_files=True,
        strengths="ネット不要・完全無料でPC内のローカルAIを利用",
    )

    def __init__(self, api_key: str = "http://localhost:11434", model: str = "gemma3:4b"):
        # api_key 欄には Ollama のベースURL（例: http://localhost:11434）を渡す
        super().__init__(api_key=api_key or "http://localhost:11434", model=model)

    def stream_chat(
        self,
        system_prompt: str,
        history: Iterable[ChatMessage],
    ) -> Generator[str, None, None]:
        base_url = self.api_key.rstrip("/")
        messages = [{"role": "system", "content": system_prompt}]
        for msg in history:
            item: dict = {"role": msg.role, "content": msg.text or ""}
            images = []
            for att in msg.attachments:
                if att.get("mime_type", "").startswith("image/") and att.get("data"):
                    images.append(base64.b64encode(att["data"]).decode())
            if images:
                item["images"] = images
            messages.append(item)

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.4},
        }
        try:
            with requests.post(
                f"{base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=180,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    chunk = json.loads(line)
                    content = chunk.get("message", {}).get("content", "")
                    if content:
                        yield content
        except Exception as e:
            raise ProviderError("ollama", f"Ollama接続エラー({base_url}): {e}", e) from e
