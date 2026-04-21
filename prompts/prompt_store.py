from __future__ import annotations

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent / "role_prompts"


def get_role_prompt_dir(role_id: str) -> Path:
    return PROMPTS_DIR / role_id


def get_prompt_file_path(role_id: str, persona: str) -> Path:
    if persona not in {"interviewer", "interviewee"}:
        raise ValueError(f"不支持的 persona: {persona}")
    return get_role_prompt_dir(role_id) / f"{persona}.md"


def has_prompt_pair(role_id: str) -> bool:
    return all(
        get_prompt_file_path(role_id, persona).exists()
        for persona in ("interviewer", "interviewee")
    )


def load_prompt(role_id: str, persona: str) -> str:
    prompt_path = get_prompt_file_path(role_id, persona)
    if not prompt_path.exists():
        raise FileNotFoundError(f"未找到岗位提示词文件：{prompt_path}")

    content = prompt_path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError(f"岗位提示词文件为空：{prompt_path}")
    return content


def load_prompt_pair(role_id: str) -> tuple[str, str]:
    return load_prompt(role_id, "interviewer"), load_prompt(role_id, "interviewee")


def save_prompt_pair(role_id: str, interviewer_prompt: str, interviewee_prompt: str) -> tuple[Path, Path]:
    role_dir = get_role_prompt_dir(role_id)
    role_dir.mkdir(parents=True, exist_ok=True)

    interviewer_path = get_prompt_file_path(role_id, "interviewer")
    interviewee_path = get_prompt_file_path(role_id, "interviewee")
    interviewer_path.write_text(interviewer_prompt.strip() + "\n", encoding="utf-8")
    interviewee_path.write_text(interviewee_prompt.strip() + "\n", encoding="utf-8")

    return interviewer_path, interviewee_path
