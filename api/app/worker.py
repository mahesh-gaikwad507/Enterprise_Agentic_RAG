"""Turns uploaded documents into chunks. Runs without network access to the internet."""
import json
import logging
import os
import time
import uuid
from pathlib import Path

import psycopg

from app import parsing

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("worker")


def process_one(url: str, file_root: str) -> bool:
    """Claim and process one document. Returns False when there is nothing to do."""
    with psycopg.connect(url) as conn:
        row = conn.execute(
            "UPDATE documents SET status = 'PARSING' WHERE id = ("
            "SELECT id FROM documents WHERE status = 'UPLOADED' ORDER BY created_at "
            "FOR UPDATE SKIP LOCKED LIMIT 1) "
            "RETURNING id::text, tenant_id::text, media_type, allowed_roles").fetchone()
    if not row:
        return False
    document_id, tenant_id, media_type, roles = row
    try:
        data = (Path(file_root) / tenant_id / document_id).read_bytes()
        chunks = parsing.chunk(parsing.extract(media_type, data))
        with psycopg.connect(url) as conn:  # chunks and status commit together
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
            conn.cursor().executemany(
                "INSERT INTO chunks (id, tenant_id, document_id, ordinal, page, content, "
                "allowed_roles) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(uuid.uuid4(), tenant_id, document_id, n, page, text, roles)
                 for n, (page, text) in enumerate(chunks)])
            conn.execute("UPDATE documents SET status = 'CHUNKED' WHERE id = %s", (document_id,))
        result = {"status": "CHUNKED", "chunks": len(chunks)}
    except Exception as exc:  # type only: messages can contain document text
        with psycopg.connect(url) as conn:
            conn.execute("UPDATE documents SET status = 'PARSE_FAILED' WHERE id = %s", (document_id,))
        result = {"status": "PARSE_FAILED", "error": type(exc).__name__}
    log.info(json.dumps({"document_id": document_id} | result))
    return True


def main():
    url, file_root = os.environ["DATABASE_URL"], os.environ.get("FILE_ROOT", "/data/files")
    with psycopg.connect(url) as conn:  # single worker: requeue work cut off by a restart
        conn.execute("UPDATE documents SET status = 'UPLOADED' WHERE status = 'PARSING'")
    while True:
        if not process_one(url, file_root):
            time.sleep(2)


if __name__ == "__main__":
    main()
