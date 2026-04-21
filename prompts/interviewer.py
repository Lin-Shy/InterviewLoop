from __future__ import annotations

from prompts.prompt_store import load_prompt
from prompts.roles import DEFAULT_INTERVIEW_ROLE


def get_interviewer_system_prompt(role: str | None) -> str:
    role_id = (role or DEFAULT_INTERVIEW_ROLE).strip() or DEFAULT_INTERVIEW_ROLE
    try:
        return load_prompt(role_id, "interviewer")
    except FileNotFoundError:
        if role_id != DEFAULT_INTERVIEW_ROLE:
            return load_prompt(DEFAULT_INTERVIEW_ROLE, "interviewer")
        raise


INTERVIEWER_SYSTEM_PROMPT = get_interviewer_system_prompt(DEFAULT_INTERVIEW_ROLE)
