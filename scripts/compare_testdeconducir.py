#!/usr/bin/env python3
"""Download and compare the public Category B question feed.

The downloaded third-party content is stored under external_data/, which is
intentionally ignored by Git. The application question bank is never changed.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_QUESTIONS_PATH = PROJECT_ROOT / "webapp/static/data/questions.json"
OUTPUT_DIR = PROJECT_ROOT / "external_data/testdeconducir"
REMOTE_URL = "https://www.testdeconducir.com.ar/c.php?c=b"
RAW_OUTPUT_PATH = OUTPUT_DIR / "category-b.json"
JSON_REPORT_PATH = OUTPUT_DIR / "comparison.json"
MARKDOWN_REPORT_PATH = OUTPUT_DIR / "comparison.md"
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
NON_ALPHANUMERIC_PATTERN = re.compile(r"[^a-z0-9]+")
SOURCE_HEADING_PATTERN = re.compile(
    r"^\s*ANEXO\s+[IVXLCDM]+[.:]?\s+[A-ZÁÉÍÓÚÜÑ0-9 ,()\-]+\s+"
)


def normalize(value: Any) -> str:
    without_html = HTML_TAG_PATTERN.sub(" ", html.unescape(str(value or "")))
    without_html = SOURCE_HEADING_PATTERN.sub("", without_html)
    without_accents = "".join(
        character
        for character in unicodedata.normalize("NFKD", without_html.casefold())
        if not unicodedata.combining(character)
    )
    return NON_ALPHANUMERIC_PATTERN.sub(" ", without_accents).strip()


def fetch_remote() -> dict[str, Any]:
    request = urllib.request.Request(
        REMOTE_URL,
        headers={"User-Agent": "PracticaBComparison/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("questions"), list):
        raise RuntimeError("El endpoint remoto no devolvió una lista de preguntas")
    return payload


def load_local() -> dict[str, Any]:
    with LOCAL_QUESTIONS_PATH.open(encoding="utf-8") as source:
        payload = json.load(source)
    if not isinstance(payload, dict) or not isinstance(payload.get("questions"), list):
        raise RuntimeError("La base local no contiene una lista de preguntas")
    return payload


def local_correct_text(question: dict[str, Any]) -> str:
    correct_label = question.get("correct_option")
    return next(
        (
            str(option.get("text", ""))
            for option in question.get("options", [])
            if option.get("label") == correct_label
        ),
        "",
    )


def remote_correct_text(question: dict[str, Any]) -> str:
    return next(
        (
            str(option.get("text", ""))
            for option in question.get("responses", [])
            if option.get("correct")
        ),
        "",
    )


def local_options(question: dict[str, Any]) -> list[str]:
    return [str(option.get("text", "")) for option in question.get("options", [])]


def remote_options(question: dict[str, Any]) -> list[str]:
    return [str(option.get("text", "")) for option in question.get("responses", [])]


def pairing_score(
    local: dict[str, Any], remote: dict[str, Any], remote_index: int
) -> float:
    local_values = {normalize(value) for value in local_options(local)}
    remote_values = {normalize(value) for value in remote_options(remote)}
    union = local_values | remote_values
    overlap = len(local_values & remote_values) / len(union) if union else 1.0
    same_options = local_values == remote_values
    same_correct = normalize(local_correct_text(local)) == normalize(
        remote_correct_text(remote)
    )
    same_image_presence = bool(local.get("image")) == bool(remote.get("img"))
    return (
        (100 if same_options else 0)
        + (20 if same_correct else 0)
        + overlap * 10
        + (2 if same_image_presence else 0)
        - abs(int(local["id"]) - remote_index) / 100_000
    )


def difference_record(
    local: dict[str, Any], remote: dict[str, Any], remote_index: int
) -> dict[str, Any]:
    local_option_values = local_options(local)
    remote_option_values = remote_options(remote)
    local_correct = local_correct_text(local)
    remote_correct = remote_correct_text(remote)
    return {
        "local_id": local.get("id"),
        "remote_index": remote_index,
        "question": local.get("question"),
        "remote_question": remote.get("text"),
        "local_options": local_option_values,
        "remote_options": remote_option_values,
        "local_correct": local_correct,
        "remote_correct": remote_correct,
        "same_option_set": {normalize(value) for value in local_option_values}
        == {normalize(value) for value in remote_option_values},
        "same_correct_answer": normalize(local_correct) == normalize(remote_correct),
        "local_image": local.get("image"),
        "remote_image": remote.get("img"),
        "same_image_presence": bool(local.get("image")) == bool(remote.get("img")),
    }


def compare(local_payload: dict[str, Any], remote_payload: dict[str, Any]) -> dict[str, Any]:
    local_questions = local_payload["questions"]
    remote_questions = remote_payload["questions"]
    local_by_text: dict[str, list[dict[str, Any]]] = defaultdict(list)
    remote_by_text: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for question in local_questions:
        local_by_text[normalize(question.get("question"))].append(question)
    for remote_index, question in enumerate(remote_questions, start=1):
        remote_by_text[normalize(question.get("text"))].append(
            (remote_index, question)
        )

    used_local_ids: set[int] = set()
    used_remote_indexes: set[int] = set()
    exact_matches: list[tuple[dict[str, Any], dict[str, Any], int]] = []
    for normalized_text in local_by_text.keys() | remote_by_text.keys():
        possible_pairs = sorted(
            (
                (pairing_score(local, remote, remote_index), local, remote, remote_index)
                for local in local_by_text.get(normalized_text, [])
                for remote_index, remote in remote_by_text.get(normalized_text, [])
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        for _, local, remote, remote_index in possible_pairs:
            local_id = int(local["id"])
            if local_id in used_local_ids or remote_index in used_remote_indexes:
                continue
            used_local_ids.add(local_id)
            used_remote_indexes.add(remote_index)
            exact_matches.append((local, remote, remote_index))

    unmatched_remote = [
        {"remote_index": remote_index, "question": remote.get("text")}
        for remote_index, remote in enumerate(remote_questions, start=1)
        if remote_index not in used_remote_indexes
    ]

    unmatched_local = [
        {"local_id": question.get("id"), "question": question.get("question")}
        for question in local_questions
        if int(question["id"]) not in used_local_ids
    ]

    for remote in unmatched_remote:
        remote_text = normalize(remote["question"])
        best = max(
            local_questions,
            key=lambda candidate: SequenceMatcher(
                None, remote_text, normalize(candidate.get("question"))
            ).ratio(),
        )
        remote["closest_local_id"] = best.get("id")
        remote["closest_similarity"] = round(
            SequenceMatcher(
                None, remote_text, normalize(best.get("question"))
            ).ratio(),
            4,
        )

    differences = []
    for local, remote, remote_index in exact_matches:
        item = difference_record(local, remote, remote_index)
        if not (
            item["same_option_set"]
            and item["same_correct_answer"]
            and item["same_image_presence"]
        ):
            differences.append(item)
    exact_option_sets = len(exact_matches) - sum(
        not item["same_option_set"] for item in differences
    )
    exact_correct_answers = len(exact_matches) - sum(
        not item["same_correct_answer"] for item in differences
    )
    answer_conflicts_same_options = [
        item
        for item in differences
        if item["same_option_set"] and not item["same_correct_answer"]
    ]
    option_set_differences = [item for item in differences if not item["same_option_set"]]
    image_presence_differences = [
        item for item in differences if not item["same_image_presence"]
    ]

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_url": REMOTE_URL,
        "local_source": str(LOCAL_QUESTIONS_PATH.relative_to(PROJECT_ROOT)),
        "summary": {
            "local_questions": len(local_questions),
            "remote_questions": len(remote_questions),
            "exact_question_matches": len(exact_matches),
            "unmatched_local": len(unmatched_local),
            "unmatched_remote": len(unmatched_remote),
            "exact_option_sets": exact_option_sets,
            "different_option_sets": len(option_set_differences),
            "exact_correct_answers": exact_correct_answers,
            "different_correct_answers": len(exact_matches) - exact_correct_answers,
            "answer_conflicts_with_same_options": len(answer_conflicts_same_options),
            "different_image_presence": len(image_presence_differences),
            "remote_questions_with_images": sum(
                bool(question.get("img")) for question in remote_questions
            ),
        },
        "unmatched_local": unmatched_local,
        "unmatched_remote": unmatched_remote,
        "answer_conflicts_with_same_options": answer_conflicts_same_options,
        "option_set_differences": option_set_differences,
        "image_presence_differences": image_presence_differences,
    }


def markdown_cell(value: Any) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Comparación con Test de Conducir — Categoría B",
        "",
        f"Generado: `{report['generated_at']}`  ",
        f"Fuente: {report['source_url']}  ",
        f"Base local: `{report['local_source']}`",
        "",
        "## Resumen",
        "",
        "| Métrica | Cantidad |",
        "|---|---:|",
    ]
    for key, value in summary.items():
        lines.append(f"| `{key}` | {value} |")

    lines.extend(["", "## Conflictos de respuesta con las mismas opciones", ""])
    conflicts = report["answer_conflicts_with_same_options"]
    if conflicts:
        lines.extend(
            [
                "| ID local | Pregunta | Correcta local | Correcta remota |",
                "|---:|---|---|---|",
            ]
        )
        for item in conflicts:
            lines.append(
                f"| {item['local_id']} | {markdown_cell(item['question'])} | "
                f"{markdown_cell(item['local_correct'])} | "
                f"{markdown_cell(item['remote_correct'])} |"
            )
    else:
        lines.append("No se encontraron conflictos.")

    lines.extend(["", "## Preguntas no emparejadas", ""])
    if report["unmatched_remote"]:
        for item in report["unmatched_remote"]:
            lines.append(
                f"- Remota #{item['remote_index']}: {markdown_cell(item['question'])} "
                f"(más cercana: ID {item['closest_local_id']}, "
                f"similitud {item['closest_similarity']})"
            )
    if report["unmatched_local"]:
        for item in report["unmatched_local"]:
            lines.append(
                f"- Local ID {item['local_id']}: {markdown_cell(item['question'])}"
            )
    if not report["unmatched_remote"] and not report["unmatched_local"]:
        lines.append("Todas las preguntas fueron emparejadas.")

    lines.extend(["", "## Diferencias en opciones", ""])
    for item in report["option_set_differences"]:
        lines.extend(
            [
                f"### ID local {item['local_id']} / remota #{item['remote_index']}",
                "",
                markdown_cell(item["question"]),
                "",
                f"- Local: {' / '.join(map(markdown_cell, item['local_options']))}",
                f"- Remota: {' / '.join(map(markdown_cell, item['remote_options']))}",
                f"- Correcta local: {markdown_cell(item['local_correct'])}",
                f"- Correcta remota: {markdown_cell(item['remote_correct'])}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    remote_payload = fetch_remote()
    local_payload = load_local()
    report = compare(local_payload, remote_payload)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    raw_bytes = (
        json.dumps(remote_payload, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    )
    RAW_OUTPUT_PATH.write_bytes(raw_bytes)
    report["download_sha256"] = hashlib.sha256(raw_bytes).hexdigest()
    JSON_REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    MARKDOWN_REPORT_PATH.write_text(render_markdown(report), encoding="utf-8")

    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(f"Raw questions: {RAW_OUTPUT_PATH}")
    print(f"JSON report: {JSON_REPORT_PATH}")
    print(f"Markdown report: {MARKDOWN_REPORT_PATH}")


if __name__ == "__main__":
    main()
