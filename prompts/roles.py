from __future__ import annotations

import re

DEFAULT_INTERVIEW_ROLE = "agent_algorithm"

ROLE_DISPLAY_NAMES: dict[str, str] = {
    "agent_algorithm": "Agent 算法",
    "frontend_dev": "前端开发",
    "backend_dev": "后端开发",
    "llm_pretraining": "大模型预训练",
    "reinforcement_learning": "强化学习",
}

ROLE_ALIASES: dict[str, set[str]] = {
    "agent_algorithm": {
        "agent_algorithm",
        "agent",
        "agentalgo",
        "agent算法",
        "智能体",
        "智能体算法",
        "llm_agent",
    },
    "frontend_dev": {
        "frontend_dev",
        "frontend",
        "front_end",
        "fe",
        "前端",
        "前端开发",
    },
    "backend_dev": {
        "backend_dev",
        "backend",
        "back_end",
        "be",
        "后端",
        "后端开发",
    },
    "llm_pretraining": {
        "llm_pretraining",
        "pretraining",
        "pre_train",
        "pretrain",
        "foundation_model",
        "大模型预训练",
        "预训练",
    },
    "reinforcement_learning": {
        "reinforcement_learning",
        "reinforcementlearning",
        "rl",
        "强化学习",
    },
}


def _build_candidates(raw_role: str) -> set[str]:
    value = raw_role.strip().lower()
    return {
        value,
        value.replace("-", "_"),
        value.replace("-", ""),
        value.replace(" ", ""),
        value.replace(" ", "_"),
    }


def resolve_interview_role(role: str | None) -> tuple[str, bool]:
    if not role or not role.strip():
        return DEFAULT_INTERVIEW_ROLE, True

    for candidate in _build_candidates(role):
        for canonical, aliases in ROLE_ALIASES.items():
            if candidate in aliases:
                return canonical, True

    return DEFAULT_INTERVIEW_ROLE, False


def slugify_role_name(role_name: str, fallback: str = DEFAULT_INTERVIEW_ROLE) -> str:
    normalized = role_name.strip().lower().replace("-", "_").replace(" ", "_")
    normalized = re.sub(r"[^0-9a-zA-Z_\u4e00-\u9fff]+", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized).strip("_")
    return normalized or fallback


def resolve_requested_role(role: str | None) -> tuple[str, str, bool]:
    if not role or not role.strip():
        default_role = DEFAULT_INTERVIEW_ROLE
        return default_role, ROLE_DISPLAY_NAMES[default_role], True

    normalized_role, matched = resolve_interview_role(role)
    if matched:
        return normalized_role, ROLE_DISPLAY_NAMES[normalized_role], True

    custom_role = slugify_role_name(role)
    return custom_role, role.strip(), False


def get_role_display_name(role: str | None) -> str:
    if not role:
        return ROLE_DISPLAY_NAMES[DEFAULT_INTERVIEW_ROLE]
    return ROLE_DISPLAY_NAMES.get(role, role)


def get_supported_roles_text() -> str:
    ordered_roles = [
        "agent_algorithm",
        "frontend_dev",
        "backend_dev",
        "llm_pretraining",
        "reinforcement_learning",
    ]
    return ", ".join(
        f"{role}({ROLE_DISPLAY_NAMES[role]})" for role in ordered_roles
    )
