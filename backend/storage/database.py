"""SQLite schema and typed repositories for the first persistent boundaries."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

from backend.credentials import WindowsCredentialProtector
from backend.storage.models import Models
from backend.storage.records import HarnessRecord, ProviderRecord
from backend.storage.requests import Requests

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS providers (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
        protocol TEXT NOT NULL, base_url TEXT NOT NULL, slug TEXT NOT NULL UNIQUE)""",
    """CREATE TABLE IF NOT EXISTS credentials (
        provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
        name TEXT NOT NULL, protection TEXT NOT NULL, ciphertext BLOB NOT NULL,
        PRIMARY KEY (provider_id, name))""",
    """CREATE TABLE IF NOT EXISTS models (
        route_id TEXT PRIMARY KEY,
        provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
        native_model_id TEXT NOT NULL, display_name TEXT NOT NULL,
        context_length INTEGER, input_modalities TEXT NOT NULL,
        reasoning_levels TEXT NOT NULL, visible INTEGER NOT NULL, priority INTEGER NOT NULL,
        protocol TEXT, max_input_tokens INTEGER, max_output_tokens INTEGER,
        supports_reasoning INTEGER, codex_context_window INTEGER, codex_max_context_window INTEGER)""",
    """CREATE TABLE IF NOT EXISTS model_sources (
        route_id TEXT PRIMARY KEY REFERENCES models(route_id) ON DELETE CASCADE,
        manual TEXT NOT NULL, discovered TEXT NOT NULL,
        static TEXT NOT NULL, listed INTEGER, models_dev TEXT NOT NULL DEFAULT '{}',
        codex TEXT NOT NULL DEFAULT '{}', openai TEXT NOT NULL DEFAULT '{}')""",
    """CREATE TABLE IF NOT EXISTS harness_records (
        id TEXT PRIMARY KEY, client TEXT NOT NULL, config_path TEXT NOT NULL,
        protected_snapshot BLOB NOT NULL, applied_at TEXT NOT NULL)""",
    # Historical observations survive deletion of a connection or its model catalog.
    """CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY, started_at TEXT NOT NULL, provider_id TEXT NOT NULL,
        model_id TEXT NOT NULL, status TEXT NOT NULL, duration_ms REAL NOT NULL,
        input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER,
        cached_input_tokens INTEGER, error_code TEXT)""",
    "CREATE INDEX IF NOT EXISTS requests_started_at ON requests(started_at DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS requests_provider_id_time ON requests(provider_id, started_at DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS requests_model_id_time ON requests(model_id, started_at DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS requests_status_time ON requests(status, started_at DESC, id DESC)",
)


class Providers:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def suggested_slug(self, kind: str) -> str:
        base = {"mimo": "xiaomi", "google-ai-studio": "google"}.get(kind, kind)
        reserved = {key for item in self.list() for key in (item.slug, item.id)}
        slug = base
        suffix = 2
        while slug in reserved:
            slug = f"{base}-{suffix}"
            suffix += 1
        return slug

    def save(self, record: ProviderRecord) -> ProviderRecord:
        endpoint = urlsplit(record.base_url)
        if endpoint.scheme not in {"http", "https"} or not endpoint.hostname:
            raise ValueError("Provider base URL must be an HTTP or HTTPS address")
        if endpoint.username is not None or endpoint.password is not None:
            raise ValueError("Provider base URL must not contain embedded credentials")
        with self._db:
            if (
                record.kind == "chatgpt"
                and self._db.execute(
                    "SELECT 1 FROM providers WHERE kind='chatgpt' AND id<>?", (record.id,)
                ).fetchone()
            ):
                raise ValueError("Ferry supports one ChatGPT subscription connection")
            if not record.slug:
                previous = self.get(record.id)
                record = replace(
                    record, slug=previous.slug if previous else self.suggested_slug(record.kind)
                )
            # Legacy routes use internal IDs as prefixes. Never let a new name shadow one.
            if self._db.execute(
                "SELECT 1 FROM providers WHERE id<>? AND (id=? OR slug IN (?, ?))",
                (record.id, record.slug, record.slug, record.id),
            ).fetchone():
                raise sqlite3.IntegrityError("Provider routing prefix already in use")
            self._db.execute(
                """INSERT INTO providers (id, name, kind, protocol, base_url, slug) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind,
                protocol=excluded.protocol, base_url=excluded.base_url, slug=excluded.slug""",
                (
                    record.id,
                    record.name,
                    record.kind,
                    record.protocol,
                    record.base_url,
                    record.slug,
                ),
            )
        return record

    def list(self) -> list[ProviderRecord]:
        return [
            ProviderRecord(*row) for row in self._db.execute("SELECT * FROM providers ORDER BY id")
        ]

    def get(self, provider_id: str) -> ProviderRecord | None:
        row = self._db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
        return None if row is None else ProviderRecord(*row)

    def delete(self, provider_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM providers WHERE id=?", (provider_id,))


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

    def has(self, provider_id: str, name: str) -> bool:
        """Inspect credential presence without loading or decrypting its payload."""
        return (
            self._db.execute(
                "SELECT 1 FROM credentials WHERE provider_id=? AND name=?", (provider_id, name)
            ).fetchone()
            is not None
        )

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
            connection.execute("BEGIN IMMEDIATE")
            for statement in _SCHEMA:
                connection.execute(statement)
            connection.commit()
            return cls(connection, path, protector)
        except BaseException:
            connection.close()
            raise

    def close(self) -> None:
        self._db.close()
