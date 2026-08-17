from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_question_bank_and_topic_map_are_complete():
    questions = json.loads(
        (ROOT / "webapp/static/data/questions.json").read_text(encoding="utf-8")
    )["questions"]
    topics = json.loads(
        (ROOT / "webapp/static/data/topics.json").read_text(encoding="utf-8")
    )["topics"]
    usable = {question["id"] for question in questions if question["correct_option"] is not None}
    assigned = [question_id for topic in topics for question_id in topic["question_ids"]]
    assert len(questions) == 460
    assert len(usable) == 459
    assert set(assigned) == usable
    assert len(assigned) == len(set(assigned))


def test_every_referenced_image_exists():
    questions = json.loads(
        (ROOT / "webapp/static/data/questions.json").read_text(encoding="utf-8")
    )["questions"]
    for question in questions:
        if question["image"]:
            filename = Path(question["image"]).name
            assert (ROOT / "webapp/static/questions" / filename).is_file()
