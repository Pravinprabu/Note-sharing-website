import argparse
import hashlib
import os
import sys
import time
from datetime import datetime
from dotenv import load_dotenv
from pymongo import MongoClient
import gridfs
from pymysql.err import OperationalError

# Ensure backend directory is on import path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

load_dotenv(os.path.join(BASE_DIR, ".env"))

from db import CHUNK_SIZE, create_connection, init_schema  # noqa: E402


def get_mongo_db():
    mongo_uri = os.getenv("MONGO_URI", "").strip()
    if not mongo_uri:
        raise RuntimeError("MONGO_URI is required in environment / .env to migrate from MongoDB.")
    client = MongoClient(mongo_uri)
    return client, client.get_database("notesharing")


def normalize_dt(val):
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    return datetime.utcnow()


def migrate_all():
    print("1. Initializing TiDB database and schema...")
    init_schema(os.path.join(BASE_DIR, "schema.sql"))

    mongo_client, mdb = get_mongo_db()
    m_users = mdb["users"]
    m_notes = mdb["notes"]
    m_resets = mdb["password_resets"]
    m_feedbacks = mdb["feedbacks"]
    m_fs = gridfs.GridFS(mdb)

    tidb = create_connection(autocommit=False)
    try:
        # 1. Users & Follows
        users = list(m_users.find({}))
        print(f"2. Migrating {len(users)} users...")
        follow_pairs = set()
        saved_pairs = set()

        with tidb.cursor() as cur:
            for u in users:
                uid = str(u["_id"])
                pwd = u.get("password", b"")
                if isinstance(pwd, str):
                    pwd = pwd.encode("utf-8")
                else:
                    pwd = bytes(pwd)

                cur.execute(
                    """
                    INSERT INTO users (id, name, email, department, password_hash, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      name = VALUES(name),
                      email = VALUES(email),
                      department = VALUES(department),
                      password_hash = VALUES(password_hash)
                    """,
                    (
                        uid,
                        u.get("name", ""),
                        u.get("email", "").strip(),
                        u.get("department", ""),
                        pwd,
                        normalize_dt(u.get("created_at")),
                    ),
                )

                for target_id in u.get("following", []) or []:
                    if target_id:
                        follow_pairs.add((uid, str(target_id)))
                for follower_id in u.get("followers", []) or []:
                    if follower_id:
                        follow_pairs.add((str(follower_id), uid))
                for nid in u.get("saved_notes", []) or []:
                    if nid:
                        saved_pairs.add((uid, str(nid)))
        tidb.commit()

        print(f"3. Migrating {len(follow_pairs)} follow relationships...")
        with tidb.cursor() as cur:
            for follower_id, following_id in follow_pairs:
                cur.execute(
                    """
                    INSERT IGNORE INTO user_follows (follower_id, following_id)
                    VALUES (%s, %s)
                    """,
                    (follower_id, following_id),
                )
        tidb.commit()

        # 2. GridFS Files -> files + file_chunks (256 KiB chunks with retry & resume)
        grid_files = list(mdb["fs.files"].find({}))
        print(f"4. Migrating {len(grid_files)} GridFS files ({CHUNK_SIZE // 1024} KiB chunks)...")
        for idx, gf in enumerate(grid_files, start=1):
            fid = str(gf["_id"])
            raw_bytes = m_fs.get(gf["_id"]).read()
            total_len = len(raw_bytes)
            file_sha = hashlib.sha256(raw_bytes).hexdigest()

            # Skip already-verified files cleanly on re-run
            with tidb.cursor() as cur:
                cur.execute("SELECT length, sha256 FROM files WHERE id = %s LIMIT 1", (fid,))
                existing = cur.fetchone()
            if existing and int(existing["length"]) == total_len and existing["sha256"] == file_sha:
                print(f"   [{idx}/{len(grid_files)}] {gf.get('filename')} ({total_len} bytes) [already migrated]")
                continue

            chunk_index = 0
            offset = 0
            while offset < total_len or (total_len == 0 and chunk_index == 0):
                chunk = raw_bytes[offset : offset + CHUNK_SIZE]
                for attempt in range(1, 4):
                    try:
                        try:
                            if not tidb.open:
                                tidb = create_connection(autocommit=False)
                            else:
                                tidb.ping(reconnect=False)
                        except Exception:
                            tidb = create_connection(autocommit=False)
                        with tidb.cursor() as cur:
                            cur.execute(
                                """
                                INSERT INTO file_chunks (file_id, chunk_index, data)
                                VALUES (%s, %s, %s)
                                ON DUPLICATE KEY UPDATE data = VALUES(data)
                                """,
                                (fid, chunk_index, chunk),
                            )
                        tidb.commit()
                        break
                    except OperationalError as op_err:
                        print(f"      Retry {attempt}/3 on chunk {chunk_index} of {gf.get('filename')}: {op_err}")
                        try:
                            tidb.close()
                        except Exception:
                            pass
                        if attempt == 3:
                            raise
                        time.sleep(2 * attempt)
                        tidb = create_connection(autocommit=False)

                chunk_index += 1
                offset += CHUNK_SIZE
                if total_len == 0:
                    break

            # Remove any stale extra chunks if re-migrating a shorter version
            with tidb.cursor() as cur:
                cur.execute(
                    "DELETE FROM file_chunks WHERE file_id = %s AND chunk_index >= %s",
                    (fid, chunk_index),
                )
                cur.execute(
                    """
                    INSERT INTO files (id, filename, content_type, length, chunk_size, sha256, upload_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      filename = VALUES(filename),
                      content_type = VALUES(content_type),
                      length = VALUES(length),
                      chunk_size = VALUES(chunk_size),
                      sha256 = VALUES(sha256),
                      upload_date = VALUES(upload_date)
                    """,
                    (
                        fid,
                        gf.get("filename") or f"{fid}.bin",
                        gf.get("contentType") or "application/octet-stream",
                        total_len,
                        CHUNK_SIZE,
                        file_sha,
                        normalize_dt(gf.get("uploadDate")),
                    ),
                )
            tidb.commit()
            print(f"   [{idx}/{len(grid_files)}] {gf.get('filename')} ({total_len} bytes, {chunk_index} chunks)")

        # 3. Notes & Note Ratings
        notes = list(m_notes.find({}))
        print(f"5. Migrating {len(notes)} notes & their ratings...")
        with tidb.cursor() as cur:
            for n in notes:
                nid = str(n["_id"])
                ratings = n.get("ratings", []) or []
                rating_count = len(ratings)
                avg_rating = round(float(n.get("average_rating", 0) or 0), 1)

                cur.execute(
                    """
                    INSERT INTO notes (
                      id, title, department, subject, year, filename, original_filename,
                      file_id, uploader_id, uploader_name, upload_date,
                      downloads, average_rating, rating_count
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      title = VALUES(title),
                      department = VALUES(department),
                      subject = VALUES(subject),
                      year = VALUES(year),
                      filename = VALUES(filename),
                      original_filename = VALUES(original_filename),
                      file_id = VALUES(file_id),
                      uploader_id = VALUES(uploader_id),
                      uploader_name = VALUES(uploader_name),
                      upload_date = VALUES(upload_date),
                      downloads = VALUES(downloads),
                      average_rating = VALUES(average_rating),
                      rating_count = VALUES(rating_count)
                    """,
                    (
                        nid,
                        n.get("title", "Untitled Document"),
                        n.get("department", ""),
                        n.get("subject", ""),
                        n.get("year", ""),
                        n.get("filename", ""),
                        n.get("original_filename", ""),
                        str(n.get("file_id", "")),
                        str(n.get("uploader_id", "")),
                        n.get("uploader_name", "Anonymous"),
                        normalize_dt(n.get("upload_date")),
                        int(n.get("downloads", 0) or 0),
                        avg_rating,
                        rating_count,
                    ),
                )

                for r in ratings:
                    ruid = str(r.get("user_id", ""))
                    if not ruid:
                        continue
                    cur.execute(
                        """
                        INSERT INTO note_ratings (note_id, user_id, rating, created_at)
                        VALUES (%s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                          rating = VALUES(rating),
                          created_at = VALUES(created_at)
                        """,
                        (
                            nid,
                            ruid,
                            int(r.get("rating", 0)),
                            normalize_dt(r.get("created_at")),
                        ),
                    )
        tidb.commit()

        # 4. Saved Notes
        print(f"6. Migrating {len(saved_pairs)} saved note bookmarks...")
        with tidb.cursor() as cur:
            for uid, nid in saved_pairs:
                cur.execute(
                    """
                    INSERT IGNORE INTO saved_notes (user_id, note_id)
                    VALUES (%s, %s)
                    """,
                    (uid, nid),
                )
        tidb.commit()

        # 5. Password Resets
        resets = list(m_resets.find({}))
        print(f"7. Migrating {len(resets)} password reset records...")
        with tidb.cursor() as cur:
            for pr in resets:
                email = (pr.get("email") or "").strip().lower()
                if not email:
                    continue
                cur.execute(
                    """
                    INSERT INTO password_resets (email, otp, expires_at)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      otp = VALUES(otp),
                      expires_at = VALUES(expires_at)
                    """,
                    (
                        email,
                        str(pr.get("otp", "")),
                        normalize_dt(pr.get("expires_at")),
                    ),
                )
        tidb.commit()

        # 6. Feedbacks
        feedbacks = list(m_feedbacks.find({}))
        print(f"8. Migrating {len(feedbacks)} feedbacks...")
        with tidb.cursor() as cur:
            for fb in feedbacks:
                cur.execute(
                    """
                    INSERT INTO feedbacks (id, name, email, category, message, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      name = VALUES(name),
                      email = VALUES(email),
                      category = VALUES(category),
                      message = VALUES(message),
                      created_at = VALUES(created_at)
                    """,
                    (
                        str(fb["_id"]),
                        fb.get("name", "Anonymous Student"),
                        fb.get("email", "Not provided"),
                        fb.get("category", "General Feedback"),
                        fb.get("message", ""),
                        normalize_dt(fb.get("created_at")),
                    ),
                )
        tidb.commit()
        print("Migration completed!")
    finally:
        tidb.close()
        mongo_client.close()


