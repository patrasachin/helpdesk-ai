"""
AI Utility Functions
Integrates with Groq API (free, fast) for NLP features.
Falls back gracefully to rule-based logic if no API key is set.
"""
import json
import re
import os
import requests

# ── Rule-based fallback data ──────────────────────────────
CATEGORY_KEYWORDS = {
    'Technical': ['wifi','internet','network','computer','laptop','software','hardware',
                  'printer','projector','website','portal','server','electricity','power','charger'],
    'Hostel':    ['hostel','room','bed','bathroom','toilet','water','food','mess',
                  'canteen','warden','cleaning','dirty','cockroach','pest','ac','fan','geyser'],
    'Academic':  ['exam','marks','grade','certificate','attendance','professor','faculty',
                  'class','schedule','timetable','assignment','result','fee','scholarship','hall ticket'],
    'Library':   ['book','library','journal','borrow','return','fine','catalogue','reading room'],
    'Transport': ['bus','transport','vehicle','driver','route','timing','late','shuttle','cab'],
}

URGENCY_KEYWORDS = ['urgent','emergency','immediately','asap','critical','broken','not working',
                    'danger','serious','severe','help','pain','sick','injured','fire','flood','crash']

SUGGESTIONS_MAP = {
    'Technical': [
        "Try restarting your device and reconnecting to the network.",
        "Clear your browser cache and cookies, then try again.",
        "Check if the issue occurs on a different device too.",
    ],
    'Hostel':    [
        "Inform your floor warden immediately if it's urgent.",
        "Fill the maintenance request form at the hostel office.",
        "Check if the issue is common across your floor/block.",
    ],
    'Academic':  [
        "Check the student portal for latest updates on this issue.",
        "Contact your faculty advisor or department coordinator.",
        "Visit the academic office during working hours (9 AM–5 PM).",
    ],
    'Library':   [
        "Check the online library catalogue for availability.",
        "Renew books through the student portal to avoid fines.",
        "Contact the librarian at library@college.edu.",
    ],
    'Transport': [
        "Check the transport notice board for updated timings.",
        "Contact the transport office at ext. 2345.",
    ],
    'General':   [
        "Please provide more details so we can help faster.",
        "Visit the student help desk on the ground floor.",
    ],
}


def _get_api_key():
    try:
        from flask import current_app
        return current_app.config.get('GROQ_API_KEY', '') or os.environ.get('GROQ_API_KEY', '')
    except RuntimeError:
        return os.environ.get('GROQ_API_KEY', '')


def _call_groq(prompt: str, system: str = "", max_tokens: int = 400) -> str:
    """Call Groq API. Returns text or empty string on failure."""
    api_key = _get_api_key()
    if not api_key:
        return ""
    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": "llama3-8b-8192",
                "messages": [
                    {"role": "system", "content": system or "You are a helpful college support assistant."},
                    {"role": "user",   "content": prompt}
                ],
                "max_tokens": max_tokens,
                "temperature": 0.3,
            },
            timeout=10
        )
        data = resp.json()
        return data['choices'][0]['message']['content'].strip()
    except Exception:
        return ""


def _parse_json(raw: str) -> dict:
    """Strip markdown fences and parse JSON safely."""
    try:
        clean = re.sub(r'```json|```', '', raw).strip()
        return json.loads(clean)
    except Exception:
        return {}


# ── Rule-based helpers ────────────────────────────────────

def _rule_category(text: str) -> str:
    t = text.lower()
    scores = {cat: sum(1 for kw in kws if kw in t) for cat, kws in CATEGORY_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else 'General'


def _rule_priority(text: str) -> str:
    count = sum(1 for kw in URGENCY_KEYWORDS if kw in text.lower())
    if count >= 2: return 'High'
    if count == 1: return 'Normal'
    return 'Low'


def _rule_suggestion(category: str) -> str:
    import random
    return random.choice(SUGGESTIONS_MAP.get(category, SUGGESTIONS_MAP['General']))


# ── Public API ────────────────────────────────────────────

def analyze_text(description: str) -> dict:
    """
    Analyze ticket description.
    Returns: {category, priority, suggestion}
    """
    # Try Groq first
    raw = _call_groq(
        f"""Analyze this student issue: "{description}"
Return ONLY valid JSON (no markdown):
{{"category":"Technical|Hostel|Academic|Library|Transport|General","priority":"High|Normal|Low","suggestion":"1-2 sentence tip"}}""",
        system="You are a college support ticket classifier. Return only valid JSON, nothing else."
    )
    if raw:
        data = _parse_json(raw)
        if data.get('category') and data.get('priority') and data.get('suggestion'):
            return data

    # Fallback
    cat = _rule_category(description)
    return {'category': cat, 'priority': _rule_priority(description), 'suggestion': _rule_suggestion(cat)}


def chatbot_to_ticket(message: str) -> dict:
    """
    Convert a casual chat message into a structured ticket dict.
    Returns: {title, description, category, priority, suggestion}
    """
    raw = _call_groq(
        f"""Convert this student message into a support ticket: "{message}"
Return ONLY valid JSON (no markdown):
{{"title":"short 5-8 word title","description":"expanded 2-3 sentence professional description","category":"Technical|Hostel|Academic|Library|Transport|General","priority":"High|Normal|Low","suggestion":"1-2 sentence helpful tip"}}""",
        system="You convert student complaints into structured tickets. Return only valid JSON."
    )
    if raw:
        data = _parse_json(raw)
        if all(k in data for k in ['title','description','category','priority','suggestion']):
            return data

    # Fallback
    cat = _rule_category(message)
    words = message.split()
    title = ' '.join(words[:8]) + ('...' if len(words) > 8 else '')
    return {
        'title': title.capitalize(),
        'description': message,
        'category': cat,
        'priority': _rule_priority(message),
        'suggestion': _rule_suggestion(cat),
    }


def generate_insights(stats: dict) -> list:
    """
    Generate admin insights from ticket statistics.
    Returns: list of insight strings.
    """
    raw = _call_groq(
        f"""Based on these college support ticket statistics, generate 4 short actionable insights for the admin:
{json.dumps(stats, indent=2)}
Return ONLY a JSON array of strings, each starting with an emoji.
Example: ["📊 Most issues from Hostel department","⚠️ 3 urgent tickets need attention"]""",
        system="You are a data analyst for a college support system. Return only a JSON array."
    )
    if raw:
        data = _parse_json(raw)
        if isinstance(data, list) and data:
            return data

    # Fallback rule-based insights
    insights = []
    cats = stats.get('by_category', {})
    if cats:
        top = max(cats, key=cats.get)
        insights.append(f"📊 Most issues reported in: {top} ({cats[top]} tickets)")

    high = stats.get('high_priority_count', 0)
    if high:
        insights.append(f"🔴 {high} high-priority ticket(s) need immediate attention.")

    open_c = stats.get('open_count', 0)
    if open_c > 3:
        insights.append(f"⚠️ {open_c} tickets are still open — consider assigning more staff.")
    elif open_c == 0:
        insights.append("✅ All tickets resolved! Excellent support team performance.")

    total = stats.get('total', 1) or 1
    resolved = stats.get('resolved_count', 0)
    rate = round(resolved / total * 100, 1)
    insights.append(f"📈 Resolution rate: {rate}% of all {total} tickets resolved.")

    students = stats.get('total_students', 0)
    insights.append(f"🎓 {students} verified student(s) registered in the system.")

    return insights[:5] or ["No insights yet. Submit more tickets to generate AI analysis."]
