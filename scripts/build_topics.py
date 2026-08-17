#!/usr/bin/env python3
"""Build a separate, reviewable topic map without altering question text."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUESTIONS_PATH = ROOT / "webapp/static/data/questions.json"
OUTPUT_PATH = ROOT / "webapp/static/data/topics.json"

TOPICS = [
    ("seguridad-vial", "Seguridad vial y normativa", "1–4", 1, 4),
    ("bicicletas", "Bicicletas y ciclovías", "4–14", 4, 14),
    ("peatones-movilidad", "Peatones y movilidad sustentable", "15–27", 15, 27),
    ("licencias-infracciones", "Licencias, infracciones y scoring", "28–35", 28, 35),
    ("alcohol-distracciones", "Alcohol, drogas y distracciones", "36–44", 36, 44),
    ("control-documentacion", "Control y documentación", "45–48", 45, 48),
    ("demarcaciones", "Señalización y demarcaciones", "49–57", 49, 57),
    ("prioridades", "Prioridades e intersecciones", "58–68", 58, 68),
    ("maniobras", "Maniobras y adelantamiento", "69–79", 69, 79),
    ("velocidad", "Velocidad y vías rápidas", "80–92", 80, 92),
    ("estacionamiento", "Estacionamiento y detención", "93–104", 93, 104),
    ("conduccion-segura", "Conducción segura y emergencias", "105–118", 105, 118),
    ("vehiculo-seguridad", "Vehículo, mecánica y seguridad", "119–137", 119, 137),
    ("senales-verticales", "Señales verticales", "138–153", 138, 153),
]


def main() -> None:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))["questions"]
    topics = []
    assigned: set[int] = set()
    for slug, name, page_label, first_page, last_page in TOPICS:
        ids = [
            question["id"]
            for question in questions
            if first_page <= question["source_page"] <= last_page
            and question["correct_option"] is not None
            and question["id"] not in assigned
        ]
        assigned.update(ids)
        topics.append(
            {
                "slug": slug,
                "name": name,
                "description": f"Preguntas de las páginas {page_label} del documento fuente.",
                "question_ids": ids,
            }
        )

    expected = {
        question["id"] for question in questions if question["correct_option"] is not None
    }
    missing = sorted(expected - assigned)
    if missing:
        raise SystemExit(f"Preguntas sin tema: {missing}")

    OUTPUT_PATH.write_text(
        json.dumps({"version": 1, "topics": topics}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{len(assigned)} preguntas distribuidas en {len(topics)} temas")


if __name__ == "__main__":
    main()
