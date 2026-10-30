"""Persistencia de estado: SQLite directo, SQL explicito, migraciones por user_version."""

from sr_aurum.persistence.engine import Migration, connect, migrate, schema_version

__all__ = ["Migration", "connect", "migrate", "schema_version"]
