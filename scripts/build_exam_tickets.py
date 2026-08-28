#!/usr/bin/env python3
"""Build a deterministic set of balanced Category B exam tickets."""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUESTIONS_PATH = ROOT / "webapp/static/data/questions.json"
TOPICS_PATH = ROOT / "webapp/static/data/topics.json"
OUTPUT_PATH = ROOT / "webapp/static/data/exam_tickets.json"

VERSION = 1
TICKET_COUNT = 23
QUESTIONS_PER_TICKET = 40
PASSING_SCORE = 34
DURATION_MINUTES = 45
RANDOM_SEED = 20250828
RESTART_COUNT = 12
SWAPS_PER_RESTART = 120_000


def load_source() -> tuple[list[dict], list[dict]]:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))["questions"]
    topics = json.loads(TOPICS_PATH.read_text(encoding="utf-8"))["topics"]
    return questions, topics


def build_placements(
    rng: random.Random,
    two_option_ids: list[int],
    three_option_ids: list[int],
) -> list[list[dict]]:
    groups: list[tuple[list[int], int, list[int]]] = [
        (two_option_ids, 3, [18, 19, 20]),
        (three_option_ids, 17, list(range(1, 18))),
    ]
    placements: list[list[dict]] = []

    for source_ids, group_size, offsets in groups:
        shuffled = source_ids.copy()
        rng.shuffle(shuffled)
        rng.shuffle(offsets)
        group: list[dict] = []
        for source_ticket in range(TICKET_COUNT):
            for slot in range(group_size):
                question_id = shuffled[source_ticket * group_size + slot]
                destination = (source_ticket + offsets[slot]) % TICKET_COUNT
                group.append(
                    {
                        "question_id": question_id,
                        "tickets": (source_ticket, destination),
                    }
                )
        placements.append(group)

    return placements


def materialize(placements: list[list[dict]]) -> list[list[int]]:
    tickets: list[list[int]] = [[] for _ in range(TICKET_COUNT)]
    for group in placements:
        for placement in group:
            for ticket_index in placement["tickets"]:
                tickets[ticket_index].append(placement["question_id"])
    return tickets


def candidate_score(
    tickets: list[list[int]],
    question_topic: dict[int, str],
    topic_sizes: dict[str, int],
) -> tuple[int, int, float, int]:
    outside_ideal = 0
    missing_topics = 0
    squared_deviation = 0.0
    for ticket in tickets:
        counts = Counter(question_topic[question_id] for question_id in ticket)
        for slug, size in topic_sizes.items():
            expected = size * 2 / TICKET_COUNT
            low = math.floor(expected)
            high = math.ceil(expected)
            actual = counts[slug]
            if actual < low:
                outside_ideal += low - actual
            elif actual > high:
                outside_ideal += actual - high
            if actual == 0:
                missing_topics += 1
            squared_deviation += (actual - expected) ** 2

    sets = [set(ticket) for ticket in tickets]
    max_overlap = max(
        len(sets[left] & sets[right])
        for left in range(TICKET_COUNT)
        for right in range(left + 1, TICKET_COUNT)
    )
    return outside_ideal, missing_topics, squared_deviation, max_overlap


