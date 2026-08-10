"""Small versioned SQLite migration runner for the local single-user app.

Keeps schema changes out of FastAPI lifespan while remaining dependency-free.
Each migration is idempotent so interrupted startup can safely retry it.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy import text


async def _columns(conn: AsyncConnection, table: str) -> set[str]:
    rows = await conn.execute(text(f"PRAGMA table_info({table})"))
    return {row[1] for row in rows.fetchall()}


async def _add_missing_columns(
    conn: AsyncConnection, table: str, definitions: tuple[tuple[str, str], ...]
) -> None:
    existing = await _columns(conn, table)
    for name, definition in definitions:
        if name not in existing:
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))


async def _migration_v1(conn: AsyncConnection) -> None:
    await _add_missing_columns(
        conn,
        "skill_topics",
        tuple((name, "FLOAT") for name in ("p_learn", "p_forget", "p_slip", "p_guess")),
    )
    await _add_missing_columns(
        conn,
        "usage_records",
        (("request_id", "VARCHAR(64)"), ("provider", "VARCHAR(32)"), ("model", "VARCHAR(128)")),
    )
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_usage_records_request_id ON usage_records (request_id)")
    )
    await _add_missing_columns(conn, "targets", (("acceptance_criteria", "TEXT"),))
    await _add_missing_columns(
        conn,
        "agent_events",
        (
            ("event_id", "VARCHAR(64)"),
            ("parent_event_id", "VARCHAR(64)"),
            ("cause_by", "VARCHAR(128)"),
            ("schema_version", "VARCHAR(16) DEFAULT '1'"),
            ("idempotency_key", "VARCHAR(128)"),
            ("attempt", "INTEGER DEFAULT 1"),
            ("latency_ms", "INTEGER DEFAULT 0"),
            ("prompt_tokens", "INTEGER DEFAULT 0"),
            ("completion_tokens", "INTEGER DEFAULT 0"),
        ),
    )
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_events_event_id ON agent_events (event_id)"))
    await _add_missing_columns(
        conn,
        "agent_runs",
        (
            ("owner_id", "VARCHAR(64)"),
            ("lease_until", "DATETIME"),
            ("heartbeat_at", "DATETIME"),
            ("attempt", "INTEGER DEFAULT 0"),
        ),
    )


async def _migration_v2(conn: AsyncConnection) -> None:
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS conversation_attachments ("
            "id INTEGER PRIMARY KEY, "
            "conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, "
            "material_id INTEGER NOT NULL REFERENCES materials(id), "
            "display_name VARCHAR(256) NOT NULL, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
    )
    await conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_conversation_attachments_conversation_material "
            "ON conversation_attachments (conversation_id, material_id)"
        )
    )


async def _migration_v3(conn: AsyncConnection) -> None:
    await _add_missing_columns(
        conn,
        "learning_events",
        (
            ("aggregate_type", "VARCHAR(64) DEFAULT 'learning'"),
            ("aggregate_id", "VARCHAR(64) DEFAULT ''"),
            ("caused_by", "VARCHAR(64) DEFAULT 'user'"),
            ("payload_json", "TEXT"),
        ),
    )
    await _add_missing_columns(conn, "learning_evidence", (("kind", "VARCHAR(32) DEFAULT 'observation'"),))
    await _add_missing_columns(conn, "focus_sessions", (("source", "VARCHAR(32) DEFAULT 'user'"),))
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS intervention_proposals ("
            "id INTEGER PRIMARY KEY, event_id VARCHAR(64) NOT NULL, "
            "kind VARCHAR(64) NOT NULL, rationale TEXT DEFAULT '', "
            "status VARCHAR(16) DEFAULT 'draft', "
            "requires_user_confirmation BOOLEAN DEFAULT 1, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
            "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
    )
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_intervention_proposals_event_id ON intervention_proposals (event_id)"))


async def ensure_schema(conn: AsyncConnection) -> int:
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
    )
    current = (await conn.execute(text("SELECT COALESCE(MAX(version), 0) FROM schema_migrations"))).scalar_one()
    if current < 1:
        await _migration_v1(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (1)"))
        current = 1
    if current < 2:
        await _migration_v2(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (2)"))
        current = 2
    if current < 3:
        await _migration_v3(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (3)"))
        current = 3
    return int(current)
