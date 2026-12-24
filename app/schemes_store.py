from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from typing import Any

from sqlalchemy import select

from .config import DATA_PATH
from .database import get_database_url, session_scope
from .db_models import LifeEvent, Scheme
from .models import UserProfile

logger = logging.getLogger(__name__)

# Short-lived in-process cache: the catalogue is read-heavy and changes rarely.
_CACHE_TTL_SECONDS = 60.0
_cache_lock = threading.Lock()
_scheme_cache: list[dict[str, Any]] | None = None
_scheme_cache_at = 0.0
_event_cache: list[dict[str, Any]] | None = None
_event_cache_at = 0.0

# Multilingual & domain synonym expansion for offline/hybrid semantic matching
MULTILINGUAL_SYNONYMS: dict[str, list[str]] = {
    "farmer": ["kisan", "agriculture", "crop", "land", "farming", "किसान", "खेती", "कृषि", "விவசாயி", "কৃষক", "शेतकरी"],
    "health": ["hospital", "medical", "insurance", "treatment", "doctor", "ayushman", "स्वास्थ्य", "इलाज", "अस्पताल", "बीमा", "மருத்துவம்", "স্বাস্থ্য"],
    "housing": ["house", "home", "awas", "pucca", "shelter", "घर", "आवास", "मकान", "வீடு", "বাড়ি"],
    "student": ["scholarship", "education", "college", "school", "tuition", "study", "छात्र", "छात्रवृत्ति", "शिक्षा", "पढ़ाई", "கல்வி", "শিক্ষা"],
    "business": ["loan", "msme", "mudra", "shop", "startup", "enterprise", "vendor", "व्यापार", "व्यवसाय", "ऋण", "लोन", "தொழில்", "ব্যবসা"],
    "women": ["girl", "mother", "pregnant", "daughter", "lpg", "gas", "महिला", "बेटी", "माता", "गैस", "பெண்", "নারী"],
    "pension": ["retirement", "senior", "old age", "elderly", "पेंशन", "बुजुर्ग", "वृद्धावस्था", "ஓய்வூதியம்", "পেনশন"],
    "artisan": ["carpenter", "tailor", "craft", "potter", "skill", "vishwakarma", "कारीगर", "शिल्पकार", "कौशल"],
}


def clear_scheme_cache() -> None:
    """Drop cached catalogue data so the next read hits the database again."""
    global _scheme_cache, _scheme_cache_at, _event_cache, _event_cache_at
    with _cache_lock:
        _scheme_cache = None
        _scheme_cache_at = 0.0
        _event_cache = None
        _event_cache_at = 0.0


def _read_json_schemes() -> list[dict[str, Any]]:
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _load_schemes_from_db() -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = session.scalars(select(Scheme).order_by(Scheme.id)).all()
        return [row.to_scheme_dict() for row in rows]


def load_schemes() -> list[dict[str, Any]]:
    """Load curated government schemes from Neon PostgreSQL.

    Falls back to the bundled seed JSON only when DATABASE_URL is not configured
    or the database is temporarily unreachable, so the app never goes dark.
    """
    global _scheme_cache, _scheme_cache_at
    now = time.monotonic()
    with _cache_lock:
        if _scheme_cache is not None and (now - _scheme_cache_at) < _CACHE_TTL_SECONDS:
            return _scheme_cache

    schemes: list[dict[str, Any]] | None = None
    if get_database_url():
        try:
            schemes = _load_schemes_from_db() or None
        except Exception as exc:
            logger.warning(
                "Database scheme read failed (%s); using bundled JSON fallback.",
                type(exc).__name__,
            )
    if schemes is None:
        schemes = _read_json_schemes()

    with _cache_lock:
        _scheme_cache = schemes
        _scheme_cache_at = time.monotonic()
    return schemes


def _load_events_from_db() -> list[dict[str, Any]]:
    with session_scope() as session:
        rows = session.scalars(select(LifeEvent).order_by(LifeEvent.sort_order, LifeEvent.id)).all()
        return [row.to_event_dict() for row in rows]


