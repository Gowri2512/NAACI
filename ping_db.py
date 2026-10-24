import time
from sqlalchemy import text
from database.events_db import engine


def ms(start):
    return (time.perf_counter() - start) * 1000


start = time.perf_counter()
conn = engine.connect()
print(f"first connect (TLS + login): {ms(start):.0f} ms")
conn.close()

for i in range(5):
    start = time.perf_counter()
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    print(f"checkout (with pre-ping) + SELECT 1: {ms(start):.0f} ms")

with engine.connect() as c:
    for i in range(5):
        start = time.perf_counter()
        c.execute(text("SELECT 1"))
        print(f"SELECT 1 on a warm connection: {ms(start):.0f} ms")