"""
複数のAIプロバイダーを一元管理するルーター（自動リトライ・自動プロバイダー切替対応）。
"""

from __future__ import annotations

from typing import Generator, Iterable, Optional

from .base import AIProvider, ChatMessage, ProviderError, ProviderInfo
from .claude_provider import ClaudeProvider
from .gemini_provider import GeminiProvider
from .ollama_provider import OllamaProvider
from .openai_provider import OpenAIProvider

_PROVIDER_CLASSES = {
    "gemini": GeminiProvider,
    "claude": ClaudeProvider,
    "openai": OpenAIProvider,
    "ollama": OllamaProvider,
}


class AIRouter:
    def __init__(self, api_keys: dict[str, str]):
        """api_keys: {"gemini": "...", "claude": "...", "openai": "...", "ollama": "http://localhost:11434"}"""
        self.api_keys = {k: v for k, v in api_keys.items() if v}

    def available_providers(self) -> list[ProviderInfo]:
        return [
            cls.info for pid, cls in _PROVIDER_CLASSES.items() if pid in self.api_keys
        ]

    def all_providers(self) -> list[ProviderInfo]:
        return [cls.info for cls in _PROVIDER_CLASSES.values()]

    def get_provider(self, provider_id: str, model: str) -> AIProvider:
        if provider_id not in self.api_keys:
            raise ProviderError(provider_id, "APIキーまたはURLが設定されていません")
        cls = _PROVIDER_CLASSES[provider_id]
        return cls(api_key=self.api_keys[provider_id], model=model)

    def stream_chat(
        self,
        provider_id: str,
        model: str,
        system_prompt: str,
        history: Iterable[ChatMessage],
        fallback: Optional[tuple[str, str]] = None,
    ) -> Generator[str, None, None]:
        history = list(history)
        try:
            provider = self.get_provider(provider_id, model)
            yield from provider.stream_chat(system_prompt, history)
        except ProviderError:
            if fallback is None:
                raise
            fb_provider = self.get_provider(*fallback)
            yield from fb_provider.stream_chat(system_prompt, history)

    def chat_with_retry(
        self,
        provider_id: str,
        model: str,
        system_prompt: str,
        history: Iterable[ChatMessage],
        *,
        attempts: int = 2,
        backoff_seconds: float = 2.0,
        allow_provider_fallback: bool = True,
    ) -> str:
        import time
        from ..errors import is_quota_error, is_transient_error

        history = list(history)
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                provider = self.get_provider(provider_id, model)
                return "".join(provider.stream_chat(system_prompt, history))
            except Exception as e:
                last_error = e
                if attempt < attempts - 1 and is_transient_error(e):
                    time.sleep(backoff_seconds * (attempt + 1))
                    continue
                break

        # 自動切替ONの場合: クォータ切れ・一時エラー・接続失敗時に他の利用可能プロバイダーへ自動フォールバック
        if allow_provider_fallback and last_error is not None and (
            is_quota_error(last_error) or is_transient_error(last_error) or isinstance(last_error, ProviderError)
        ):
            other_provider_ids = [pid for pid in self.api_keys if pid != provider_id]
            for other_pid in other_provider_ids:
                try:
                    other_model = _PROVIDER_CLASSES[other_pid].info.models[0]
                    other_provider = self.get_provider(other_pid, other_model)
                    return "".join(other_provider.stream_chat(system_prompt, history))
                except Exception as e:
                    last_error = e
                    continue

        raise last_error