def _load_life_events() -> list[dict[str, Any]]:
    global _event_cache, _event_cache_at
    now = time.monotonic()
    with _cache_lock:
        if _event_cache is not None and (now - _event_cache_at) < _CACHE_TTL_SECONDS:
            return _event_cache

    events: list[dict[str, Any]] | None = None
    if get_database_url():
        try:
            events = _load_events_from_db() or None
        except Exception as exc:
            logger.warning(
                "Database life-event read failed (%s); using bundled definitions.",
                type(exc).__name__,
            )
    if events is None:
        events = [dict(ev) for ev in LIFE_EVENTS]

    with _cache_lock:
        _event_cache = events
        _event_cache_at = time.monotonic()
    return events


LIFE_EVENTS: list[dict[str, str]] = [
    {"id": "starting_college", "title": "Starting College", "icon": "🎓", "description": "Scholarships, tuition support & education savings"},
    {"id": "farming", "title": "Farming & Agriculture", "icon": "🌾", "description": "Direct farmer income support & rural welfare"},
    {"id": "small_business", "title": "Starting a Business", "icon": "🏪", "description": "Collateral-free MUDRA loans, vendor credit & artisan support"},
    {"id": "housing", "title": "Buying / Building a Home", "icon": "🏠", "description": "Urban & rural pucca house subsidies & LPG connections"},
    {"id": "healthcare", "title": "Medical & Hospital Care", "icon": "🏥", "description": "Cashless ₹5 lakh health cover for families & seniors"},
    {"id": "girl_child", "title": "Girl Child Future", "icon": "👧", "description": "High-interest tax-free savings for education & marriage"},
    {"id": "pregnancy_motherhood", "title": "Pregnancy & Motherhood", "icon": "🤱", "description": "Maternity cash benefits & nutrition support"},
    {"id": "retirement", "title": "Retirement & Senior Care", "icon": "👴", "description": "Guaranteed monthly pension & senior health cover"},
    {"id": "skill_training", "title": "Skill Training & Craft", "icon": "🛠️", "description": "Stipendiary training, toolkits & concessional credit"},
]


def list_life_events() -> list[dict[str, Any]]:
    schemes = load_schemes()
    result = []
    for ev in _load_life_events():
        count = sum(1 for s in schemes if ev["id"] in s.get("life_events", []))
        result.append({**ev, "scheme_count": count})
    return result


def list_categories() -> list[str]:
    schemes = load_schemes()
    return sorted({s["category"] for s in schemes})


def get_scheme_by_id(scheme_id: str) -> dict[str, Any] | None:
    for scheme in load_schemes():
        if scheme["id"] == scheme_id:
            return scheme
    return None


def _scheme_text(scheme: dict[str, Any]) -> str:
    return " ".join(
        [
            scheme["name"],
            scheme["short_name"],
            scheme["category"],
            scheme["ministry"],
            scheme["summary"],
            " ".join(scheme.get("benefits", [])),
            scheme["eligibility"]["criteria_text"],
            " ".join(scheme.get("tags", [])),
        ]
    ).lower()


def _expand_query_tokens(query: str) -> set[str]:
    raw_tokens = set(re.findall(r"[\w\u0900-\u0DFF]+", query.lower()))
    expanded = set(raw_tokens)
    for canonical, syns in MULTILINGUAL_SYNONYMS.items():
        if canonical in raw_tokens or any(s in query.lower() for s in syns):
            expanded.add(canonical)
            expanded.update(syns)
    return expanded


