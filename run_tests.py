"""Run the checks and write what actually happened to evaluation.csv."""
import asyncio
import csv
import re
from pathlib import Path

import core

HERE = Path(__file__).parent


class FakeError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


def failing(status):
    def call(provider, messages):
        raise FakeError(status)
    return call


def t01():
    chat = core.Conversation()
    cases = [("claude-x", "Name a river"), ("openai", "   "),
             ("gemini", "z" * 2001), ("gemini", "z" * 2000)]
    got = [core.send(chat, p, t)["status"] for p, t in cases]
    return got == ["rejected"] * 3 + ["ok"], f"unknown/blank/2001/2000 chars -> {got}"


def t02():
    a, b = core.Conversation(), core.Conversation()
    for n in range(7):
        core.send(a, "openai", f"apple {n}")
    core.send(b, "gemini", "banana")
    isolated = all("banana" not in m["content"] for m in a.messages)
    ok = len(a.messages) == 10 and len(b.messages) == 2 and isolated
    return ok, (f"A={len(a.messages)//2} turns, B={len(b.messages)//2} turn, "
                f"oldest in A='{a.messages[0]['content']}', isolated={isolated}")


def t03():
    chat = core.Conversation()
    result = core.send(chat, "openai", "Tell me about tides", failing(503))
    pattern = r"sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{30,}"
    leaks = [f.name for f in HERE.glob("*.py") if re.search(pattern, f.read_text())]
    ok = result["status"] == "temporary_failure" and not chat.messages and not leaks
    return ok, f"status={result['status']}, stored={len(chat.messages)}, key-pattern hits={leaks}"


def t04():
    got = [core.send(core.Conversation(), "gemini", "Define orbit", call)["status"]
           for call in (lambda p, m: "A path.", lambda p, m: "", failing(None))]
    return got == ["ok", "empty_response", "failure"], f"valid/empty/exception -> {got}"


def t05():
    full = asyncio.run(core.collect_stream(core.fake_stream()))
    cut = asyncio.run(core.collect_stream(core.fake_stream(fail_after=2)))
    ok = full == ("ok", "Streaming works fine.") and cut == ("interrupted", "Streaming works ")
    return ok, f"full={full}, interrupted={cut}"


def t06():
    good = core.dispatch({"name": "count_words", "arguments": {"text": "red green blue"}})
    bad = core.dispatch({"name": "delete_files", "arguments": {}})
    return good == {"ok": True, "result": 3} and not bad["ok"], f"valid={good}, unknown={bad}"


def t07():
    got = [core.classify_error(s)[0] for s in (401, 429, 503)]
    expected = ["correct_configuration", "retry", "temporary_failure"]
    return got == expected, f"401/429/503 -> {got}"


def t08():
    try:
        core.load_config("openai", env={})
    except core.ConfigError as error:
        return True, str(error)
    return False, "no error raised"


TESTS = [
    ("T01", "Unknown provider and blank or oversized prompts are rejected", t01),
    ("T02", "Two histories stay isolated and capped at five turns", t02),
    ("T03", "Simulated failure is visible; no credentials in source", t03),
    ("T04", "Valid, empty and exception responses are handled", t04),
    ("T05", "Three chunks combine; interruption is reported", t05),
    ("T06", "Only the known tool call is accepted", t06),
    ("T07", "401, 429 and 503 are classified", t07),
    ("T08", "Missing credentials give a clear local error", t08),
]

if __name__ == "__main__":
    rows = []
    for test_id, expected, test in TESTS:
        try:
            passed, actual = test()
        except Exception as error:
            passed, actual = False, f"crashed: {type(error).__name__}: {error}"
        rows.append([test_id, expected, actual, "PASS" if passed else "FAIL"])
        print(test_id, rows[-1][3], "-", actual)
    with (HERE / "evaluation.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["test", "expected", "actual", "result"])
        writer.writerows(rows)
    raise SystemExit(any(row[3] == "FAIL" for row in rows))
