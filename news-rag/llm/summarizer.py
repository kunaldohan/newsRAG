"""Generate a summary from article previews, with a headline-and-snippet fallback."""

import os

import httpx
from dotenv import load_dotenv
from loguru import logger

from llm.prompt_builder import build_summarization_prompt, build_system_prompt

load_dotenv()

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "").strip()


def _uses_compatible_endpoint() -> bool:
    return "ollama.com" in OLLAMA_BASE_URL or OLLAMA_BASE_URL.startswith("https://")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {OLLAMA_API_KEY}"} if OLLAMA_API_KEY else {}


def check_ollama() -> bool:
    """Check reachability for the dashboard's status display."""
    path = "/models" if _uses_compatible_endpoint() else "/api/tags"
    try:
        response = httpx.get(f"{OLLAMA_BASE_URL}{path}", headers=_headers(), timeout=5)
        return response.is_success
    except httpx.HTTPError:
        return False


def summarize_with_ollama(query: str, articles: list[dict]) -> str | None:
    compatible = _uses_compatible_endpoint()
    path = "/chat/completions" if compatible else "/api/chat"

    # Both endpoints accept chat messages. Their response envelopes differ.
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": build_summarization_prompt(query, articles)},
        ],
        "stream": False,
    }
    try:
        response = httpx.post(
            f"{OLLAMA_BASE_URL}{path}", headers=_headers(), json=payload, timeout=120
        )
        response.raise_for_status()
        data = response.json()
        message = data["choices"][0]["message"] if compatible else data["message"]
        return message["content"].strip()
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        logger.warning(f"Ollama summarization failed: {error}")
        return None


def _rule_based_summary(query: str, articles: list[dict]) -> str:
    lines = [f"**Summary**\nHere are the top news results for: *{query}*\n", "**Key Developments**"]
    for article in articles[:5]:
        date = (article.get("published_date") or "")[:10]
        attribution = ", ".join(filter(None, [article["source"], date]))
        text = article.get("preview") or article.get("content") or ""
        preview = text[:150] + ("..." if len(text) > 150 else "")
        lines.append(f"- **{article['title']}** ({attribution})\n  {preview}")
    return "\n".join(lines)


def generate_summary(query: str, articles: list[dict]) -> dict:
    if not articles:
        return {
            "summary": "No relevant articles found. Try a broader search or fetch more news.",
            "powered_by": "System",
            "articles": [],
        }

    # Try generation directly. A reachable server can still lack the selected model.
    summary = summarize_with_ollama(query, articles)
    return {
        "summary": summary or _rule_based_summary(query, articles),
        "powered_by": f"Ollama ({OLLAMA_MODEL})" if summary else "Rule-based (Ollama unavailable)",
        "articles": articles,
        "ollama_active": bool(summary),
    }
