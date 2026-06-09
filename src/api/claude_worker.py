"""
Thin wrapper around the Anthropic SDK.

Invariants that must never break:
- Claude ONLY drafts outreach text and parses unstructured referral text.
- Claude NEVER computes or returns a dollar amount, LUPA threshold, or risk decision.
- The API key is never logged, never returned in a response.
"""
from __future__ import annotations
import json
import os

import anthropic
from fastapi import HTTPException

_CLAUDE_MODEL = 'claude-sonnet-4-5'

# Separate sync/async clients — parse uses sync (called from sync endpoint),
# draft uses async (called via asyncio.gather from async endpoint).
_client: anthropic.Anthropic | None = None
_async_client: anthropic.AsyncAnthropic | None = None

_DRAFT_SYSTEM = (
    "You draft outreach messages for a home health revenue-assurance coordinator. "
    "The facts in the user message (dollars at risk, visit counts, days remaining, dates) "
    "are engine-computed and authoritative. Use them exactly as given — do not alter or "
    "recalculate any number, threshold, or date. "
    "Write one short, professional paragraph (3-5 sentences) suitable for sending to a "
    "care coordinator or scheduler. "
    "Do not add a Subject line or salutation. Output a single paragraph only."
)

_PARSE_SYSTEM = """\
Output ONLY a raw JSON object — no prose before it, no markdown code fences, \
no ```json wrapper. The very first character of your response must be '{' and \
the very last must be '}'.
If a field cannot be determined from the text, use null. Never invent a value.

Schema:
{
  "patient_name": "string | null",
  "patient_id": "string | null",
  "referral_source": "string | null",
  "primary_dx": "ICD-10 code or description string | null",
  "requested_disciplines": ["array of discipline strings | null"],
  "start_of_care_date": "ISO date YYYY-MM-DD | null",
  "payer": "string | null",
  "plan": "string | null",
  "auth_number": "string | null"
}"""


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        api_key = os.environ.get('ANTHROPIC_API_KEY') or ''
        if not api_key:
            from ..config import settings
            api_key = settings.anthropic_api_key
        if not api_key:
            raise HTTPException(status_code=503, detail='ANTHROPIC_API_KEY not configured')
        _client = anthropic.Anthropic(api_key=api_key)
    return _client


def _get_async_client() -> anthropic.AsyncAnthropic:
    global _async_client
    if _async_client is None:
        api_key = os.environ.get('ANTHROPIC_API_KEY') or ''
        if not api_key:
            from ..config import settings
            api_key = settings.anthropic_api_key
        if not api_key:
            raise HTTPException(status_code=503, detail='ANTHROPIC_API_KEY not configured')
        _async_client = anthropic.AsyncAnthropic(api_key=api_key)
    return _async_client


def _call(system: str, user: str, max_tokens: int, temperature: float) -> str:
    try:
        msg = _get_client().messages.create(
            model=_CLAUDE_MODEL,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{'role': 'user', 'content': user}],
        )
        return msg.content[0].text
    except HTTPException:
        raise
    except anthropic.APIStatusError as exc:
        raise HTTPException(status_code=502, detail=f'Claude API error ({exc.status_code})')
    except anthropic.APIConnectionError:
        raise HTTPException(status_code=502, detail='Claude service unreachable')
    except Exception:
        raise HTTPException(status_code=502, detail='Claude service unavailable')


async def _call_async(system: str, user: str, max_tokens: int, temperature: float) -> str:
    try:
        msg = await _get_async_client().messages.create(
            model=_CLAUDE_MODEL,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{'role': 'user', 'content': user}],
        )
        return msg.content[0].text
    except HTTPException:
        raise
    except anthropic.APIStatusError as exc:
        raise HTTPException(status_code=502, detail=f'Claude API error ({exc.status_code})')
    except anthropic.APIConnectionError:
        raise HTTPException(status_code=502, detail='Claude service unreachable')
    except Exception:
        raise HTTPException(status_code=502, detail='Claude service unavailable')


async def draft_corrective_action(flag_type: str, facts: dict) -> str:
    """Draft outreach text for one risk flag. Awaitable — call via asyncio.gather."""
    lines = [f"Flag: {flag_type}"]
    for key, val in facts.items():
        lines.append(f"{key.replace('_', ' ').title()}: {val}")
    return await _call_async(_DRAFT_SYSTEM, '\n'.join(lines), max_tokens=300, temperature=0.3)


def _strip_fences(text: str) -> str:
    """Remove markdown code fences that some models add despite being told not to."""
    s = text.strip()
    if s.startswith('```'):
        s = s.split('\n', 1)[-1]
        if s.rstrip().endswith('```'):
            s = s.rstrip()[:-3].rstrip()
    return s


def parse_referral(raw_text: str) -> dict:
    """Extract structured fields from raw referral text. Sync — called from thread-pool endpoint."""
    raw = _call(_PARSE_SYSTEM, raw_text, max_tokens=512, temperature=0.0)
    text = _strip_fences(raw)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=422,
            detail={'message': 'Model output was not valid JSON', 'raw': raw},
        )
