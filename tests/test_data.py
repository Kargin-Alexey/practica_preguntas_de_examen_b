from __future__ import annotations

import json
import math
from collections import Counter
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
    assert len(usable) == 460
    assert set(assigned) == usable
    assert len(assigned) == len(set(assigned))


def test_manually_reviewed_source_anomalies_stay_corrected():
    questions = json.loads(
        (ROOT / "webapp/static/data/questions.json").read_text(encoding="utf-8")
    )["questions"]
    by_id = {question["id"]: question for question in questions}

    assert by_id[182]["options"] == [
        {"label": "A", "text": "Azul."},
        {"label": "B", "text": "Blanco."},
        {"label": "C", "text": "Rojo."},
    ]
    assert by_id[182]["correct_option"] == "A"
    assert by_id[385]["correct_option"] == "A"
    assert by_id[385]["detected_correct_options"] == ["A"]
    assert by_id[385]["has_anomaly"] is False


def test_every_referenced_image_exists():
    questions = json.loads(
        (ROOT / "webapp/static/data/questions.json").read_text(encoding="utf-8")
    )["questions"]
    for question in questions:
        if question["image"]:
            filename = Path(question["image"]).name
            assert (ROOT / "webapp/static/questions" / filename).is_file()


def test_fixed_exam_tickets_cover_every_question_twice_and_stay_balanced():
    questions = json.loads(
        (ROOT / "webapp/static/data/questions.json").read_text(encoding="utf-8")
    )["questions"]
    topics = json.loads(
        (ROOT / "webapp/static/data/topics.json").read_text(encoding="utf-8")
    )["topics"]
    payload = json.loads(
        (ROOT / "webapp/static/data/exam_tickets.json").read_text(encoding="utf-8")
    )
    by_id = {question["id"]: question for question in questions}
    topic_by_question = {
        question_id: topic["slug"]
        for topic in topics
        for question_id in topic["question_ids"]
    }

    assert payload["version"] == 1
    assert payload["ticket_count"] == 23
    assert payload["questions_per_ticket"] == 40
    assert payload["passing_score"] == 34
    assert payload["duration_minutes"] == 45
    assert len(payload["tickets"]) == 23

    appearances = Counter()
    missing_topic_slots = 0
    ticket_sets = []
    for expected_number, ticket in enumerate(payload["tickets"], start=1):
        ids = ticket["question_ids"]
        assert ticket["number"] == expected_number
        assert len(ids) == 40
        assert len(set(ids)) == 40
        assert sum(len(by_id[question_id]["options"]) == 2 for question_id in ids) == 6
        assert sum(len(by_id[question_id]["options"]) == 3 for question_id in ids) == 34
        appearances.update(ids)
        ticket_sets.append(set(ids))

        topic_counts = Counter(topic_by_question[question_id] for question_id in ids)
        for topic in topics:
            expected = len(topic["question_ids"]) * 2 / payload["ticket_count"]
            assert math.floor(expected) <= topic_counts[topic["slug"]] <= math.ceil(expected)
            missing_topic_slots += topic_counts[topic["slug"]] == 0

    assert set(appearances) == set(by_id)
    assert set(appearances.values()) == {2}
    assert missing_topic_slots == 1
    assert max(
        len(ticket_sets[left] & ticket_sets[right])
        for left in range(len(ticket_sets))
        for right in range(left + 1, len(ticket_sets))
    ) <= 2