def optimize_placements(
    rng: random.Random,
    placements: list[list[dict]],
    question_topic: dict[int, str],
    topic_sizes: dict[str, int],
) -> list[list[dict]]:
    counts = [Counter() for _ in range(TICKET_COUNT)]
    for group in placements:
        for placement in group:
            topic = question_topic[placement["question_id"]]
            for ticket_index in placement["tickets"]:
                counts[ticket_index][topic] += 1

    bounds = {
        slug: (
            math.floor(size * 2 / TICKET_COUNT),
            math.ceil(size * 2 / TICKET_COUNT),
            size * 2 / TICKET_COUNT,
        )
        for slug, size in topic_sizes.items()
    }

    def penalty(ticket_index: int, topic: str) -> float:
        actual = counts[ticket_index][topic]
        low, high, expected = bounds[topic]
        outside = max(low - actual, 0, actual - high)
        missing = 1 if actual == 0 else 0
        return outside * 100_000 + missing * 1_000 + (actual - expected) ** 2

    for swap_index in range(SWAPS_PER_RESTART):
        group = rng.choice(placements)
        left, right = rng.sample(range(len(group)), 2)
        left_placement = group[left]
        right_placement = group[right]
        left_topic = question_topic[left_placement["question_id"]]
        right_topic = question_topic[right_placement["question_id"]]
        if left_topic == right_topic:
            continue

        deltas: dict[tuple[int, str], int] = Counter()
        for ticket_index in left_placement["tickets"]:
            deltas[(ticket_index, left_topic)] -= 1
            deltas[(ticket_index, right_topic)] += 1
        for ticket_index in right_placement["tickets"]:
            deltas[(ticket_index, right_topic)] -= 1
            deltas[(ticket_index, left_topic)] += 1

        old_penalty = sum(penalty(ticket, topic) for ticket, topic in deltas)
        for (ticket, topic), delta in deltas.items():
            counts[ticket][topic] += delta
        new_penalty = sum(penalty(ticket, topic) for ticket, topic in deltas)

        temperature = max(0.02, 4 * (1 - swap_index / SWAPS_PER_RESTART))
        accept = new_penalty <= old_penalty or rng.random() < math.exp(
            min(0.0, (old_penalty - new_penalty) / temperature)
        )
        if accept:
            left_placement["question_id"], right_placement["question_id"] = (
                right_placement["question_id"],
                left_placement["question_id"],
            )
        else:
            for (ticket, topic), delta in deltas.items():
                counts[ticket][topic] -= delta

        if swap_index % 2_000 == 0:
            score = candidate_score(
                materialize(placements), question_topic, topic_sizes
            )
            if score[0] == 0:
                return placements

    return placements


def main() -> None:
    questions, topics = load_source()
    usable = [question for question in questions if question["correct_option"] is not None]
    by_id = {int(question["id"]): question for question in usable}
    question_topic = {
        int(question_id): topic["slug"]
        for topic in topics
        for question_id in topic["question_ids"]
    }
    topic_sizes = {topic["slug"]: len(topic["question_ids"]) for topic in topics}
    two_option_ids = [question_id for question_id, question in by_id.items() if len(question["options"]) == 2]
    three_option_ids = [question_id for question_id, question in by_id.items() if len(question["options"]) == 3]

    if len(usable) != 460 or len(two_option_ids) != 69 or len(three_option_ids) != 391:
        raise SystemExit("La base ya no coincide con el diseño de 23 billetes")

    rng = random.Random(RANDOM_SEED)
    best_tickets: list[list[int]] | None = None
    best_score: tuple[int, int, float, int] | None = None
    for _ in range(RESTART_COUNT):
        placements = build_placements(rng, two_option_ids, three_option_ids)
        optimize_placements(rng, placements, question_topic, topic_sizes)
        candidate = materialize(placements)
        score = candidate_score(candidate, question_topic, topic_sizes)
        if best_score is None or score < best_score:
            best_tickets = candidate
            best_score = score
            if score[0] == 0 and score[1] == 1 and score[3] <= 4:
                break

    assert best_tickets is not None and best_score is not None
    order_rng = random.Random(RANDOM_SEED + 1)
    for ticket in best_tickets:
        order_rng.shuffle(ticket)

    output = {
        "version": VERSION,
        "ticket_count": TICKET_COUNT,
        "questions_per_ticket": QUESTIONS_PER_TICKET,
        "passing_score": PASSING_SCORE,
        "duration_minutes": DURATION_MINUTES,
        "source_question_count": len(usable),
        "generation": {
            "seed": RANDOM_SEED,
            "question_appearances": 2,
            "two_option_questions_per_ticket": 6,
            "three_option_questions_per_ticket": 34,
            "balance_score": {
                "topic_slots_outside_ideal": best_score[0],
                "missing_topic_slots": best_score[1],
                "maximum_pair_overlap": best_score[3],
            },
        },
        "tickets": [
            {"number": index + 1, "question_ids": question_ids}
            for index, question_ids in enumerate(best_tickets)
        ],
    }
    OUTPUT_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"{TICKET_COUNT} billetes creados; "
        f"balance={best_score[0]}, temas ausentes={best_score[1]}, "
        f"solapamiento máximo={best_score[3]}"
    )


if __name__ == "__main__":
    main()
