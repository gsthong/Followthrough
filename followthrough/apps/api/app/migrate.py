"""Explicit initial migration. Never called implicitly by production API startup."""

from sqlalchemy import Column, MetaData, String, Table, insert, select

from app.db import Base, engine


def migrate():
    metadata = MetaData()
    versions = Table("schema_migrations", metadata, Column("version", String(40), primary_key=True))
    with engine.begin() as connection:
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(73619491)")
        metadata.create_all(connection)
        applied = set(connection.execute(select(versions.c.version)).scalars())
        if "0001_initial" not in applied:
            Base.metadata.create_all(connection)
            connection.execute(insert(versions).values(version="0001_initial"))
        if "0002_integrations" not in applied:
            Base.metadata.create_all(connection)
            if connection.dialect.name == "postgresql":
                connection.exec_driver_sql(
                    "ALTER TABLE outbox ADD COLUMN IF NOT EXISTS lease_token VARCHAR(36)"
                )
                connection.exec_driver_sql(
                    "ALTER TABLE external_mappings ADD COLUMN IF NOT EXISTS remote_description TEXT"
                )
            connection.execute(insert(versions).values(version="0002_integrations"))
        if "0003_resource_binding" not in applied:
            if connection.dialect.name == "postgresql":
                connection.exec_driver_sql(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_provider_external_binding ON integration_connections(provider, external_workspace_id)"
                )
            connection.execute(insert(versions).values(version="0003_resource_binding"))
        if "0004_invites" not in applied:
            Base.metadata.create_all(connection)
            if connection.dialect.name == "postgresql":
                connection.exec_driver_sql(
                    "ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS kind VARCHAR(20) NOT NULL DEFAULT 'demo'"
                )
                connection.exec_driver_sql(
                    "UPDATE workspaces SET kind = 'operator' WHERE synthetic = false"
                )
                connection.exec_driver_sql(
                    "ALTER TABLE people ADD COLUMN IF NOT EXISTS personal_code_hash VARCHAR(64)"
                )
                connection.exec_driver_sql(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_people_personal_code_hash ON people(personal_code_hash)"
                )
            connection.execute(insert(versions).values(version="0004_invites"))
        if "0005_indexes" not in applied:
            if connection.dialect.name == "postgresql":
                for sql in (
                    "CREATE INDEX IF NOT EXISTS ix_tasks_ws_proj_updated ON tasks(workspace_id, project_id, updated_at DESC)",
                    "CREATE INDEX IF NOT EXISTS ix_proposals_ws_status ON proposals(workspace_id, status)",
                    "CREATE INDEX IF NOT EXISTS ix_outbox_poll ON outbox(workspace_id, provider, destination, state, next_run)",
                    "CREATE INDEX IF NOT EXISTS ix_evidence_source ON evidence(source_event_id)",
                    "CREATE INDEX IF NOT EXISTS ix_dependencies_to_task ON dependencies(workspace_id, to_task_id)",
                    "CREATE INDEX IF NOT EXISTS ix_session_tokens_expires ON session_tokens(expires_at)",
                ):
                    connection.exec_driver_sql(sql)
            connection.execute(insert(versions).values(version="0005_indexes"))
        if "0006_retrieval_and_clarifications" not in applied:
            Base.metadata.create_all(connection)
            if connection.dialect.name == "postgresql":
                connection.exec_driver_sql(
                    "ALTER TABLE proposals ADD COLUMN IF NOT EXISTS clarification_options JSONB NOT NULL DEFAULT '{}'::jsonb"
                )
                connection.exec_driver_sql(
                    "ALTER TABLE tasks ADD COLUMN IF NOT EXISTS embedding JSONB"
                )
            connection.execute(insert(versions).values(version="0006_retrieval_and_clarifications"))
    print(
        "Migrations0001_initial/0002_integrations/0003_resource_binding/0004_invites/0005_indexes/0006_retrieval_and_clarifications applied/verified"
    )


if __name__ == "__main__":
    migrate()
