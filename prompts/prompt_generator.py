from __future__ import annotations

import json
import re
from pathlib import Path

from prompts.prompt_store import has_prompt_pair, save_prompt_pair
from utils.llm_client import LLMClient


def _extract_json_payload(raw_text: str) -> dict[str, str]:
    text = raw_text.strip()
    candidates: list[str] = [text]

    fenced_match = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", text)
    if fenced_match:
        candidates.append(fenced_match.group(1).strip())

    object_match = re.search(r"(\{[\s\S]*\})", text)
    if object_match:
        candidates.append(object_match.group(1).strip())

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            if isinstance(payload, dict):
                return payload
        except Exception as exc:  # noqa: BLE001
            last_error = exc

    raise ValueError(f"无法解析生成结果为 JSON：{last_error}")


def generate_prompt_pair_from_description(
    llm_client: LLMClient,
    role_name: str,
    role_description: str,
    reference_doc_path: Path,
) -> tuple[str, str]:
    if not reference_doc_path.exists():
        raise FileNotFoundError(f"未找到参考文档：{reference_doc_path}")

    reference_text = reference_doc_path.read_text(encoding="utf-8").strip()

    system_prompt = (
        "你是资深 Prompt Engineer。"
        "请根据给定岗位信息生成一组用于模拟面试的系统提示词。"
        "必须输出 JSON，且仅输出 JSON。"
    )
    user_prompt = f"""
请基于以下信息生成两份中文系统提示词：
- interviewer_system_prompt：面试官角色
- interviewee_system_prompt：候选人角色

目标岗位：{role_name}
岗位描述：
{role_description}

参考资料（可提炼风格与结构，不要原样照抄）：
{reference_text}

生成要求：
1. interviewer_system_prompt 要包含：Role & Goal、Principles、Question Strategy、Feedback、Safety。
2. interviewee_system_prompt 要包含：Role & Goal、Inputs、Principles、Answering Strategy。
3. 两个提示词都要强调“忠于简历/材料事实，不编造经历”。
4. 输出必须是 JSON 对象，结构如下：
{{
  "interviewer_system_prompt": "...",
  "interviewee_system_prompt": "..."
}}
5. 不要输出任何 Markdown 代码块，不要输出 JSON 以外内容。
""".strip()

    content = "".join(
        llm_client.stream_chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
        )
    ).strip()

    payload = _extract_json_payload(content)
    interviewer_prompt = str(payload.get("interviewer_system_prompt", "")).strip()
    interviewee_prompt = str(payload.get("interviewee_system_prompt", "")).strip()

    if not interviewer_prompt or not interviewee_prompt:
        raise ValueError("生成结果缺少 interviewer_system_prompt 或 interviewee_system_prompt")

    return interviewer_prompt, interviewee_prompt


def ensure_prompt_pair(
    llm_client: LLMClient,
    role_id: str,
    role_name: str,
    role_description: str | None,
    reference_doc_path: Path,
) -> tuple[bool, tuple[Path, Path] | None]:
    if has_prompt_pair(role_id):
        return False, None

    if not role_description or not role_description.strip():
        raise ValueError(
            f"岗位 `{role_name}` ({role_id}) 没有现成 prompt，"
            "请提供岗位描述（INTERVIEW_ROLE_DESCRIPTION 或 INTERVIEW_ROLE_DESCRIPTION_FILE）后重试。"
        )

    interviewer_prompt, interviewee_prompt = generate_prompt_pair_from_description(
        llm_client=llm_client,
        role_name=role_name,
        role_description=role_description.strip(),
        reference_doc_path=reference_doc_path,
    )
    saved_paths = save_prompt_pair(role_id, interviewer_prompt, interviewee_prompt)
    return True, saved_paths