def search_schemes(
    category: str | None = None,
    query: str | None = None,
    life_event: str | None = None,
) -> list[dict[str, Any]]:
    schemes = load_schemes()
    q = (query or "").strip().lower()
    cat = (category or "").strip().lower()
    ev = (life_event or "").strip().lower()

    if not q:
        return [
            s
            for s in schemes
            if (not cat or cat == "all" or s["category"].lower() == cat)
            and (not ev or ev in [e.lower() for e in s.get("life_events", [])])
        ]

    tokens = _expand_query_tokens(q)
    scored: list[tuple[int, dict[str, Any]]] = []
    for scheme in schemes:
        if cat and cat != "all" and scheme["category"].lower() != cat:
            continue
        if ev and ev not in [e.lower() for e in scheme.get("life_events", [])]:
            continue
        haystack = _scheme_text(scheme)
        score = 0
        for tok in tokens:
            if len(tok) >= 2 and tok in haystack:
                score += 2
            if tok in [t.lower() for t in scheme.get("tags", [])]:
                score += 3
        if score > 0:
            scored.append((score, scheme))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [s for _, s in scored]


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def find_relevant_schemes(
    query: str,
    profile: UserProfile | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Score and return the most relevant schemes for RAG grounding."""
    schemes = load_schemes()
    q_tokens = _expand_query_tokens(query)
    scored: list[tuple[int, dict[str, Any]]] = []

    for scheme in schemes:
        score = 0
        text_fields = _scheme_text(scheme)

        for tok in q_tokens:
            if len(tok) >= 2 and tok in text_fields:
                score += 2
            if tok in [t.lower() for t in scheme.get("tags", [])]:
                score += 3

        if profile:
            occ = (profile.occupation or "").strip().lower()
            if occ:
                scheme_occs = [o.lower() for o in scheme["eligibility"].get("occupation", [])]
                if occ in scheme_occs or any(occ in tag.lower() for tag in scheme.get("tags", [])):
                    score += 5
            if profile.location_type and profile.location_type.lower() in text_fields:
                score += 2
            if profile.gender and profile.gender.lower() in ("female", "woman", "girl"):
                if scheme["category"] == "Women & Child" or "women" in text_fields:
                    score += 3
            if profile.age is not None:
                min_age = scheme["eligibility"].get("min_age")
                if min_age is not None and profile.age < min_age:
                    score -= 2
                if profile.age >= 60 and ("senior" in text_fields or "pension" in text_fields):
                    score += 3

        scored.append((score, scheme))

    scored.sort(key=lambda item: item[0], reverse=True)
    top = [s for sc, s in scored if sc > 0][:limit]
    if not top:
        return schemes[:limit]
    return top


def evaluate_detailed_eligibility(
    scheme: dict[str, Any], profile: UserProfile
) -> tuple[bool, list[str], list[dict[str, str]], list[str]]:
    """Evaluate each condition individually and list items still needing verification."""
    elig = scheme.get("eligibility", {})
    reasons: list[str] = []
    conditions: list[dict[str, str]] = []
    needs_verification: list[str] = list(elig.get("verification_checks", []))
    eligible = True

    min_age = elig.get("min_age")
    if min_age is not None:
        if profile.age is None:
            conditions.append({
                "condition": f"Minimum age: {min_age}+ years",
                "status": "needs_verification",
                "detail": "Age not provided in your profile.",
            })
            needs_verification.insert(0, f"Confirm applicant age is at least {min_age} years.")
        elif profile.age < min_age:
            eligible = False
            msg = f"Minimum age requirement is {min_age} years (provided: {profile.age})."
            reasons.append(msg)
            conditions.append({"condition": f"Minimum age: {min_age}+ years", "status": "not_met", "detail": msg})
        else:
            msg = f"Meets minimum age requirement ({min_age}+ years)."
            reasons.append(msg)
            conditions.append({"condition": f"Minimum age: {min_age}+ years", "status": "met", "detail": msg})

    max_income = elig.get("max_income_inr")
    if max_income is not None:
        if profile.annual_income_inr is None:
            conditions.append({
                "condition": f"Annual income limit: up to ₹{max_income:,}",
                "status": "needs_verification",
                "detail": "Annual family income not provided in your profile.",
            })
            needs_verification.insert(0, f"Confirm annual family income is within ₹{max_income:,}.")
        elif profile.annual_income_inr > max_income:
            eligible = False
            msg = f"Annual family income exceeds ₹{max_income:,} (provided: ₹{profile.annual_income_inr:,})."
            reasons.append(msg)
            conditions.append({"condition": f"Annual income limit: up to ₹{max_income:,}", "status": "not_met", "detail": msg})
        else:
            msg = f"Within annual income limit of ₹{max_income:,}."
            reasons.append(msg)
            conditions.append({"condition": f"Annual income limit: up to ₹{max_income:,}", "status": "met", "detail": msg})

    allowed_occs = [o.lower() for o in elig.get("occupation", [])]
    if allowed_occs and "any" not in allowed_occs:
        occ_label = ", ".join(elig.get("occupation", []))
        if not profile.occupation:
            conditions.append({
                "condition": f"Target occupation: {occ_label}",
                "status": "needs_verification",
                "detail": "Occupation not provided in your profile.",
            })
            needs_verification.insert(0, f"Confirm occupation matches: {occ_label}.")
        else:
            user_occ = profile.occupation.strip().lower()
            if any(user_occ in occ or occ in user_occ for occ in allowed_occs):
                msg = f"Occupation '{profile.occupation}' aligns with target group."
                reasons.append(msg)
                conditions.append({"condition": f"Target occupation: {occ_label}", "status": "met", "detail": msg})
            else:
                eligible = False
                msg = f"Scheme targets {occ_label} (provided: {profile.occupation})."
                reasons.append(msg)
                conditions.append({"condition": f"Target occupation: {occ_label}", "status": "not_met", "detail": msg})

    for check in elig.get("verification_checks", []):
        conditions.append({
            "condition": "Document / Field Verification",
            "status": "needs_verification",
            "detail": check,
        })

    if not reasons:
        reasons.append("No disqualifying criteria detected from the provided profile; verify full rules below.")

    return eligible, reasons, conditions, needs_verification


def evaluate_basic_eligibility(scheme: dict[str, Any], profile: UserProfile) -> tuple[bool, list[str]]:
    eligible, reasons, _, _ = evaluate_detailed_eligibility(scheme, profile)
    return eligible, reasons


def run_eligibility_quiz(profile: UserProfile, goals: list[str] | None = None) -> list[dict[str, Any]]:
    """Score all schemes against quiz answers and return ranked matches."""
    schemes = load_schemes()
    goal_tokens = _expand_query_tokens(" ".join(goals or []))
    special = {c.lower() for c in profile.special_categories}
    matches: list[dict[str, Any]] = []

    for scheme in schemes:
        eligible, reasons = evaluate_basic_eligibility(scheme, profile)
        if not eligible:
            continue

        score = 50  # base score for passing hard eligibility checks
        text = _scheme_text(scheme)
        tags = {t.lower() for t in scheme.get("tags", [])}

        if profile.occupation:
            occ = profile.occupation.lower()
            scheme_occs = [o.lower() for o in scheme["eligibility"].get("occupation", [])]
            if occ in scheme_occs:
                score += 25
            elif "any" in scheme_occs:
                score += 5

        if profile.location_type:
            loc = profile.location_type.lower()
            if loc in text:
                score += 12
                reasons.append(f"Specifically supports {loc} citizens.")

        if profile.gender and profile.gender.lower() == "female":
            if scheme["category"] == "Women & Child":
                score += 15
                reasons.append("Tailored for women / girl child empowerment.")

        for cat in special:
            if cat in text or cat in tags:
                score += 15
                reasons.append(f"Matches your '{cat}' category.")

        for tok in goal_tokens:
            if len(tok) >= 2 and (tok in text or tok in tags):
                score += 8

        matches.append(
            {
                "scheme": scheme,
                "match_score": min(score, 100),
                "reasons": reasons,
            }
        )

    matches.sort(key=lambda m: m["match_score"], reverse=True)
    return matches[:6]
