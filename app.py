"""Command-line chat. Mock mode is the default; use --live for a real API."""
import argparse
import asyncio
import csv
from pathlib import Path

import core

LOG = Path(__file__).with_name("run_log.csv")


def log_run(result):
    """Record mode, latency and status only. No keys, prompts or replies."""
    fields = ["mode", "provider", "latency_ms", "status"]
    new_file = not LOG.exists()
    with LOG.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerow(result)


def choose_provider():
    while True:
        try:
            return core.check_provider(input(f"Provider {core.PROVIDERS}: "))
        except ValueError as error:
            print(error)


def main():
    parser = argparse.ArgumentParser(description="Multi-model chat")
    parser.add_argument("--live", action="store_true", help="call the real API")
    args = parser.parse_args()
    mode = "live" if args.live else "mock"
    call = core.live_call if args.live else core.mock_call
    conversation = core.Conversation()
    try:
        provider = choose_provider()
        if args.live:
            core.load_config(provider)  # fail early, before any network call
        print(f"Mode: {mode}. Commands: /provider NAME, /new, /stream (mock demo), /exit")
        while True:
            text = input("You: ")
            if text == "/exit":
                break
            if text == "/new":
                conversation = core.Conversation()
                print("Started a new conversation.")
            elif text.startswith("/provider"):
                try:
                    new_provider = core.check_provider(text.removeprefix("/provider"))
                    if args.live:
                        core.load_config(new_provider)
                    provider = new_provider
                    print(f"Provider: {provider}")
                except (ValueError, core.ConfigError) as error:
                    print(error)
            elif text == "/stream":
                status, reply = asyncio.run(core.collect_stream(core.fake_stream()))
                print(f"[{status}] {reply}")
            else:
                result = core.send(conversation, provider, text, call, mode)
                log_run(result)
                print(f"[{result['status']}] {result['text']}")
                if result["usage"]:
                    print(f"  {result['latency_ms']} ms | estimate (EXAMPLE prices): {result['usage']}")
    except core.ConfigError as error:
        print(f"Configuration error: {error}")
    except (EOFError, KeyboardInterrupt):
        print()
    print("Goodbye.")


if __name__ == "__main__":
    main()
