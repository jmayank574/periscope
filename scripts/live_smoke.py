"""
Live smoke test — hits the real Anthropic API and the real Postgres DB.
No mocking. Run from the repo root:

    python scripts/live_smoke.py

Pre-flight:
  1. ANTHROPIC_API_KEY set in .env
  2. Docker Postgres running   (docker-compose up -d)
  3. DB populated              (python -m src.main   if periods == 0)

The script exercises the exact three-call loop from the demo pitch:
  a. POST /intake/parse   — ugly fax transcript -> structured JSON
  b. GET  /periods/at-risk — top period by dollars at risk
  c. POST /periods/{id}/draft-action — Claude drafts corrective outreach
"""
import json
import sys
import time

from fastapi.testclient import TestClient

# Check API key before importing the app (which touches settings)
from src.config import settings

if not settings.anthropic_api_key:
    sys.exit(
        "\n[STOP] ANTHROPIC_API_KEY is not set.\n"
        "Add it to .env:\n\n"
        "  ANTHROPIC_API_KEY=sk-ant-...\n\n"
        "Then rerun this script.\n"
    )

from src.api.app import app  # noqa: E402  (import after key check)

# ─── helpers ──────────────────────────────────────────────────────────────────

SEP  = "=" * 70
SSEP = "-" * 70


def call(label: str, method, url: str, **kw):
    print(f"\n{SEP}")
    print(f"  {method.__name__.upper()}  {url}")
    print(SSEP)
    t0 = time.perf_counter()
    r = method(url, **kw)
    elapsed = time.perf_counter() - t0
    status_emoji = "OK" if r.status_code < 300 else "FAIL"
    print(f"  [{status_emoji}] HTTP {r.status_code}   {elapsed:.2f}s")
    print(SSEP)
    try:
        print(json.dumps(r.json(), indent=2))
    except Exception:
        print(r.text)
    return r


# ─── messy referral that will actually challenge the parser ───────────────────

UGLY_REFERRAL = """\
***INCOMING FAX  PAGES: 3  RX'D 06/08/26 09:14AM  FROM: 602-555-0184***

RE: HH Referral Request  -- URGENT please process same day

pt: sarah j connolly  dob 3/17/1942   MRN hosp: SJC-20260607
ADMIT DX - Acute CHF exacerbation  (r/o pneumonia, cleared at d/c)
  PRIMARY icd: I50.9   secondary also note: DM2 (E11.9), CKD stg3 (N18.3)

Requested disciplines:
  ** SN - wound care lwr extremity + cardiac mgmt q3x/wk x4wk
  ** PT - mobility/fall prev eval, then 2x/wk if appropriate
  ** OT - only if PT eval indicates ADL deficits

DISCHARGE/SOC: pt leaving Memorial Hosp THURSDAY.  Floor RN says target
6/12 or 6/13 at the latest.  Call Rosa (daughter) to confirm: 602-555-9021

PAYER - Medicare Advantage
  PLAN: Humana Gold Plus HMO (ID: H0028-003)
  AUTH#: HA-2026-008841  verbal rcvd 6/7, written pending from UM

Referring physician:
  Dr. Elena Vasquez MD    NPI 1234567890
  Southwest Internal Medicine   602-555-0184
  Fax back signed orders to same number

patient addr: 4821 W Camelback Rd Phoenix AZ 85031
weight at dc: 187 lbs  (gained 9 lbs this admission)
O2 sat: 94% RA at discharge

***END OF REFERRAL***
"""


# ─── main ────────────────────────────────────────────────────────────────────

def main():
    print(f"\n{SEP}")
    print("  PERISCOPE LIVE SMOKE TEST  —  real Claude, real DB")
    print(f"  Model : {__import__('src.api.claude_worker', fromlist=['_CLAUDE_MODEL'])._CLAUDE_MODEL}")
    print(f"  DB    : {settings.db_url.split('@')[-1]}")   # host/db only, no creds
    print(SEP)

    with TestClient(app) as client:

        # ── 1. /intake/parse ──────────────────────────────────────────────────
        print("\n>>> STEP 1: Parse a genuinely messy inbound fax referral")
        r1 = call("POST /intake/parse", client.post, "/intake/parse",
                  json={"text": UGLY_REFERRAL})

        if r1.status_code != 200:
            print("\n[FAIL] /intake/parse did not return 200. Check prompt or key.")
            sys.exit(1)

        parsed = r1.json()
        print("\n  Structured fields extracted:")
        for k, v in parsed.items():
            print(f"    {k:30s} {json.dumps(v)}")

        # ── 2. /periods/at-risk ───────────────────────────────────────────────
        print("\n>>> STEP 2: Fetch top at-risk periods from the engine (no Claude)")
        r2 = call("GET /periods/at-risk?limit=3", client.get,
                  "/periods/at-risk?limit=3")

        if r2.status_code != 200 or not r2.json():
            print("\n[FAIL] /periods/at-risk empty or errored. Run: python -m src.main")
            sys.exit(1)

        top = r2.json()[0]
        pid = top["id"]
        print(f"\n  Top period: id={pid}  patient={top['patient_id']}"
              f"  total_at_risk=${top['total_dollars_at_risk']:,.2f}"
              f"  flags={len(top['risk_flags'])}")
        for f in top["risk_flags"]:
            print(f"    [{f['severity'].upper():8}] {f['type']:30} ${f['dollars_at_risk']:,.2f}")

        # ── 3. /draft-action ──────────────────────────────────────────────────
        print(f"\n>>> STEP 3: Draft corrective outreach for period {pid} (Claude call per flag)")
        r3 = call(f"POST /periods/{pid}/draft-action",
                  client.post, f"/periods/{pid}/draft-action")

        if r3.status_code != 200:
            print("\n[FAIL] /draft-action failed.")
            sys.exit(1)

        print("\n  Claude's drafts:")
        for item in r3.json():
            print(f"\n  [{item['flag_type']}]")
            # Wrap at 70 chars for readability
            words = item["draft_text"].split()
            line, lines = [], []
            for w in words:
                if len(" ".join(line + [w])) > 68:
                    lines.append("    " + " ".join(line))
                    line = [w]
                else:
                    line.append(w)
            if line:
                lines.append("    " + " ".join(line))
            print("\n".join(lines))

        print(f"\n{SEP}")
        print("  SMOKE TEST PASSED — all three calls succeeded")
        print(SEP)


if __name__ == "__main__":
    main()
