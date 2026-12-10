"""Өгөгдлийн сан: Supabase (Postgres) эсвэл локал SQLite.

DATABASE_URL тохируулсан бол Supabase Postgres руу холбогдоно,
үгүй бол локал `setgel.db` SQLite файл ашиглана.
"""
import json
import os
import sqlite3
from datetime import datetime

from flask import g, has_app_context

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
IS_PG = bool(DATABASE_URL)
DB_PATH = os.environ.get("SETGEL_DB", os.path.join(os.path.dirname(__file__), "setgel.db"))

if IS_PG:
    import psycopg
    from psycopg.rows import dict_row

TABLES = [
    # --- Хэрэглэгчийн өгөгдөл ---
    ("moods", """created_at TEXT NOT NULL, mood INTEGER, energy INTEGER, anxiety INTEGER,
        sleep_hours REAL, emotions TEXT, note TEXT, score REAL, level TEXT"""),
    ("thoughts", """created_at TEXT NOT NULL, situation TEXT, thought TEXT, emotion TEXT,
        intensity INTEGER, balanced TEXT"""),
    ("test_results", """created_at TEXT NOT NULL, test_id TEXT, score INTEGER, max_score INTEGER,
        severity TEXT, answers TEXT"""),
    ("sleep_logs", """created_at TEXT NOT NULL, night TEXT, bedtime TEXT, waketime TEXT,
        latency INTEGER, awakenings INTEGER, quality INTEGER, hours REAL, efficiency REAL, notes TEXT"""),
    ("events", "created_at TEXT NOT NULL, kind TEXT, ref TEXT, xp INTEGER"),
    ("ai_reports", "created_at TEXT NOT NULL, kind TEXT, content TEXT"),
    # --- Контент (админ удирдана) ---
    ("tips", """section TEXT NOT NULL, audience TEXT DEFAULT '', title TEXT, body TEXT,
        sort INTEGER DEFAULT 0"""),
]

KEYED_TABLES = [
    ("exercises", "slug", """icon TEXT, title TEXT, category TEXT, minutes INTEGER, summary TEXT,
        steps TEXT, breath TEXT, tool TEXT, sort INTEGER DEFAULT 0, active INTEGER DEFAULT 1"""),
    ("tests", "slug", """icon TEXT, name TEXT, category TEXT, audience TEXT, minutes INTEGER,
        intro TEXT, options TEXT, questions TEXT, reverse_items TEXT, bands TEXT,
        multiplier INTEGER DEFAULT 1, crisis_item INTEGER, sort INTEGER DEFAULT 0,
        active INTEGER DEFAULT 1"""),
    ("levels", "key", """name TEXT, emoji TEXT, color TEXT, description TEXT, exercises TEXT,
        sort INTEGER DEFAULT 0"""),
    ("settings", "key", "value TEXT"),
]


