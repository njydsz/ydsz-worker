from __future__ import annotations

from ydsz.infra.db.pool import qmark_to_pyformat


def test_qmark_to_pyformat_replaces_placeholders():
    assert qmark_to_pyformat("SELECT * FROM t WHERE a = ? AND b = ?") == (
        "SELECT * FROM t WHERE a = %s AND b = %s"
    )


def test_qmark_to_pyformat_leaves_percent_alone():
    assert qmark_to_pyformat("SELECT %s") == "SELECT %s"


def test_pg_connection_proxy_executemany_uses_cursor() -> None:

    from ydsz.infra.db.pool import _PgConnectionProxy

    calls = []

    class Cursor:
        def executemany(self, sql, seq):
            calls.append(("executemany", sql, seq))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    class Conn:
        def cursor(self):
            return Cursor()

    proxy = _PgConnectionProxy(Conn())
    proxy.executemany("INSERT INTO t VALUES (?, ?)", [(1, 2), (3, 4)])
    assert calls == [
        ("executemany", "INSERT INTO t VALUES (%s, %s)", [(1, 2), (3, 4)])
    ]
