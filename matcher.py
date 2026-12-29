import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
OBFUSCATED_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+\s*(?:\[at\]|\(at\)|\bat\b)\s*[A-Za-z0-9.-]+\s*(?:\[dot\]|\(dot\)|\bdot\b)\s*[A-Za-z]{2,}\b",
    re.IGNORECASE,
)
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
HANDLE_RE = re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\s().-]?){7,}\d")

BUDGET_ORDER = {"small": 1, "medium": 2, "large": 3}
TIMELINE_ORDER = {"now": 1, "soon": 2, "later": 3}


def redact(text):
    text = str(text or "")
    text = OBFUSCATED_EMAIL_RE.sub("[redacted email]", text)
    text = EMAIL_RE.sub("[redacted email]", text)
    text = URL_RE.sub("[redacted link]", text)
    text = HANDLE_RE.sub("[redacted handle]", text)
    text = PHONE_RE.sub("[redacted phone]", text)
    return text


def mask_name(name):
    parts = str(name or "Sealed person").split()
    return " ".join((part[0] + "***") if part else "***" for part in parts)


def public_card(card):
    return {
        "id": card["id"],
        "side": card["side"],
        "category": redact(card["category"]),
        "place": redact(card["place"]),
        "budget": redact(card["budget"]),
        "timeline": redact(card["timeline"]),
        "language": redact(card["language"]),
        "summary": redact(card["summary"]),
        "trust": redact(card.get("trust", "")),
        "masked_name": mask_name(card.get("private_name", "")),
        "masked_contact": "sealed contact",
    }


def score_pair(want, offer):
    reasons = []
    missing = []
    score = 0

    if want["category"].strip().lower() == offer["category"].strip().lower():
        score += 30
        reasons.append("Category fits, both sides named " + redact(want["category"]) + ".")
    else:
        missing.append("Category proof is weak, sides named different categories.")

    if want["place"].strip().lower() == offer["place"].strip().lower():
        score += 20
        reasons.append("Place fits, both sides named " + redact(want["place"]) + ".")
    elif want["place"].strip().lower() in ("anywhere", "remote") or offer["place"].strip().lower() in ("anywhere", "remote"):
        score += 14
        reasons.append("Place can work, one side is open on place.")
    else:
        missing.append("Place proof is missing, places do not line up yet.")

    want_budget = BUDGET_ORDER.get(want["budget"].strip().lower())
    offer_budget = BUDGET_ORDER.get(offer["budget"].strip().lower())
    if want_budget and offer_budget:
        gap = abs(want_budget - offer_budget)
        points = max(0, 15 - gap * 6)
        score += points
        reasons.append("Budget bands are close enough to talk, score " + str(points) + " of 15.")
        if gap:
            missing.append("Budget bands differ, confirm first order size before reveal.")
    else:
        missing.append("Budget band is missing on one side.")

    want_time = TIMELINE_ORDER.get(want["timeline"].strip().lower())
    offer_time = TIMELINE_ORDER.get(offer["timeline"].strip().lower())
    if want_time and offer_time:
        gap = abs(want_time - offer_time)
        points = max(0, 15 - gap * 6)
        score += points
        reasons.append("Timeline bands are close enough to talk, score " + str(points) + " of 15.")
        if gap:
            missing.append("Timeline bands differ, confirm start date before reveal.")
    else:
        missing.append("Timeline is missing on one side.")

    if want["language"].strip().lower() == offer["language"].strip().lower():
        score += 10
        reasons.append("Language fits, both sides named " + redact(want["language"]) + ".")
    else:
        missing.append("Language proof is missing, confirm working language.")

    trust_text = (want.get("trust", "") + " " + offer.get("trust", "")).strip()
    if len(trust_text) >= 40:
        score += 10
        reasons.append("Trust notes are present on both sides.")
    elif trust_text:
        score += 5
        missing.append("Trust proof is thin, ask for one more proof point.")
    else:
        missing.append("Trust proof is missing on both sides.")

    return {
        "want_id": want["id"],
        "offer_id": offer["id"],
        "score": min(100, score),
        "reasons": reasons,
        "missing": missing,
        "want": public_card(want),
        "offer": public_card(offer),
    }


def rank_matches(cards):
    wants = [card for card in cards if card["side"] == "want"]
    offers = [card for card in cards if card["side"] == "offer"]
    matches = [score_pair(want, offer) for want in wants for offer in offers]
    matches.sort(key=lambda item: item["score"], reverse=True)
    return matches


def reveal_allowed(consent_one, consent_two, terms):
    return consent_one is True and consent_two is True and terms is True
