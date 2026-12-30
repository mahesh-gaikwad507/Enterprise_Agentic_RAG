"""Run inside the worker container: checks OCR on an image-only PDF and the worker's limits."""
import io
import os
import sys

import psycopg
from PIL import Image, ImageDraw, ImageFont

from app import parsing

failed = False


def check(name, ok):
    global failed
    failed = failed or not ok
    print(("PASS " if ok else "FAIL ") + name)


image = Image.new("RGB", (1200, 300), "white")
ImageDraw.Draw(image).text((60, 100), "Annual leave is 24 days", fill="black",
                           font=ImageFont.load_default(size=60))
buffer = io.BytesIO()
image.save(buffer, "PDF", resolution=150)
pages = parsing.extract("application/pdf", buffer.getvalue())
check("OCR reads a scanned page", "24 days" in pages[0][1])

for name, sql in (("worker cannot read the audit log", "SELECT 1 FROM audit_events"),
                  ("worker cannot change document access",
                   "UPDATE documents SET allowed_roles = '{employee}'")):
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        try:
            conn.execute(sql)
            check(name, False)
        except psycopg.errors.InsufficientPrivilege:
            check(name, True)
        conn.rollback()
sys.exit(1 if failed else 0)
