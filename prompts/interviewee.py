from __future__ import annotations

from prompts.prompt_store import load_prompt
from prompts.roles import DEFAULT_INTERVIEW_ROLE


def get_interviewee_system_prompt(role: str | None) -> str:
    role_id = (role or DEFAULT_INTERVIEW_ROLE).strip() or DEFAULT_INTERVIEW_ROLE
    try:
        return load_prompt(role_id, "interviewee")
    except FileNotFoundError:
        if role_id != DEFAULT_INTERVIEW_ROLE:
            return load_prompt(DEFAULT_INTERVIEW_ROLE, "interviewee")
        raise


INTERVIEWEE_SYSTEM_PROMPT = get_interviewee_system_prompt(DEFAULT_INTERVIEW_ROLE)
