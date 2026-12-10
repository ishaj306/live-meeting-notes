"""
Structured extraction from transcript text using a local Ollama model.

We ask the model to return strict JSON with four lists:
    key_points, decisions, action_items, questions

We deliberately pass the *already-captured* items back to the model and ask it
to return only genuinely NEW items, then we also de-duplicate defensively on
our side. This is what keeps the running note from filling up with repeats.
"""

import json
import re

import requests

import config


SYSTEM_PROMPT = """You are an assistant that reads a rough, possibly noisy live \
meeting transcript and extracts structured notes.

You will be given:
1. Items already captured earlier in the meeting (do NOT repeat these).
2. A NEW transcript segment.

Return ONLY new information found in the NEW segment. Respond with strict JSON:

{
  "key_points":   ["..."],
  "decisions":    ["..."],
  "action_items": [{"task": "...", "owner": "...", "deadline": "..."}],
  "questions":    ["..."]
}

Rules:
- Use "" for unknown owner/deadline. Never invent facts.
- Keep each entry short and concrete.
- If the new segment has nothing worth noting, return all-empty lists.
- Output JSON only. No prose, no markdown fences."""


def _build_context(existing: dict) -> str:
    def fmt(lst):
        return "\n".join(f"- {x}" for x in lst) if lst else "(none)"

    actions = [
        f"{a.get('task','')} (owner: {a.get('owner','') or '?'}, "
        f"deadline: {a.get('deadline','') or '?'})"
        for a in existing.get("action_items", [])
    ]
    return (
        f"Key points so far:\n{fmt(existing.get('key_points', []))}\n\n"
        f"Decisions so far:\n{fmt(existing.get('decisions', []))}\n\n"
        f"Action items so far:\n{fmt(actions)}\n\n"
        f"Questions so far:\n{fmt(existing.get('questions', []))}"
    )


def _clean(value) -> str:
    """One-line, trimmed string. Multi-line model output would otherwise break
    the Markdown list it's rendered into; None/null becomes ""."""
    return "" if value is None else " ".join(str(value).split())


def _extract_json(text: str) -> dict:
    """Pull the first JSON object out of the model output, tolerantly."""
    text = text.strip()
    # Strip accidental ```json fences.
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return {}


def summarize(new_transcript: str, existing: dict) -> dict:
    """
    Send the new transcript segment to Ollama and return a dict with the four
    lists containing (ideally) only new items. Returns empty lists on failure.
    """
    empty = {"key_points": [], "decisions": [], "action_items": [], "questions": []}

    user_prompt = (
        f"{_build_context(existing)}\n\n"
        f"NEW transcript segment:\n\"\"\"\n{new_transcript.strip()}\n\"\"\""
    )

    try:
        resp = requests.post(
            f"{config.OLLAMA_HOST}/api/chat",
            json={
                "model": config.OLLAMA_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0.1},
            },
            timeout=120,
        )
        resp.raise_for_status()
        body = resp.json()
    except requests.RequestException as e:
        print(f"[summarizer] Ollama request failed: {e}")
        return empty

    # Guard against unexpected response shapes (e.g. {"message": null} or an
    # error payload). An exception here would kill the summarizer thread and
    # silently stop all further note updates for the rest of the meeting.
    message = body.get("message") if isinstance(body, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        print("[summarizer] Unexpected Ollama response; skipping this segment.")
        return empty

    data = _extract_json(content)
    if not isinstance(data, dict):
        return empty

    # Normalize shape.
    out = dict(empty)
    for key in ("key_points", "decisions", "questions"):
        val = data.get(key, [])
        if isinstance(val, list):
            out[key] = [_clean(x) for x in val if _clean(x)]

    actions = data.get("action_items", [])
    if isinstance(actions, list):
        norm = []
        for a in actions:
            if isinstance(a, dict) and _clean(a.get("task")):
                norm.append({
                    "task": _clean(a.get("task")),
                    "owner": _clean(a.get("owner")),
                    "deadline": _clean(a.get("deadline")),
                })
            elif isinstance(a, str) and _clean(a):
                norm.append({"task": _clean(a), "owner": "", "deadline": ""})
        out["action_items"] = norm

    return out


def check_ollama() -> bool:
    """Quick preflight: is Ollama up and is the model available?"""
    try:
        r = requests.get(f"{config.OLLAMA_HOST}/api/tags", timeout=5)
        r.raise_for_status()
        models = [m["name"] for m in r.json().get("models", [])]
    except requests.RequestException as e:
        print(f"[summarizer] Cannot reach Ollama at {config.OLLAMA_HOST}: {e}")
        print("            Is `ollama serve` running?")
        return False

    wanted = config.OLLAMA_MODEL
    if not any(m == wanted or m.startswith(wanted + ":") for m in models):
        print(f"[summarizer] Model '{wanted}' not found in Ollama.")
        print(f"            Pull it with:  ollama pull {wanted}")
        print(f"            Available: {', '.join(models) or '(none)'}")
        return False
    return True
