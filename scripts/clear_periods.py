"""Delete all periods and risk_flags, keeping agencies and CMGs intact."""
from sqlalchemy import create_engine, text
from src.config import settings

engine = create_engine(settings.db_url, future=True)
with engine.connect() as conn:
    conn.execute(text("DELETE FROM risk_flag"))
    conn.execute(text("DELETE FROM period"))
    conn.commit()
    r = conn.execute(text("SELECT COUNT(*) FROM period")).scalar()
    print(f"Periods remaining: {r}")
    print("All periods and flags cleared.")
