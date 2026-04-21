from __future__ import annotations

import math
import os
import time
from typing import Iterable

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI, RateLimitError


Message = dict[str, str]
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
DEFAULT_CONTEXT_LIMIT = int(os.getenv("MODEL_CONTEXT_LIMIT", "120000"))
PRESERVED_HEAD_MESSAGES = 2
PRESERVED_RECENT_ROUNDS = 10


def estimate_tokens_from_text(text: str) -> int:
    chinese_chars = 0
    ascii_chars = 0
    other_chars = 0

    for char in text:
        if "\u4e00" <= char <= "\u9fff":
            chinese_chars += 1
        elif char.isascii() and not char.isspace():
            ascii_chars += 1
        else:
            other_chars += 1

    return (
        math.ceil(chinese_chars / 1.5)
        + math.ceil(ascii_chars / 4)
        + math.ceil(other_chars / 2)
    )


def estimate_message_tokens(message: Message) -> int:
    return estimate_tokens_from_text(message.get("role", "")) + estimate_tokens_from_text(
        message.get("content", "")
    )


def estimate_messages_tokens(messages: list[Message]) -> int:
    return sum(estimate_message_tokens(message) for message in messages)


def truncate_text_to_token_limit(text: str, max_tokens: int) -> str:
    if max_tokens <= 0:
        return "[上下文已被截断以适配模型限制]"
    if estimate_tokens_from_text(text) <= max_tokens:
        return text

    marker = "\n...[上下文已截断以适配模型限制]...\n"
    low = 0
    high = len(text)
    best = marker

    while low <= high:
        keep_chars = (low + high) // 2
        if keep_chars <= 0:
            candidate = marker
        else:
            head_chars = int(keep_chars * 0.6)
            tail_chars = keep_chars - head_chars
            candidate = text[:head_chars] + marker + text[-tail_chars:]

        if estimate_tokens_from_text(candidate) <= max_tokens:
            best = candidate
            low = keep_chars + 1
        else:
            high = keep_chars - 1

    return best


def trim_messages_for_limit(
    messages: list[Message],
    max_tokens: int = DEFAULT_CONTEXT_LIMIT,
    preserve_head_messages: int = PRESERVED_HEAD_MESSAGES,
    preserve_recent_rounds: int = PRESERVED_RECENT_ROUNDS,
) -> list[Message]:
    if estimate_messages_tokens(messages) <= max_tokens:
        return [dict(message) for message in messages]

    preserved_head = min(preserve_head_messages, len(messages))
    recent_message_count = preserve_recent_rounds * 2
    tail_start = max(preserved_head, len(messages) - recent_message_count)

    if tail_start <= preserved_head:
        trimmed = [dict(message) for message in messages]
    else:
        trimmed = [dict(message) for message in messages[:preserved_head]] + [
            dict(message) for message in messages[tail_start:]
        ]

    if estimate_messages_tokens(trimmed) <= max_tokens:
        return trimmed

    if len(trimmed) > 1:
        fixed_tokens = estimate_message_tokens(trimmed[0])
        trailing_tokens = sum(estimate_message_tokens(message) for message in trimmed[2:])
        available_for_context = max(max_tokens - fixed_tokens - trailing_tokens - 32, 256)
        trimmed[1]["content"] = truncate_text_to_token_limit(
            trimmed[1].get("content", ""),
            available_for_context,
        )

    if estimate_messages_tokens(trimmed) <= max_tokens:
        return trimmed

    dialogue_messages = trimmed[2:]
    if dialogue_messages:
        fixed_tokens = sum(estimate_message_tokens(message) for message in trimmed[:2])
        remaining_budget = max(max_tokens - fixed_tokens - 32, 256)
        per_message_budget = max(96, remaining_budget // len(dialogue_messages))
        for message in dialogue_messages:
            message["content"] = truncate_text_to_token_limit(
                message.get("content", ""),
                per_message_budget,
            )

    return trimmed


class LLMClient:
    def __init__(
        self,
        model: str | None = None,
        max_context_tokens: int = DEFAULT_CONTEXT_LIMIT,
        timeout: float | None = None,
        max_retries: int = 3,
    ) -> None:
        api_key = os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("OPENAI_BASE_URL")
        if not api_key:
            raise ValueError("缺少环境变量 OPENAI_API_KEY。")

        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url or None,
            timeout=timeout or float(os.getenv("OPENAI_TIMEOUT", "120")),
        )
        self.model = model or DEFAULT_MODEL
        self.max_context_tokens = max_context_tokens
        self.max_retries = max_retries

    def stream_chat_completion(
        self,
        messages: list[Message],
        temperature: float = 0.7,
    ) -> Iterable[str]:
        prepared_messages = trim_messages_for_limit(
            messages,
            max_tokens=self.max_context_tokens,
        )
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            started_streaming = False
            try:
                stream = self.client.chat.completions.create(
                    model=self.model,
                    messages=prepared_messages,
                    temperature=temperature,
                    stream=True,
                )
                for chunk in stream:
                    delta = chunk.choices[0].delta.content or ""
                    if not delta:
                        continue
                    started_streaming = True
                    yield delta
                return
            except (APITimeoutError, APIConnectionError, RateLimitError, APIError) as exc:
                last_error = exc
                if started_streaming or attempt == self.max_retries:
                    raise RuntimeError(f"LLM 调用失败：{exc}") from exc
                time.sleep(attempt * 2)
            except Exception as exc:
                last_error = exc
                if attempt == self.max_retries:
                    raise RuntimeError(f"LLM 调用失败：{exc}") from exc
                time.sleep(attempt * 2)

        raise RuntimeError(f"LLM 调用失败：{last_error}")
