"""Request observation queries; SQL aggregates only values actually reported upstream."""

import sqlite3
from datetime import UTC, datetime

from .records import RequestPage, RequestRecord, RequestSummary


def utc_timestamp(value: str) -> str:
    """Canonical lexical ordering without SQLite's millisecond date rounding."""
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError
        return instant.astimezone(UTC).isoformat(timespec="microseconds")
    except ValueError, OverflowError:
        raise ValueError("Request timestamps must be ISO 8601 dates with a timezone") from None


def _where(
    provider_id: str | None,
    model_id: str | None,
    status: str | None,
    start: str | None,
    end: str | None,
) -> tuple[str, list[str]]:
    clauses: list[str] = []
    parameters: list[str] = []
    for column, value in (("provider_id", provider_id), ("model_id", model_id), ("status", status)):
        if value is not None:
            clauses.append(f"{column}=?")
            parameters.append(value)
    lower = utc_timestamp(start) if start is not None else None
    upper = utc_timestamp(end) if end is not None else None
    if lower is not None and upper is not None and lower >= upper:
        raise ValueError("Request time range must have start before end")
    if lower is not None:
        clauses.append("started_at>=?")
        parameters.append(lower)
    if upper is not None:
        clauses.append("started_at<?")
        parameters.append(upper)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), parameters


class Requests:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def add(self, record: RequestRecord) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record.id,
                    utc_timestamp(record.started_at),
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

    def query(
        self,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
        status: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> RequestPage:
        if limit < 1 or offset < 0:
            raise ValueError("Limit must be positive and offset must be nonnegative")
        where, parameters = _where(provider_id, model_id, status, start, end)
        total = self._db.execute("SELECT COUNT(*) FROM requests" + where, parameters).fetchone()[0]
        items = [
            RequestRecord(*row)
            for row in self._db.execute(
                "SELECT * FROM requests"
                + where
                + " ORDER BY started_at DESC, id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            )
        ]
        return RequestPage(items, total, limit, offset)

    def recent(self, limit: int = 100) -> list[RequestRecord]:
        return self.query(limit=limit).items

    def trend(
        self,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
        status: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> list[tuple[datetime, int]]:
        """Count requests in adjacent half-open intervals using the timestamp indexes."""
        if start is None:
            where, parameters = _where(provider_id, model_id, status, None, end)
            start = self._db.execute(
                "SELECT MIN(started_at) FROM requests" + where, parameters
            ).fetchone()[0]
            if start is None:
                return []
        lower = datetime.fromisoformat(utc_timestamp(start))
        upper = datetime.fromisoformat(utc_timestamp(end)) if end else datetime.now(UTC)
        if lower >= upper:
            return []
        size = 48
        bounds = [lower + (upper - lower) * (i / size) for i in range(size + 1)]
        # Express bucket boundaries in the same canonical form used by list and summary.
        edges = [t.isoformat(timespec="microseconds") for t in bounds]
        filters, values = _where(provider_id, model_id, status, None, None)
        query = (
            "WITH buckets(i, lo, hi) AS (VALUES " + ",".join("(?,?,?)" for _ in range(size)) + ") "
            "SELECT i, (SELECT COUNT(*) FROM requests"
            + filters
            + (" AND " if filters else " WHERE ")
            + "started_at>=lo AND started_at<hi) FROM buckets ORDER BY i"
        )
        params = [v for i in range(size) for v in (i, edges[i], edges[i + 1])]
        return [(bounds[i], count) for i, count in self._db.execute(query, (*params, *values))]

    def aggregate(
        self,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
        status: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> RequestSummary:
        where, parameters = _where(provider_id, model_id, status, start, end)
        row = self._db.execute(
            "SELECT COUNT(*), COUNT(CASE WHEN status='error' THEN 1 END), "
            "SUM(input_tokens), SUM(output_tokens), SUM(reasoning_tokens), SUM(cached_input_tokens) "
            "FROM requests" + where,
            parameters,
        ).fetchone()
        counts = {
            status: count
            for status, count in self._db.execute(
                "SELECT status, COUNT(*) FROM requests"
                + where
                + " GROUP BY status ORDER BY status",
                parameters,
            )
        }
        return RequestSummary(row[0], row[1], counts, row[2], row[3], row[4], row[5])
