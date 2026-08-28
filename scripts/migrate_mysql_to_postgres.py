#!/usr/bin/env python3
"""Copy Práctica B accounts and progress from MySQL to Postgres.

The script is idempotent. It preserves user IDs and only replaces a progress
row when the source row is at least as recent as the target row.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as postgres_insert

from webapp import make_engine, metadata, user_progress, users


def required_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Falta la variable {name}")
    return value


def rows_as_dicts(connection: Any, table: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(select(table)).mappings()]


def migrate() -> dict[str, dict[str, int]]:
    source_url = required_environment("SOURCE_DATABASE_URL")
    target_url = required_environment("TARGET_DATABASE_URL")
    target_schema = os.environ.get("TARGET_DATABASE_SCHEMA", "practica_b")

    source_engine = make_engine(source_url)
    target_engine = make_engine(target_url, target_schema)
    if source_engine.dialect.name != "mysql":
        raise RuntimeError("SOURCE_DATABASE_URL no apunta a MySQL")
    if target_engine.dialect.name != "postgresql":
        raise RuntimeError("TARGET_DATABASE_URL no apunta a Postgres")

    metadata.create_all(target_engine)
    with source_engine.connect() as source:
        source_users = rows_as_dicts(source, users)
        source_progress = rows_as_dicts(source, user_progress)

    with target_engine.begin() as target:
        if source_users:
            user_insert = postgres_insert(users).values(source_users)
            target.execute(
                user_insert.on_conflict_do_update(
                    index_elements=[users.c.id],
                    set_={
                        "username": user_insert.excluded.username,
                        "username_key": user_insert.excluded.username_key,
                        "password_hash": user_insert.excluded.password_hash,
                        "created_at": user_insert.excluded.created_at,
                    },
                )
            )

        if source_progress:
            progress_insert = postgres_insert(user_progress).values(source_progress)
            target.execute(
                progress_insert.on_conflict_do_update(
                    index_elements=[user_progress.c.user_id],
                    set_={
                        "payload": progress_insert.excluded.payload,
                        "updated_at": progress_insert.excluded.updated_at,
                    },
                    where=(
                        progress_insert.excluded.updated_at
                        >= user_progress.c.updated_at
                    ),
                )
            )

        quoted_schema = target_engine.dialect.identifier_preparer.quote_schema(
            target_schema
        )
        target.execute(
            text(
                "SELECT setval("
                "pg_get_serial_sequence(:table_name, 'id'), "
                "COALESCE(MAX(id), 1), COUNT(*) > 0"
                f") FROM {quoted_schema}.users"
            ),
            {"table_name": f"{target_schema}.users"},
        )

        target_users = int(target.execute(select(func.count()).select_from(users)).scalar_one())
        target_progress = int(
            target.execute(select(func.count()).select_from(user_progress)).scalar_one()
        )

    result = {
        "source": {"users": len(source_users), "progress": len(source_progress)},
        "target": {"users": target_users, "progress": target_progress},
    }
    if target_users < len(source_users) or target_progress < len(source_progress):
        raise RuntimeError(f"La verificación de conteos falló: {result}")
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(migrate(), ensure_ascii=False))
    except Exception as error:
        print(f"Migration failed: {error}", file=sys.stderr)
        raise
