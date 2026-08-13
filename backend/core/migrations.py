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


async def _migration_v4(conn: AsyncConnection) -> None:
    """Add workspace scope to all pre-existing user-owned tables.

    Existing desktop data is assigned to workspace 1.  The bootstrap step
    creates that workspace before any private-web request is accepted.
    """
    scoped_tables = (
        "agent_runs", "agent_events", "agent_action_executions", "blindspot_profiles",
        "conversations", "messages", "conversation_attachments", "fsrs_cards",
        "revision_queue", "focus_sessions", "intervention_proposals", "learning_events",
        "learning_evidence", "materials", "coach_policies",
        "quiz_questions", "quiz_attempts", "skill_topics", "skill_graph_edges", "mastery_scores",
        "targets", "learning_plans", "plan_stages", "learning_tasks", "transfer_attempts",
        "usage_records", "profile", "providers",
    )
    for table in scoped_tables:
        await _add_missing_columns(conn, table, (("workspace_id", "INTEGER DEFAULT 1"),))
        await conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_workspace_id ON {table} (workspace_id)"))
    await _add_missing_columns(
        conn,
        "learning_events",
        (
            ("schema_version", "VARCHAR(16) DEFAULT '1'"),
            ("correlation_id", "VARCHAR(96)"),
            ("causation_id", "VARCHAR(96)"),
            ("idempotency_key", "VARCHAR(160)"),
        ),
    )
    await _add_missing_columns(
        conn,
        "intervention_proposals",
        (
            ("decision_key", "VARCHAR(160)"),
            ("task_id", "INTEGER"),
            ("decision_reason", "TEXT"),
            ("decided_at", "DATETIME"),
        ),
    )
    await _add_missing_columns(
        conn,
        "learning_tasks",
        (("source_proposal_id", "INTEGER"), ("idempotency_key", "VARCHAR(160)")),
    )
    await _add_missing_columns(conn, "quiz_attempts", (("idempotency_key", "VARCHAR(160)"),))
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_quiz_attempts_idempotency ON quiz_attempts (idempotency_key)"))
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_events_idempotency ON learning_events (idempotency_key)"))
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_interventions_decision_key ON intervention_proposals (decision_key)"))
    await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_tasks_idempotency ON learning_tasks (idempotency_key)"))
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS outbox_messages ("
            "id INTEGER PRIMARY KEY, message_id VARCHAR(96) NOT NULL UNIQUE, "
            "workspace_id INTEGER DEFAULT 1, aggregate_type VARCHAR(64) NOT NULL, "
            "aggregate_id VARCHAR(96) NOT NULL, event_type VARCHAR(96) NOT NULL, "
            "payload JSON DEFAULT '{}', status VARCHAR(24) DEFAULT 'pending', "
            "available_at DATETIME DEFAULT CURRENT_TIMESTAMP, claimed_at DATETIME, "
            "processed_at DATETIME, attempt INTEGER DEFAULT 0, last_error TEXT)"
        )
    )
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_outbox_messages_status ON outbox_messages (status, available_at)"))
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS interview_sessions ("
            "id INTEGER PRIMARY KEY, workspace_id INTEGER DEFAULT 1, subject VARCHAR(128) NOT NULL, "
            "target_id INTEGER, resume_material_id INTEGER, jd_material_id INTEGER, status VARCHAR(24) DEFAULT 'active', "
            "difficulty INTEGER DEFAULT 2, metadata_json JSON DEFAULT '{}', started_at DATETIME DEFAULT CURRENT_TIMESTAMP, completed_at DATETIME)"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS interview_turns ("
            "id INTEGER PRIMARY KEY, workspace_id INTEGER DEFAULT 1, session_id INTEGER NOT NULL, sequence INTEGER DEFAULT 0, "
            "question TEXT NOT NULL, answer TEXT, evaluation JSON DEFAULT '{}', evidence_id INTEGER, followup_reason VARCHAR(256) DEFAULT '', "
            "status VARCHAR(24) DEFAULT 'presented', created_at DATETIME DEFAULT CURRENT_TIMESTAMP, submitted_at DATETIME)"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS learning_state_snapshots ("
            "id INTEGER PRIMARY KEY, workspace_id INTEGER DEFAULT 1, subject VARCHAR(128) NOT NULL, "
            "version INTEGER DEFAULT 0, mastery FLOAT DEFAULT 0, uncertainty FLOAT DEFAULT 1, "
            "error_streak INTEGER DEFAULT 0, evidence_count INTEGER DEFAULT 0, "
            "projected_from_event_id VARCHAR(96), updated_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
            "CONSTRAINT uq_learning_state_subject UNIQUE(workspace_id, subject))"
        )
    )
    await conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS task_actions ("
            "id INTEGER PRIMARY KEY, workspace_id INTEGER DEFAULT 1, task_id INTEGER NOT NULL, "
            "action VARCHAR(24) NOT NULL, previous_status VARCHAR(16), next_status VARCHAR(16) NOT NULL, "
            "idempotency_key VARCHAR(160) NOT NULL UNIQUE, metadata JSON DEFAULT '{}', "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
    )
    await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_task_actions_task_id ON task_actions (task_id, created_at)"))


async def _migration_v5(conn: AsyncConnection) -> None:
    """迁移探针持久化：transfer_attempts 补 feedback / evidence_failures 列。"""
    await _add_missing_columns(
        conn,
        "transfer_attempts",
        (
            ("feedback", "TEXT DEFAULT ''"),
            ("evidence_failures", "INTEGER DEFAULT 0"),
        ),
    )


async def _migration_v6(conn: AsyncConnection) -> None:
    """能力图谱主题名唯一：根治同名主题串边（skill_topics.name）。

    SQLite 加唯一约束需重建表；先查重名数据（若有则保留第一条、其余改名加后缀）。
    """
    rows = (await conn.execute(text("SELECT id, name FROM skill_topics ORDER BY id"))).fetchall()
    seen: dict[str, int] = {}
    for row_id, name in rows:
        if name in seen:
            suffix = 2
            new_name = f"{name} ({suffix})"
            while new_name in seen:
                suffix += 1
                new_name = f"{name} ({suffix})"
            await conn.execute(text("UPDATE skill_topics SET name=:n WHERE id=:i"), {"n": new_name, "i": row_id})
            seen[new_name] = row_id
        else:
            seen[name] = row_id
    await conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_skill_topics_name ON skill_topics (name)")
    )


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
    if current < 4:
        await _migration_v4(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (4)"))
        current = 4
    if current < 5:
        await _migration_v5(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (5)"))
        current = 5
    if current < 6:
        await _migration_v6(conn)
        await conn.execute(text("INSERT INTO schema_migrations(version) VALUES (6)"))
        current = 6
    return int(current)
