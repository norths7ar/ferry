"""SQLite schema and typed repositories for the first persistent boundaries."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from backend.credentials import WindowsCredentialProtector
from backend.storage.records import HarnessRecord, ModelRecord, ProviderRecord, RequestRecord

SCHEMA_VERSION = 1
_SCHEMA = (
    """CREATE TABLE providers (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
        protocol TEXT NOT NULL, base_url TEXT NOT NULL)""",
    """CREATE TABLE credentials (
        provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
        name TEXT NOT NULL, protection TEXT NOT NULL, ciphertext BLOB NOT NULL,
        PRIMARY KEY (provider_id, name))""",
    """CREATE TABLE models (
        route_id TEXT PRIMARY KEY,
        provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
        native_model_id TEXT NOT NULL, display_name TEXT NOT NULL,
        context_length INTEGER, input_modalities TEXT NOT NULL,
        reasoning_levels TEXT NOT NULL, visible INTEGER NOT NULL, priority INTEGER NOT NULL)""",
    """CREATE TABLE harness_records (
        id TEXT PRIMARY KEY, client TEXT NOT NULL, config_path TEXT NOT NULL,
        protected_snapshot BLOB NOT NULL, applied_at TEXT NOT NULL)""",
    # Historical observations survive deletion of a connection or its model catalog.
    """CREATE TABLE requests (
        id TEXT PRIMARY KEY, started_at TEXT NOT NULL, provider_id TEXT NOT NULL,
        model_id TEXT NOT NULL, status TEXT NOT NULL, duration_ms REAL NOT NULL,
        input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER,
        cached_input_tokens INTEGER, error_code TEXT)""",
    "CREATE INDEX requests_started_at ON requests(started_at)",
)


class Providers:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def save(self, record: ProviderRecord) -> None:
        endpoint = urlsplit(record.base_url)
        if endpoint.username is not None or endpoint.password is not None:
            raise ValueError("Provider base URL must not contain embedded credentials")
        with self._db:
            self._db.execute(
                """INSERT INTO providers VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind,
                protocol=excluded.protocol, base_url=excluded.base_url""",
                (record.id, record.name, record.kind, record.protocol, record.base_url),
            )

    def list(self) -> list[ProviderRecord]:
        return [
            ProviderRecord(*row) for row in self._db.execute("SELECT * FROM providers ORDER BY id")
        ]

    def delete(self, provider_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM providers WHERE id=?", (provider_id,))


class Models:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def save(self, record: ModelRecord) -> None:
        with self._db:
            self._db.execute(
                """INSERT INTO models VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(route_id) DO UPDATE SET provider_id=excluded.provider_id,
                native_model_id=excluded.native_model_id, display_name=excluded.display_name,
                context_length=excluded.context_length, input_modalities=excluded.input_modalities,
                reasoning_levels=excluded.reasoning_levels, visible=excluded.visible,
                priority=excluded.priority""",
                (
                    record.route_id,
                    record.provider_id,
                    record.native_model_id,
                    record.display_name,
                    record.context_length,
                    json.dumps(record.input_modalities),
                    json.dumps(record.reasoning_levels),
                    record.visible,
                    record.priority,
                ),
            )

    def list(self) -> list[ModelRecord]:
        return [
            ModelRecord(
                row[0],
                row[1],
                row[2],
                row[3],
                row[4],
                tuple(json.loads(row[5])),
                tuple(json.loads(row[6])),
                bool(row[7]),
                row[8],
            )
            for row in self._db.execute("SELECT * FROM models ORDER BY priority DESC, route_id")
        ]

    def delete(self, route_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM models WHERE route_id=?", (route_id,))


class Credentials:
    def __init__(
        self, connection: sqlite3.Connection, protector: WindowsCredentialProtector
    ) -> None:
        self._db = connection
        self._protector = protector

    def set(self, provider_id: str, name: str, plaintext: bytes) -> None:
        ciphertext = self._protector.protect(plaintext)
        with self._db:
            self._db.execute(
                """INSERT INTO credentials VALUES (?, ?, 'windows-dpapi-user-v1', ?)
                ON CONFLICT(provider_id, name) DO UPDATE SET
                protection=excluded.protection, ciphertext=excluded.ciphertext""",
                (provider_id, name, ciphertext),
            )

    def get(self, provider_id: str, name: str) -> bytes | None:
        row = self._db.execute(
            "SELECT protection, ciphertext FROM credentials WHERE provider_id=? AND name=?",
            (provider_id, name),
        ).fetchone()
        if row is None:
            return None
        if row[0] != "windows-dpapi-user-v1":
            raise ValueError("Unsupported credential protection format")
        return self._protector.unprotect(row[1])

    def delete(self, provider_id: str, name: str) -> None:
        with self._db:
            self._db.execute(
                "DELETE FROM credentials WHERE provider_id=? AND name=?", (provider_id, name)
            )


class Harness:
    def __init__(
        self, connection: sqlite3.Connection, protector: WindowsCredentialProtector
    ) -> None:
        self._db = connection
        self._protector = protector

    def save(
        self, *, record_id: str, client: str, config_path: str, snapshot: bytes, applied_at: str
    ) -> None:
        protected = self._protector.protect(snapshot)
        with self._db:
            self._db.execute(
                """INSERT INTO harness_records VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET client=excluded.client,
                config_path=excluded.config_path, protected_snapshot=excluded.protected_snapshot,
                applied_at=excluded.applied_at""",
                (record_id, client, config_path, protected, applied_at),
            )

    def list(self) -> list[HarnessRecord]:
        return [
            HarnessRecord(row[0], row[1], row[2], bool(row[3]), row[4])
            for row in self._db.execute(
                "SELECT id, client, config_path, protected_snapshot IS NOT NULL, applied_at "
                "FROM harness_records ORDER BY id"
            )
        ]

    def read_snapshot(self, record_id: str) -> bytes | None:
        row = self._db.execute(
            "SELECT protected_snapshot FROM harness_records WHERE id=?", (record_id,)
        ).fetchone()
        return None if row is None else self._protector.unprotect(row[0])

    def delete(self, record_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM harness_records WHERE id=?", (record_id,))


class Requests:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def add(self, record: RequestRecord) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    record.started_at,
                    record.provider_id,
                    record.model_id,
                    record.status,
                    record.duration_ms,
                    record.input_tokens,
                    record.output_tokens,
                    record.reasoning_tokens,
                    record.cached_input_tokens,
                    record.error_code,
                ),
            )

    def recent(self, limit: int = 100) -> list[RequestRecord]:
        if limit < 1:
            raise ValueError("Limit must be positive")
        return [
            RequestRecord(*row)
            for row in self._db.execute(
                "SELECT * FROM requests ORDER BY started_at DESC, id DESC LIMIT ?", (limit,)
            )
        ]


class Storage:
    """Own one SQLite connection on its creating thread (the backend event loop)."""

    def __init__(
        self, connection: sqlite3.Connection, path: Path, protector: WindowsCredentialProtector
    ) -> None:
        self._db = connection
        self.path = path
        self.providers = Providers(connection)
        self.models = Models(connection)
        self.credentials = Credentials(connection, protector)
        self.harness = Harness(connection, protector)
        self.requests = Requests(connection)

    @classmethod
    def open(cls, data_dir: Path) -> Storage:
        protector = WindowsCredentialProtector()
        data_dir.mkdir(parents=True, exist_ok=True)
        path = data_dir / "ferry.sqlite3"
        connection = sqlite3.connect(path, timeout=10)
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if mode != "wal":
                raise RuntimeError("Ferry storage requires SQLite WAL mode")
            # Serialize schema initialization across concurrently starting processes.
            connection.execute("BEGIN IMMEDIATE")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Database schema is newer than this Ferry version")
            if version == 0:
                for statement in _SCHEMA:
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise RuntimeError("Unsupported database schema version")
            connection.commit()
            return cls(connection, path, protector)
        except BaseException:
            connection.close()
            raise

    def close(self) -> None:
        self._db.close()
