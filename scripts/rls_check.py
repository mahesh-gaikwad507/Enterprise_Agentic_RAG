"""Row-level security checks against the real database, as the application role.
Every check is rolled back."""
import os
import sys
import uuid

import psycopg

ACME = "11111111-1111-4111-8111-111111111111"
GLOBEX = "22222222-2222-4222-8222-222222222222"
INSERT = ("INSERT INTO audit_events (tenant_id, actor_id, action, request_id) "
          "VALUES (%s, 'rls-check', 'test', %s)")
failed = False


def run(name, tenant, statements, expect):
    """expect is the last statement's first value, or an exception class."""
    global failed
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        try:
            if tenant:
                conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant,))
            for sql, params in statements:
                cursor = conn.execute(sql, params)
            got = cursor.fetchone()[0] if cursor.description else None
            ok = got == expect
        except psycopg.Error as exc:
            ok = isinstance(expect, type) and isinstance(exc, expect)
        conn.rollback()
    failed = failed or not ok
    print(("PASS " if ok else "FAIL ") + name)


denied = psycopg.errors.InsufficientPrivilege
switch = ("SELECT set_config('app.tenant_id', %s, true)", (GLOBEX,))
mine = (INSERT, (ACME, uuid.uuid4()))
count = ("SELECT count(*) FROM audit_events WHERE actor_id = 'rls-check'", None)

run("own rows are visible", ACME, [mine, count], 1)
run("other tenant cannot see them", ACME, [mine, switch, count], 0)
run("no tenant context sees no tenants", None, [("SELECT count(*) FROM tenants", None)], 0)
run("cannot write for another tenant", ACME, [(INSERT, (GLOBEX, uuid.uuid4()))], denied)
run("audit cannot be updated", ACME, [("UPDATE audit_events SET action = 'x'", None)], denied)
run("audit cannot be deleted", ACME, [("DELETE FROM audit_events", None)], denied)
run("app role cannot bypass RLS", None,
    [("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user", None)], False)
sys.exit(1 if failed else 0)
