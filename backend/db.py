import os
import secrets
import certifi
import pymysql
from pymysql.cursors import DictCursor
from flask import g

CHUNK_SIZE = 256 * 1024  # 256 KiB per chunk (matches GridFS, fast over WAN & safe under TiDB's 6 MiB limit)


def new_id():
    """Generate a 24-character lowercase hex ID compatible with existing ObjectId strings."""
    return secrets.token_hex(12)


def get_tidb_config(database=None):
    host = os.getenv("TIDB_HOST", "").strip()
    port = int(os.getenv("TIDB_PORT", "4000"))
    user = os.getenv("TIDB_USER", "").strip()
    password = os.getenv("TIDB_PASSWORD", "")
    db_name = database if database is not None else os.getenv("TIDB_DATABASE", "notesharing").strip()
    ca_path = os.getenv("TIDB_SSL_CA", "").strip() or certifi.where()

    if not host or not user or not password:
        raise RuntimeError(
            "Missing TiDB configuration. Please set TIDB_HOST, TIDB_USER, TIDB_PASSWORD, and TIDB_DATABASE."
        )

    config = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 20,
        "read_timeout": 180,
        "write_timeout": 180,
        "ssl_ca": ca_path,
        "ssl_verify_cert": True,
        "ssl_verify_identity": True,
    }
    if db_name:
        config["database"] = db_name
    return config


def create_connection(database=None, autocommit=False):
    config = get_tidb_config(database=database)
    config["autocommit"] = autocommit
    return pymysql.connect(**config)


def get_db():
    """Get or create a request-scoped TiDB connection."""
    conn = g.get("tidb_conn")
    if conn is None or not conn.open:
        conn = create_connection()
        g.tidb_conn = conn
    else:
        try:
            conn.ping(reconnect=False)
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            conn = create_connection()
            g.tidb_conn = conn
    return conn


def close_db(exception=None):
    """Close the request-scoped TiDB connection at teardown."""
    conn = g.pop("tidb_conn", None)
    if conn is not None and conn.open:
        conn.close()


def init_schema(schema_path=None):
    """Ensure the target database and all schema tables exist."""
    if schema_path is None:
        schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")

    db_name = os.getenv("TIDB_DATABASE", "notesharing").strip() or "notesharing"

    # First connect without selecting database so we can create it if needed
    bootstrap_conn = create_connection(database="", autocommit=True)
    try:
        with bootstrap_conn.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    finally:
        bootstrap_conn.close()

    with open(schema_path, "r", encoding="utf-8") as f:
        sql_text = f.read()

    statements = [stmt.strip() for stmt in sql_text.split(";") if stmt.strip()]
    conn = create_connection(database=db_name, autocommit=True)
    try:
        with conn.cursor() as cursor:
            for stmt in statements:
                cursor.execute(stmt)
    finally:
        conn.close()
