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
    print("Migrations0001_initial/0002_integrations/0003_resource_binding applied/verified")


if __name__ == "__main__":
    migrate()
