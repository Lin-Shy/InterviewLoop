from __future__ import annotations

import os
import queue
import threading
from pathlib import Path

from colorama import Fore, Style, init
from dotenv import load_dotenv

from prompts.interviewee import get_interviewee_system_prompt
from prompts.interviewer import get_interviewer_system_prompt
from prompts.prompt_generator import ensure_prompt_pair
from prompts.roles import (
    DEFAULT_INTERVIEW_ROLE,
    get_supported_roles_text,
    resolve_requested_role,
)
from utils.file_parser import combine_documents
from utils.llm_client import LLMClient


BASE_DIR = Path(__file__).resolve().parent
RESUME_DIR = BASE_DIR / "data" / "resume"
INTERVIEWEE_CONTEXTS_DIR = BASE_DIR / "data" / "interviewee_contexts"
JOB2PROMPT_PATH = BASE_DIR / "job2prompt.md"
DEFAULT_MODEL_FALLBACK = "gpt-4o-mini"


def read_int_env(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if not raw_value:
        return default

    try:
        return int(raw_value)
    except ValueError:
        return default


def read_float_env(name: str, default: float) -> float:
    raw_value = os.getenv(name)
    if not raw_value:
        return default

    try:
        return float(raw_value)
    except ValueError:
        return default


def read_role_description(base_dir: Path) -> str:
    desc_from_env = (os.getenv("INTERVIEW_ROLE_DESCRIPTION") or "").strip()
    desc_file_path = (os.getenv("INTERVIEW_ROLE_DESCRIPTION_FILE") or "").strip()

    file_desc = ""
    if desc_file_path:
        description_path = Path(desc_file_path)
        if not description_path.is_absolute():
            description_path = base_dir / description_path
        if description_path.exists():
            file_desc = description_path.read_text(encoding="utf-8").strip()
        else:
            print(
                Fore.YELLOW
                + f"岗位描述文件不存在：{description_path}，将仅使用 INTERVIEW_ROLE_DESCRIPTION。"
                + Style.RESET_ALL
            )

    if desc_from_env and file_desc:
        return f"{desc_from_env}\n\n{file_desc}".strip()
    return desc_from_env or file_desc


def build_interviewer_context(resume_text: str, role_name: str) -> str:
    return (
        f"【目标岗位】{role_name}\n\n"
        "以下是候选人的简历原文，请基于这份材料发起面试并持续追问。\n\n"
        f"【候选人简历原文】\n{resume_text.strip()}"
    )


def build_interviewee_context(resume_text: str, details_text: str, role_name: str) -> str:
    extra_details = details_text.strip() or "（暂无额外项目细节材料）"
    return (
        f"【目标岗位】{role_name}\n\n"
        "以下是你的全部已知材料。你必须且只能基于这些信息回答。\n\n"
        f"【你的简历原文】\n{resume_text.strip()}\n\n"
        f"【你的项目实战备忘录/实习细节介绍】\n{extra_details}"
    )


def print_title(
    interview_role: str,
    role_name: str,
    is_builtin_role: bool,
    default_continue_rounds: int,
) -> None:
    print(Fore.MAGENTA + "=" * 72)
    print(Fore.MAGENTA + "InterviewLoop | 双智能体多轮模拟面试")
    print(Fore.MAGENTA + "=" * 72 + Style.RESET_ALL)
    print(f"当前岗位：{role_name} ({interview_role})")
    role_scope = "内置岗位" if is_builtin_role else "自定义岗位"
    print(f"岗位类型：{role_scope}")
    print(f"可用内置岗位：{get_supported_roles_text()}")
    print("输入 `quit` 后回车，可在任意时刻请求结束面试。")
    print(
        f"达到最大轮次后，可输入 `y` 按默认继续 {max(1, default_continue_rounds)} 轮，"
        "也可直接输入正整数指定额外轮次。\n"
    )


def print_streamed_message(label: str, color: str, content_stream) -> str:
    print(color + f"{label}: ", end="", flush=True)
    chunks: list[str] = []
    for chunk in content_stream:
        chunks.append(chunk)
        print(chunk, end="", flush=True)
    print(Style.RESET_ALL)
    return "".join(chunks).strip()


def start_input_listener(
    stop_event: threading.Event,
    input_queue: queue.Queue[str],
) -> threading.Thread:
    def _listen() -> None:
        while not stop_event.is_set():
            try:
                user_input = input()
            except EOFError:
                input_queue.put("__EOF__")
                return
            except KeyboardInterrupt:
                input_queue.put("quit")
                return
            input_queue.put(user_input.strip())

    listener = threading.Thread(target=_listen, daemon=True)
    listener.start()
    return listener


def handle_pending_commands(
    stop_event: threading.Event,
    input_queue: queue.Queue[str],
) -> None:
    while True:
        try:
            command = input_queue.get_nowait()
        except queue.Empty:
            return

        normalized = command.strip().lower()
        if normalized in {"quit", "__eof__"}:
            stop_event.set()
            print(Fore.RED + "\n收到退出指令，当前轮结束后停止面试。" + Style.RESET_ALL)


def prompt_continue(
    stop_event: threading.Event,
    input_queue: queue.Queue[str],
    default_continue_rounds: int,
) -> int:
    print(
        Fore.YELLOW
        + (
            f"已达到当前最大轮次。输入 `y` 可继续 {default_continue_rounds} 轮，"
            "输入正整数可指定额外轮次，输入 `quit` / `n` 结束面试。"
        )
        + Style.RESET_ALL
    )

    while not stop_event.is_set():
        command = input_queue.get()
        normalized = command.strip().lower()

        if normalized in {"quit", "__eof__", "n", "no"}:
            stop_event.set()
            return 0
        if normalized in {"", "y", "yes", "c", "continue"}:
            return default_continue_rounds
        if normalized.isdigit() and int(normalized) > 0:
            return int(normalized)

        print(
            Fore.YELLOW
            + "请输入 `y`、正整数，或输入 `quit` / `n` 结束面试。"
            + Style.RESET_ALL
        )

    return 0


def load_materials() -> tuple[str, str]:
    resume_text = combine_documents(RESUME_DIR, semantic_label="候选人简历材料")
    interviewee_context_text = combine_documents(
        INTERVIEWEE_CONTEXTS_DIR,
        semantic_label="候选人补充材料",
    )
    return resume_text.strip(), interviewee_context_text.strip()


def main() -> None:
    load_dotenv()
    init(autoreset=True)

    raw_interview_role = os.getenv("INTERVIEW_ROLE") or os.getenv("INTERVIEW_POSITION")
    interview_role, role_name, is_builtin_role = resolve_requested_role(raw_interview_role)

    default_model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL_FALLBACK)
    max_rounds = read_int_env("INTERVIEW_MAX_ROUNDS", 10)
    continue_rounds = read_int_env("INTERVIEW_CONTINUE_ROUNDS", 3)
    interviewer_temperature = read_float_env("INTERVIEWER_TEMPERATURE", 0.5)
    interviewee_temperature = read_float_env("INTERVIEWEE_TEMPERATURE", 0.7)

    print_title(interview_role, role_name, is_builtin_role, continue_rounds)

    resume_text, interviewee_context_text = load_materials()
    if not resume_text:
        print(
            Fore.RED
            + "未在 data/resume/ 中读取到有效的简历文本。请放入可解析的 PDF、Markdown 或 TXT 文件后重试。"
            + Style.RESET_ALL
        )
        return

    try:
        interviewer_client = LLMClient(
            model=os.getenv("INTERVIEWER_MODEL", default_model)
        )
        interviewee_client = LLMClient(
            model=os.getenv("INTERVIEWEE_MODEL", default_model)
        )
    except ValueError as exc:
        print(Fore.RED + f"{exc}" + Style.RESET_ALL)
        print(
            "请在当前终端设置 `OPENAI_API_KEY`，并按需设置 `OPENAI_BASE_URL` / `OPENAI_MODEL`，"
            "或在项目根目录创建 `.env` 文件后重试。"
        )
        return

    role_description = read_role_description(BASE_DIR)
    try:
        created, saved_paths = ensure_prompt_pair(
            llm_client=interviewer_client,
            role_id=interview_role,
            role_name=role_name,
            role_description=role_description,
            reference_doc_path=JOB2PROMPT_PATH,
        )
    except ValueError as exc:
        print(Fore.RED + f"{exc}" + Style.RESET_ALL)
        if interview_role != DEFAULT_INTERVIEW_ROLE:
            print(
                Fore.YELLOW
                + (
                    "提示：如果你想自动生成该岗位 prompt，"
                    "请设置 INTERVIEW_ROLE_DESCRIPTION 或 INTERVIEW_ROLE_DESCRIPTION_FILE。"
                )
                + Style.RESET_ALL
            )
        return
    except Exception as exc:  # noqa: BLE001
        print(Fore.RED + f"岗位 prompt 准备失败：{exc}" + Style.RESET_ALL)
        return

    if created and saved_paths:
        interviewer_path, interviewee_path = saved_paths
        print(
            Fore.YELLOW
            + (
                "已自动生成岗位 prompt：\n"
                f"- 面试官：{interviewer_path}\n"
                f"- 候选人：{interviewee_path}"
            )
            + Style.RESET_ALL
        )

    interviewer_messages = [
        {"role": "system", "content": get_interviewer_system_prompt(interview_role)},
        {"role": "user", "content": build_interviewer_context(resume_text, role_name)},
    ]
    interviewee_messages = [
        {"role": "system", "content": get_interviewee_system_prompt(interview_role)},
        {
            "role": "user",
            "content": build_interviewee_context(
                resume_text,
                interviewee_context_text,
                role_name,
            ),
        },
    ]

    stop_event = threading.Event()
    input_queue: queue.Queue[str] = queue.Queue()
    start_input_listener(stop_event, input_queue)

    print(Fore.YELLOW + "面试开始。\n" + Style.RESET_ALL)

    current_round = 1
    round_limit = max(1, max_rounds)
    continue_round_step = max(1, continue_rounds)

    try:
        while not stop_event.is_set():
            if current_round > round_limit:
                extra_rounds = prompt_continue(stop_event, input_queue, continue_round_step)
                if extra_rounds <= 0:
                    break
                round_limit += extra_rounds
                print(
                    Fore.YELLOW
                    + f"继续面试，新增 {extra_rounds} 轮，当前总轮次上限为 {round_limit}。"
                    + Style.RESET_ALL
                )

            handle_pending_commands(stop_event, input_queue)
            if stop_event.is_set():
                break

            print(Fore.WHITE + f"--- Round {current_round} ---" + Style.RESET_ALL)
            interviewer_reply = print_streamed_message(
                label="面试官 A",
                color=Fore.CYAN,
                content_stream=interviewer_client.stream_chat_completion(
                    interviewer_messages,
                    temperature=interviewer_temperature,
                ),
            )
            if not interviewer_reply:
                print(Fore.RED + "面试官未返回有效内容，面试终止。" + Style.RESET_ALL)
                break

            interviewer_messages.append({"role": "assistant", "content": interviewer_reply})
            interviewee_messages.append({"role": "user", "content": interviewer_reply})

            handle_pending_commands(stop_event, input_queue)
            if stop_event.is_set():
                break

            interviewee_reply = print_streamed_message(
                label="候选人 B",
                color=Fore.GREEN,
                content_stream=interviewee_client.stream_chat_completion(
                    interviewee_messages,
                    temperature=interviewee_temperature,
                ),
            )
            if not interviewee_reply:
                print(Fore.RED + "候选人未返回有效内容，面试终止。" + Style.RESET_ALL)
                break

            interviewee_messages.append({"role": "assistant", "content": interviewee_reply})
            interviewer_messages.append({"role": "user", "content": interviewee_reply})

            current_round += 1
            handle_pending_commands(stop_event, input_queue)
            print()

    except KeyboardInterrupt:
        print(Fore.RED + "\n检测到键盘中断，面试已结束。" + Style.RESET_ALL)
    except Exception as exc:  # noqa: BLE001
        print(Fore.RED + f"\n运行过程中发生错误：{exc}" + Style.RESET_ALL)
    finally:
        stop_event.set()
        print(Fore.MAGENTA + "\nInterviewLoop 已退出。" + Style.RESET_ALL)


if __name__ == "__main__":
    main()
