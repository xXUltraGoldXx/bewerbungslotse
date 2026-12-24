"""Optional AI providers. Without one, everything falls back to rules and templates.

- "openai": any server speaking the OpenAI chat completions protocol, including local ones
  (Ollama, LM Studio, llama.cpp). Uses only the standard library.
- "anthropic": the official `anthropic` package (install extra: bewerbungslotse[anthropic]).
"""
import json
import urllib.error
import urllib.parse
import urllib.request

from . import USER_AGENT

DEFAULT_MODEL = {"openai": "gpt-4o-mini", "anthropic": "claude-opus-5-6"}


class AIError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # the request carries the API key: never pass it on to wherever a redirect points


_direct = urllib.request.build_opener(_NoRedirect)


def _openai(base_url: str, key: str, model: str, system: str, user: str, timeout: int) -> str:
    url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise AIError("base URL must start with http:// or https://")
    body = json.dumps({"model": model, "messages": [{"role": "system", "content": system},
                                                    {"role": "user", "content": user}]}).encode()
    head = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if key:
        head["Authorization"] = f"Bearer {key}"
    try:
        with _direct.open(urllib.request.Request(url, body, head), timeout=timeout) as r:
            data = json.loads(r.read())
        return data["choices"][0]["message"]["content"] or ""
    except urllib.error.HTTPError as e:
        raise AIError(f"HTTP {e.code} from AI provider") from e
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
        raise AIError(f"AI provider not usable: {type(e).__name__}") from e


def _anthropic(key: str, model: str, system: str, user: str, timeout: int) -> str:
    try:
        import anthropic
    except ImportError as e:
        raise AIError("package 'anthropic' is missing: pip install anthropic") from e
    client = anthropic.Anthropic(api_key=key or None, timeout=float(timeout))
    try:
        response = client.messages.create(model=model, max_tokens=16000, system=system,
                                          messages=[{"role": "user", "content": user}])
    except anthropic.AuthenticationError as e:
        raise AIError("Anthropic: API key rejected") from e
    except anthropic.NotFoundError as e:
        raise AIError(f"Anthropic: unknown model {model}") from e
    except anthropic.RateLimitError as e:
        raise AIError("Anthropic: rate limit, try again later") from e
    except anthropic.APIStatusError as e:
        raise AIError(f"Anthropic: HTTP {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise AIError("Anthropic: connection failed") from e
    if response.stop_reason == "refusal":
        raise AIError("Anthropic: request declined")
    return "".join(b.text for b in response.content if b.type == "text")


def completer(store, timeout: int = 120):
    """Returns complete(system, user) -> str for the configured provider, or None when AI is off."""
    provider = store.get("ai.provider")
    if provider not in ("openai", "anthropic"):
        return None
    model = store.get("ai.model") or DEFAULT_MODEL[provider]
    key, base = store.get("ai.key"), store.get("ai.base_url")
    if provider == "anthropic":
        return lambda system, user: _anthropic(key, model, system, user, timeout)
    return lambda system, user: _openai(base, key, model, system, user, timeout)
