import os
import sys
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

load_dotenv(os.path.join(BASE_DIR, ".env"))

from db import create_connection  # noqa: E402


def column_exists(cur, db_name, table_name, column_name):
    cur.execute(
        """
        SELECT 1
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
        LIMIT 1
        """,
        (db_name, table_name, column_name),
    )
    return cur.fetchone() is not None


def index_exists(cur, db_name, table_name, index_name):
    cur.execute(
        """
        SELECT 1
        FROM INFORMATION_SCHEMA.STATISTICS
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s
        LIMIT 1
        """,
        (db_name, table_name, index_name),
    )
    return cur.fetchone() is not None


def run_migration():
    db_name = os.getenv("TIDB_DATABASE", "notesharing").strip() or "notesharing"
    conn = create_connection(database=db_name, autocommit=False)
    try:
        with conn.cursor() as cur:
            # 1. Alter users table
            user_cols = [
                ("archived_uploads", "ADD COLUMN archived_uploads INT NOT NULL DEFAULT 0"),
                ("archived_downloads", "ADD COLUMN archived_downloads INT NOT NULL DEFAULT 0"),
            ]
            for col, ddl in user_cols:
                if not column_exists(cur, db_name, "users", col):
                    print(f"Adding users.{col}...")
                    cur.execute(f"ALTER TABLE users {ddl}")

            # 2. Alter notes table
            note_cols = [
                ("semester", "ADD COLUMN semester VARCHAR(20) NOT NULL DEFAULT '' AFTER year"),
                ("regulation", "ADD COLUMN regulation VARCHAR(16) NOT NULL DEFAULT '' AFTER semester"),
                ("expires_at", "ADD COLUMN expires_at DATETIME NULL AFTER upload_date"),
            ]
            for col, ddl in note_cols:
                if not column_exists(cur, db_name, "notes", col):
                    print(f"Adding notes.{col}...")
                    cur.execute(f"ALTER TABLE notes {ddl}")

            note_indexes = [
                ("idx_notes_filters", "ADD INDEX idx_notes_filters (department, year, semester, regulation)"),
                ("idx_notes_expires", "ADD INDEX idx_notes_expires (expires_at)"),
            ]
            for idx_name, ddl in note_indexes:
                if not index_exists(cur, db_name, "notes", idx_name):
                    print(f"Adding index {idx_name} on notes...")
                    cur.execute(f"ALTER TABLE notes {ddl}")

            # 3. Backfill existing notes to Sem 5, 3rd Year (where blank), Reg 2024, expires 2029-12-31
            cur.execute("UPDATE notes SET year = '3rd Year' WHERE year = '' OR year IS NULL")
            cur.execute("UPDATE notes SET semester = 'Sem 5' WHERE semester = '' OR semester IS NULL")
            cur.execute("UPDATE notes SET regulation = '2024' WHERE regulation = '' OR regulation IS NULL")
            cur.execute(
                "UPDATE notes SET expires_at = '2029-12-31 23:59:59' WHERE expires_at IS NULL"
            )
        conn.commit()

        # Ensure NOT NULL default on expires_at cleanly
        with conn.cursor() as cur:
            cur.execute(
                "ALTER TABLE notes MODIFY COLUMN expires_at DATETIME NOT NULL DEFAULT '2099-12-31 23:59:59'"
            )
        conn.commit()

        # Verify
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, title, year, semester, regulation, expires_at FROM notes ORDER BY upload_date ASC"
            )
            rows = cur.fetchall()
            print(f"\nVerified {len(rows)} notes in TiDB:")
            for r in rows:
                print(
                    f"  {r['id']} | {r['title']} | {r['year']} | {r['semester']} | Reg {r['regulation']} | expires {r['expires_at']}"
                )
    finally:
        conn.close()


if __name__ == "__main__":
    run_migration()