def schema_sql(pg: bool = IS_PG) -> str:
    pk = "BIGSERIAL PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    out = []
    for name, cols in TABLES:
        out.append(f"CREATE TABLE IF NOT EXISTS {name} (id {pk}, {cols});")
    for name, key, cols in KEYED_TABLES:
        out.append(f"CREATE TABLE IF NOT EXISTS {name} ({key} TEXT PRIMARY KEY, {cols});")
    if pg:
        # Supabase-ийн нийтийн REST API (anon key)-аар хүснэгтэд хандахыг хаана.
        # Апп өөрөө postgres эрхээр холбогддог тул RLS түүнд нөлөөлөхгүй.
        for name, *_ in TABLES + KEYED_TABLES:
            out.append(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY;")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Холболт
# ---------------------------------------------------------------------------

def pg_params(url: str = DATABASE_URL) -> dict:
    """Postgres холболтын URL-ийг (хэрэглэгч, нууц үг, хост, порт, db) задлах.

    Нууц үгэнд @ : / ( ) зэрэг тэмдэгт байсан ч (URL-encode хийгээгүй) зөв ажиллана:
    хэрэглэгч/нууц үгийг хамгийн сүүлийн '@'-ээр, хэрэглэгчийг эхний ':'-ээр салгана.
    """
    from urllib.parse import unquote
    rest = url.split("://", 1)[1]
    creds, _, hostpart = rest.rpartition("@")
    user, _, password = creds.partition(":")
    hostport, _, dbname = hostpart.partition("/")
    dbname = dbname.split("?", 1)[0] or "postgres"
    host, _, port = hostport.partition(":")
    if "%" in password:
        password = unquote(password)
    return {"host": host, "port": int(port or 5432), "user": unquote(user),
            "password": password, "dbname": dbname}


def _connect():
    if IS_PG:
        # prepare_threshold=None: Supabase-ийн transaction pooler (6543 порт)-тэй нийцүүлэх
        return psycopg.connect(**pg_params(), autocommit=True, prepare_threshold=None,
                               row_factory=dict_row, connect_timeout=10, sslmode="require")
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


_pool = None


def _get_pool():
    """Postgres холболтыг дахин ашиглах pool (хүсэлт бүрт шинэ SSL холболт үүсгэхгүй)."""
    global _pool
    if _pool is None:
        from psycopg_pool import ConnectionPool
        _pool = ConnectionPool(
            kwargs={**pg_params(), "autocommit": True, "prepare_threshold": None,
                    "row_factory": dict_row, "connect_timeout": 10, "sslmode": "require"},
            min_size=1, max_size=int(os.environ.get("DB_POOL_MAX", 5)),
            max_idle=300, check=ConnectionPool.check_connection, open=True,
        )
        import atexit
        atexit.register(_pool.close)
    return _pool


def _conn():
    """Хүсэлт бүрт нэг холболт (Flask g), бусад үед шинэ холболт."""
    if has_app_context():
        if "db" not in g:
            g.db = _get_pool().getconn() if IS_PG else _connect()
        return g.db, False
    return _connect(), True


def close(_exc=None):
    c = g.pop("db", None) if has_app_context() else None
    if c is None:
        return
    if IS_PG:
        _get_pool().putconn(c)
    else:
        c.close()


def _sql(sql: str) -> str:
    return sql.replace("?", "%s") if IS_PG else sql


def query(sql: str, params=()) -> list[dict]:
    c, temp = _conn()
    try:
        cur = c.execute(_sql(sql), list(params))
        rows = cur.fetchall() if cur.description else []
        if not IS_PG:
            c.commit()
        return [dict(r) for r in rows]
    finally:
        if temp:
            c.close()


def one(sql: str, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def init():
    c = _connect()
    try:
        if IS_PG:
            c.execute(schema_sql(True))
        else:
            c.executescript(schema_sql(False))
            c.commit()
    finally:
        c.close()


# ---------------------------------------------------------------------------
# Туслах функцууд
# ---------------------------------------------------------------------------

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------------------
# SQL injection-ээс хамгаалах: хүснэгт, баганын нэрийг schema-тай тулгана.
# Утгууд үргэлж "?" параметрээр дамжина; f-string-д зөвхөн шалгагдсан нэр орно.
# ---------------------------------------------------------------------------

def _cols(spec: str) -> set:
    return {part.strip().split()[0] for part in spec.replace("\n", " ").split(",") if part.strip()}


COLUMNS = {name: {"id"} | _cols(cols) for name, cols in TABLES}
COLUMNS.update({name: {key} | _cols(cols) for name, key, cols in KEYED_TABLES})
KEYS = {name: "id" for name, _ in TABLES} | {name: key for name, key, _ in KEYED_TABLES}


def _t(table: str) -> str:
    if table not in COLUMNS:
        raise ValueError(f"Үл мэдэгдэх хүснэгт: {table!r}")
    return table


def _c(table: str, *cols: str) -> None:
    bad = [c for c in cols if c not in COLUMNS[_t(table)]]
    if bad:
        raise ValueError(f"{table}: үл мэдэгдэх багана {bad}")


def _w(where: str) -> str:
    """WHERE хэсэг кодонд бичигдсэн байх ёстой; утга нь заавал ? параметрээр."""
    if any(x in where for x in ("'", '"', ";", "--", "/*")):
        raise ValueError("WHERE хэсэгт утгыг шууд бичихгүй, ? параметр ашиглана уу.")
    return where


def insert(table: str, **fields):
    if table in {t for t, cols in TABLES if cols.startswith("created_at")}:
        fields.setdefault("created_at", now())
    _c(table, *fields)
    cols = ", ".join(fields)
    qs = ", ".join("?" for _ in fields)
    ret = KEYS[table]
    row = one(f"INSERT INTO {table} ({cols}) VALUES ({qs}) RETURNING {ret}", list(fields.values()))
    return row[ret] if row else None


def upsert(table: str, key_col: str, **fields):
    _c(table, key_col, *fields)
    cols = ", ".join(fields)
    qs = ", ".join("?" for _ in fields)
    sets = ", ".join(f"{k} = excluded.{k}" for k in fields if k != key_col)
    query(f"INSERT INTO {table} ({cols}) VALUES ({qs}) ON CONFLICT ({key_col}) DO UPDATE SET {sets}",
          list(fields.values()))


def update(table: str, key, key_col: str = "id", **fields):
    _c(table, key_col, *fields)
    sets = ", ".join(f"{k} = ?" for k in fields)
    query(f"UPDATE {table} SET {sets} WHERE {key_col} = ?", [*fields.values(), key])


def recent(table: str, limit: int = 30, where: str = "", params=()):
    return query(f"SELECT * FROM {_t(table)} {_w(where)} ORDER BY id DESC LIMIT ?", [*params, int(limit)])


def get(table: str, key, key_col: str = "id"):
    _c(table, key_col)
    return one(f"SELECT * FROM {table} WHERE {key_col} = ?", (key,))


def delete(table: str, key, key_col: str = "id"):
    _c(table, key_col)
    query(f"DELETE FROM {table} WHERE {key_col} = ?", (key,))


def count(table: str, where: str = "", params=()) -> int:
    return one(f"SELECT COUNT(*) AS n FROM {_t(table)} {_w(where)}", params)["n"]


def dumps(v):
    return json.dumps(v, ensure_ascii=False)


def loads(v, default=None):
    if v is None or v == "":
        return default
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except (TypeError, ValueError):
        return default