def verify_all():
    print("\n--- Verifying MongoDB vs TiDB Data Integrity ---")
    mongo_client, mdb = get_mongo_db()
    m_fs = gridfs.GridFS(mdb)
    tidb = create_connection(autocommit=True)
    failures = []

    try:
        users = list(mdb["users"].find({}))
        notes = list(mdb["notes"].find({}))
        grid_files = list(mdb["fs.files"].find({}))
        feedbacks = list(mdb["feedbacks"].find({}))

        mongo_follow_pairs = set()
        mongo_saved_pairs = set()
        for u in users:
            uid = str(u["_id"])
            for tid in u.get("following", []) or []:
                if tid:
                    mongo_follow_pairs.add((uid, str(tid)))
            for fid in u.get("followers", []) or []:
                if fid:
                    mongo_follow_pairs.add((str(fid), uid))
            for nid in u.get("saved_notes", []) or []:
                if nid:
                    mongo_saved_pairs.add((uid, str(nid)))

        mongo_ratings = set()
        mongo_downloads_sum = 0
        for n in notes:
            nid = str(n["_id"])
            mongo_downloads_sum += int(n.get("downloads", 0) or 0)
            for r in n.get("ratings", []) or []:
                if r.get("user_id"):
                    mongo_ratings.add((nid, str(r["user_id"]), int(r.get("rating", 0))))

        with tidb.cursor() as cur:
            def scalar(sql):
                cur.execute(sql)
                row = cur.fetchone()
                return list(row.values())[0]

            checks = [
                ("users", len(users), scalar("SELECT COUNT(*) FROM users")),
                ("user_follows", len(mongo_follow_pairs), scalar("SELECT COUNT(*) FROM user_follows")),
                ("files", len(grid_files), scalar("SELECT COUNT(*) FROM files")),
                ("notes", len(notes), scalar("SELECT COUNT(*) FROM notes")),
                ("saved_notes", len(mongo_saved_pairs), scalar("SELECT COUNT(*) FROM saved_notes")),
                ("note_ratings", len(mongo_ratings), scalar("SELECT COUNT(*) FROM note_ratings")),
                ("feedbacks", len(feedbacks), scalar("SELECT COUNT(*) FROM feedbacks")),
                ("total_downloads", mongo_downloads_sum, int(scalar("SELECT COALESCE(SUM(downloads), 0) FROM notes"))),
            ]

            for label, m_val, t_val in checks:
                status = "OK" if m_val == t_val else "MISMATCH"
                print(f"  {label:16s}: Mongo={m_val} | TiDB={t_val} [{status}]")
                if m_val != t_val:
                    failures.append(f"{label}: Mongo={m_val}, TiDB={t_val}")

            # Verify every single GridFS binary byte-for-byte via SHA-256
            print(f"  Verifying SHA-256 checksums for all {len(grid_files)} files...")
            for gf in grid_files:
                fid = str(gf["_id"])
                m_bytes = m_fs.get(gf["_id"]).read()
                m_sha = hashlib.sha256(m_bytes).hexdigest()

                cur.execute("SELECT length, sha256 FROM files WHERE id = %s", (fid,))
                f_row = cur.fetchone()
                if not f_row:
                    failures.append(f"Missing file header in TiDB: {fid}")
                    continue

                cur.execute(
                    "SELECT data FROM file_chunks WHERE file_id = %s ORDER BY chunk_index ASC",
                    (fid,),
                )
                chunks = cur.fetchall()
                t_bytes = b"".join(bytes(c["data"]) for c in chunks)
                t_sha = hashlib.sha256(t_bytes).hexdigest()

                if len(m_bytes) != len(t_bytes) or m_sha != t_sha or t_sha != f_row["sha256"]:
                    failures.append(
                        f"Checksum mismatch for {fid} ({gf.get('filename')}): "
                        f"Mongo=({len(m_bytes)}B, {m_sha[:12]}) vs TiDB=({len(t_bytes)}B, {t_sha[:12]})"
                    )
            print(f"  File binary verification complete ({len(grid_files)} checked).")

        if failures:
            print("\nVERIFICATION FAILED:")
            for err in failures:
                print(f"  - {err}")
            return False

        print("\nALL MIGRATION CHECKS PASSED 100% (ZERO DATA LOSS)!")
        return True
    finally:
        tidb.close()
        mongo_client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate RMKEC Note Share data from MongoDB Atlas to TiDB.")
    parser.add_argument("--verify-only", action="store_true", help="Only run integrity verification without migrating.")
    args = parser.parse_args()

    if not args.verify_only:
        migrate_all()
    ok = verify_all()
    sys.exit(0 if ok else 1)
