"""Chat logic: validation, history, providers, errors, streaming and tools."""
import os
import time

PROVIDERS = ("openai", "gemini")
MAX_PROMPT_CHARS = 2000
MAX_TURNS = 5
# HYPOTHETICAL example prices (USD per token). These are NOT real vendor prices.
EXAMPLE_INPUT_PRICE = 0.000001
EXAMPLE_OUTPUT_PRICE = 0.000002


class ConfigError(Exception):
    pass


def check_provider(name):
    cleaned = name.strip().lower()
    if cleaned not in PROVIDERS:
        raise ValueError(f"Unknown provider '{name}'. Choose from: {', '.join(PROVIDERS)}")
    return cleaned


def check_prompt(text):
    if not text.strip():
        raise ValueError("Prompt is empty.")
    if len(text) > MAX_PROMPT_CHARS:
        raise ValueError(f"Prompt is too long (maximum {MAX_PROMPT_CHARS} characters).")
    return text.strip()


class Conversation:
    """One independent history, capped at MAX_TURNS user/assistant pairs."""

    def __init__(self):
        self.messages = []

    def add_turn(self, user_text, reply):
        self.messages += [{"role": "user", "content": user_text},
                          {"role": "assistant", "content": reply}]
        self.messages = self.messages[-MAX_TURNS * 2:]


def estimate_usage(input_text, output_text):
    """Rough estimate: about 4 characters per token."""
    tokens_in = max(1, len(input_text) // 4)
    tokens_out = len(output_text) // 4
    cost = tokens_in * EXAMPLE_INPUT_PRICE + tokens_out * EXAMPLE_OUTPUT_PRICE
    return {"input_tokens": tokens_in, "output_tokens": tokens_out,
            "example_cost_usd": round(cost, 8)}


def load_config(provider, env=None):
    """Check credentials locally, before any network call."""
    env = os.environ if env is None else env
    prefix = check_provider(provider).upper()
    missing = [n for n in (f"{prefix}_API_KEY", f"{prefix}_MODEL") if not env.get(n)]
    if missing:
        raise ConfigError(f"Missing environment variable(s): {', '.join(missing)}")
    return env[f"{prefix}_API_KEY"], env[f"{prefix}_MODEL"]


def mock_call(provider, messages):
    return f"[mock {provider}] You said: {messages[-1]['content']}"


def live_call(provider, messages):
    key, model = load_config(provider)
    if provider == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=key, timeout=30, max_retries=0)
        return client.responses.create(model=model, input=messages).output_text
    from google import genai
    client = genai.Client(api_key=key)
    contents = [{"role": "model" if m["role"] == "assistant" else "user",
                 "parts": [{"text": m["content"]}]} for m in messages]
    return client.models.generate_content(model=model, contents=contents).text


def classify_error(status):
    if status == 401:
        return "correct_configuration", "Authentication failed. Check your API key."
    if status == 429:
        return "retry", "Rate limit or quota reached. Wait, then retry; check your quota."
    if status == 503:
        return "temporary_failure", "Service temporarily unavailable. Try again later."
    return "failure", "The provider request failed."


def send(conversation, provider, prompt, call=mock_call, mode="mock"):
    """Return a normalized result dict. Failed turns are not stored."""
    result = {"status": "ok", "provider": provider, "mode": mode,
              "text": "", "latency_ms": 0.0, "usage": None}
    try:
        result["provider"] = provider = check_provider(provider)
        prompt = check_prompt(prompt)
    except ValueError as error:
        result.update(status="rejected", text=str(error))
        return result

    messages = conversation.messages[-(MAX_TURNS - 1) * 2:] + [{"role": "user", "content": prompt}]
    start = time.perf_counter()
    try:
        reply = call(provider, messages)
        if not reply or not reply.strip():
            result.update(status="empty_response", text="The provider returned no text.")
        else:
            conversation.add_turn(prompt, reply)
            history = " ".join(m["content"] for m in messages)
            result.update(text=reply, usage=estimate_usage(history, reply))
    except ConfigError as error:
        result.update(status="config_error", text=str(error))
    except ImportError:
        result.update(status="config_error", text="SDK not installed. Run: pip install -r requirements.txt")
    except Exception as error:
        # OpenAI errors use .status_code, Gemini errors use .code.
        code = getattr(error, "status_code", None) or getattr(error, "code", None)
        action, message = classify_error(code)
        # The raw error text is never shown, as it could contain private data.
        result.update(status=action, text=message)
    result["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
    return result


async def fake_stream(fail_after=None):
    for index, chunk in enumerate(["Streaming ", "works ", "fine."]):
        if index == fail_after:
            raise ConnectionError("stream interrupted")
        yield chunk


async def collect_stream(stream):
    parts = []
    try:
        async for chunk in stream:
            parts.append(chunk)
    except ConnectionError:
        return "interrupted", "".join(parts)
    return "ok", "".join(parts)


def count_words(text):
    return len(text.split())


TOOLS = {"count_words": count_words}


def dispatch(call):
    """Run only allow-listed tools with exactly the expected argument."""
    name, args = call.get("name"), call.get("arguments")
    if name not in TOOLS:
        return {"ok": False, "error": "unknown tool"}
    if not isinstance(args, dict) or set(args) != {"text"} or not isinstance(args["text"], str):
        return {"ok": False, "error": "invalid arguments"}
    return {"ok": True, "result": TOOLS[name](args["text"])}
