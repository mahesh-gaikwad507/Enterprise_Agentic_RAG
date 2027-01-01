"""Turns uploaded documents into chunks. Runs without network access to the internet."""
import json
import logging
import os
import time
import uuid
from pathlib import Path

import httpx
import psycopg

from app import parsing, vectors

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("worker")
MAX_ATTEMPTS = 3


def process_one(url: str, file_root: str) -> bool:
    """Claim and process one document. Returns False when there is nothing to do."""
    with psycopg.connect(url) as conn:
        row = conn.execute(
            "UPDATE documents SET status = 'PARSING', attempts = attempts + 1 WHERE id = ("
            "SELECT id FROM documents WHERE status = 'UPLOADED' ORDER BY created_at "
            "FOR UPDATE SKIP LOCKED LIMIT 1) "
            "RETURNING id::text, tenant_id::text, media_type, allowed_roles, attempts, replaces_id::text").fetchone()
    if not row:
        return False
    document_id, tenant_id, media_type, roles, attempts, replaces_id = row

    def set_status(status):
        with psycopg.connect(url) as conn:
            conn.execute("UPDATE documents SET status = %s WHERE id = %s", (status, document_id))

    stage = "PARSE_FAILED"
    try:
        data = (Path(file_root) / tenant_id / document_id).read_bytes()
        chunks = parsing.chunk(parsing.extract(media_type, data))
        ids = [str(uuid.uuid4()) for _ in chunks]
        stage = "INDEX_FAILED"
        with psycopg.connect(url) as conn:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
            conn.cursor().executemany(
                "INSERT INTO chunks (id, tenant_id, document_id, ordinal, page, content, "
                "allowed_roles) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(ids[n], tenant_id, document_id, n, page, text, roles)
                 for n, (page, text) in enumerate(chunks)])
        embeddings = vectors.embed_passages([text for _, text in chunks])
        vectors.replace_document(document_id, [
            {"id": i, "vector": v,
             "payload": {"tenant_id": tenant_id, "document_id": document_id, "allowed_roles": roles}}
            for i, v in zip(ids, embeddings)])
        with psycopg.connect(url) as conn:  # the switch to a new version is one transaction
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            conn.execute("UPDATE documents SET status = 'READY', embedding_model = %s WHERE id = %s",
                         (vectors.MODEL, document_id))
            if replaces_id:
                conn.execute("UPDATE documents SET status = 'DELETED' WHERE id = %s", (replaces_id,))
                conn.execute("DELETE FROM chunks WHERE document_id = %s", (replaces_id,))
        result = {"status": "READY", "chunks": len(chunks)}
        if replaces_id:  # search already ignores the old version; this only tidies up
            try:
                vectors.replace_document(replaces_id, [])
            except Exception as exc:
                result["cleanup_error"] = type(exc).__name__
    except httpx.TransportError as exc:  # Qdrant not reachable: try again later
        status = "UPLOADED" if attempts < MAX_ATTEMPTS else "INDEX_FAILED"
        set_status(status)
        result = {"status": status, "attempt": attempts, "error": type(exc).__name__}
        time.sleep(10)
    except Exception as exc:  # type only: messages can contain document text
        set_status(stage)
        result = {"status": stage, "error": type(exc).__name__}
    log.info(json.dumps({"document_id": document_id} | result))
    return True


def main():
    url, file_root = os.environ["DATABASE_URL"], os.environ.get("FILE_ROOT", "/data/files")
    vectors.ensure_collection()  # exits and restarts if Qdrant is not up yet
    with psycopg.connect(url) as conn:  # single worker: requeue work cut off by a restart
        # A document that keeps crashing the worker is not retried for ever.
        conn.execute("UPDATE documents SET status = CASE WHEN attempts < %s THEN 'UPLOADED' "
                     "ELSE 'PARSE_FAILED' END WHERE status = 'PARSING'", (MAX_ATTEMPTS,))
    while True:
        if not process_one(url, file_root):
            time.sleep(2)


if __name__ == "__main__":
    main()
