from __future__ import annotations

import logging
import unicodedata
from pathlib import Path

import pdfplumber


SUPPORTED_SUFFIXES = {".pdf", ".md", ".txt"}
logging.getLogger("pdfminer").setLevel(logging.ERROR)


def sanitize_text(text: str) -> str:
    cleaned_chars: list[str] = []
    for char in text:
        category = unicodedata.category(char)
        if char in {"\n", "\r", "\t"}:
            cleaned_chars.append(char)
            continue
        if category.startswith("C"):
            continue
        if category == "Co":
            continue
        cleaned_chars.append(char)
    return "".join(cleaned_chars).strip()


def extract_pdf_text(file_path: Path) -> str:
    try:
        with pdfplumber.open(file_path) as pdf:
            page_texts = []
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                if page_text.strip():
                    page_texts.append(page_text.strip())
        return sanitize_text("\n\n".join(page_texts))
    except Exception:
        return ""


def extract_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES or not file_path.is_file():
        return ""

    if suffix == ".pdf":
        return extract_pdf_text(file_path)

    try:
        return sanitize_text(file_path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return sanitize_text(file_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return ""


def iter_supported_files(directory: Path) -> list[Path]:
    if not directory.exists() or not directory.is_dir():
        return []
    candidates = (
        file_path
        for file_path in directory.rglob("*")
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    return sorted(
        candidates,
        key=lambda file_path: file_path.relative_to(directory).as_posix().lower(),
    )


def combine_documents(directory: Path, semantic_label: str = "材料") -> str:
    blocks: list[str] = []
    for file_path in iter_supported_files(directory):
        text = extract_text(file_path)
        if not text:
            continue
        relative_path = file_path.relative_to(directory).as_posix()
        blocks.append(
            f"===== {semantic_label} | 来源: {relative_path} =====\n{text}"
        )
    return "\n\n".join(blocks).strip()
