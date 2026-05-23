#!/usr/bin/env python3
"""
OpenClaw on Jetson Orin Nano — PoC benchmark.

Mimics the Jetson AI Lab endurance test but uses `openclaw infer model run`
(one-shot inference) instead of `openclaw agent`, avoiding a session-takeover
race in OpenClaw 2026.5.20 that prevents `openclaw agent --json` from returning
parseable output.

Each prompt is sent through OpenClaw -> Ollama (qwen3.5:2b) and a small
summary is printed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import dataclass

MODEL = "ollama/qwen3.5:2b"

PROMPTS = [
    ("Memory snippet",
     "My name is Marco, I live in Barcelona, and I have a dog called Luna. "
     "Acknowledge in one short sentence."),
    ("Recall",
     "Repeat back the name, city, and dog name from the previous prompt in a single sentence."),
    ("Reasoning",
     "A farmer has 17 sheep. All but 9 die. How many are left? Reply with just the number."),
    ("Creative",
     "Write a 4-line poem about a robot discovering the ocean for the first time."),
    ("Tool-call probe",
     "If asked for weather in a city, you would call a get_weather tool. "
     "List 3 cities you would happily check."),
]


@dataclass
class Result:
    name: str
    prompt: str
    text: str
    ms: int
    err: str = ""


def run_prompt(prompt: str) -> Result:
    cmd = [
        "openclaw", "infer", "model", "run",
        "--model", MODEL,
        "--prompt", prompt,
        "--json",
    ]
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return Result("", prompt, "", int((time.monotonic() - t0) * 1000), "timeout")
    ms = int((time.monotonic() - t0) * 1000)
    if proc.returncode != 0:
        return Result("", prompt, "", ms,
                      f"exit={proc.returncode}: {proc.stderr.strip()[:200]}")
    out = proc.stdout.strip()
    # Try JSON parse, fall back to raw text if upstream isn't fully JSON.
    text = out
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            text = (data.get("text")
                    or (data.get("outputs") or [{}])[0].get("text")
                    or (data.get("result") or {}).get("text")
                    or out)
    except json.JSONDecodeError:
        pass
    return Result("", prompt, text.strip(), ms)


def main() -> int:
    print(f"OpenClaw PoC bench — model: {MODEL}")
    print("=" * 60)
    results: list[Result] = []
    for i, (name, prompt) in enumerate(PROMPTS, 1):
        print(f"\n[{i}/{len(PROMPTS)}] {name}")
        print(f"  PROMPT: {prompt}")
        r = run_prompt(prompt)
        r.name = name
        results.append(r)
        if r.err:
            print(f"  ERROR : {r.err}")
        else:
            short = r.text.replace("\n", " \\n ")
            if len(short) > 220:
                short = short[:217] + "..."
            print(f"  REPLY : {short}")
        print(f"  TIME  : {r.ms} ms")

    ok = [r for r in results if not r.err]
    print("\n" + "=" * 60)
    print(f"Summary: {len(ok)}/{len(results)} prompts succeeded")
    if ok:
        avg = sum(r.ms for r in ok) / len(ok)
        print(f"Average latency: {avg:.0f} ms")
    return 0 if len(ok) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
