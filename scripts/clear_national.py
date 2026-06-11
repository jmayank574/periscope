from src.main import build_engine
from sqlalchemy import text

engine = build_engine()
with engine.connect() as conn:
    result = conn.execute(text("SELECT id, name FROM agency WHERE selector = 'STATE:NATIONAL TOTAL'"))
    row = result.fetchone()
    if row:
        aid = row[0]
        conn.execute(text("DELETE FROM risk_flag WHERE period_id IN (SELECT id FROM period WHERE agency_id = :aid)"), {"aid": aid})
        conn.execute(text("DELETE FROM period WHERE agency_id = :aid"), {"aid": aid})
        conn.execute(text("DELETE FROM case_mix_group WHERE agency_id = :aid"), {"aid": aid})
        conn.execute(text("DELETE FROM agency WHERE id = :aid"), {"aid": aid})
        conn.commit()
        print(f"Removed: {row[1]}")
    else:
        print("Not found")
