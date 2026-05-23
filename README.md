# OpenClaw on Jetson Orin Nano Super — Install + PoC notes

Source tutorial: https://www.jetson-ai-lab.com/tutorials/openclaw/  (Path A)

## What was installed

| Component | Version / location |
| --- | --- |
| Jetson | Orin Nano 8GB Super Developer Kit (L4T R36.5.0) |
| Swap | `/var/swapfile` 16G (file-backed) + 3.7GiB zram |
| Ollama | 0.24.0 (systemd, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_KEEP_ALIVE=1h`) |
| Model | `qwen3.5:2b` (Q8_0, 2.7 GB on disk, 4.5–4.7 GB resident, 40% CPU / 60% GPU split) |
| Node.js | v26.0.0 (linuxbrew, already present — tutorial only requires ≥22) |
| OpenClaw | `2026.5.20 (e510042)` installed via `npm install -g openclaw@latest` (no sudo, brew prefix) |
| Config | `~/.openclaw/openclaw.json` (Ollama provider, gateway port 19000, token `my-jetson-nano-token`, tools profile `minimal`) |
| Gateway | systemd user unit `openclaw-gateway.service`, transient |

## PoC results

Tool-calling smoke test (direct Ollama):

```
curl http://localhost:11434/api/chat ... tools=[get_weather] -> model emitted
tool_calls: [{ name: "get_weather", arguments: { city: "Madrid" } }]  ✓
```

OpenClaw inference (`openclaw infer model run`):

| Prompt | Result | Notes |
| --- | --- | --- |
| "Reply: pong" | "Pong! Ready for another round?" | ✓ |
| Sheep math (17 sheep, all but 9 die) | "9" | ✓ correct |
| List 3 weather-check cities | New York / London / ... | ✓ |
| Memory snippet ack | timeout (>300s) | ✗ memory-bound |
| Recall name/city/dog | timeout (>300s) | ✗ memory-bound |
| 4-line robot poem | timeout (>300s) | ✗ memory-bound |

Gateway responds on http://127.0.0.1:19000 (Control UI HTML served).

## Files in this repo

- `01-sudo-bootstrap.sh` — idempotent root setup (swap + Ollama + systemd override + linger).
  Run once with `sudo bash 01-sudo-bootstrap.sh`.
- `02-poc-bench.py` — 5-prompt benchmark using `openclaw infer model run --json`.

## Daily ops

```bash
# Gateway lifecycle (user systemd)
systemctl --user status   openclaw-gateway
systemctl --user stop     openclaw-gateway
systemctl --user start    openclaw-gateway   # will fail; use systemd-run line below for transient unit

# Re-create the transient unit (PATH must be injected for brew-installed node)
systemd-run --user --unit=openclaw-gateway \
  --setenv=PATH=/home/linuxbrew/.linuxbrew/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  --setenv=NODE_COMPILE_CACHE=/var/tmp/openclaw-compile-cache \
  --setenv=OPENCLAW_NO_RESPAWN=1 \
  /home/linuxbrew/.linuxbrew/bin/openclaw gateway run

# Probes
openclaw health
openclaw channels status --probe
openclaw doctor
journalctl --user -u openclaw-gateway --no-pager -n 100

# One-shot inference (works reliably)
openclaw infer model run --model ollama/qwen3.5:2b --prompt "Hello"

# Ollama state
ollama ps
ollama list
```

## Known issues on this Orin Nano 8GB

1. **`openclaw agent --json` raises `EmbeddedAttemptSessionTakeoverError`** in 2026.5.20.
   The CLI and the gateway race on the session jsonl file. The reply *is* produced
   (visible in `~/.openclaw/agents/main/sessions/*.jsonl`) but the CLI exits with
   an error and emits no stdout — which breaks the upstream `endurance-test.py`.
   Workaround: use `openclaw infer model run` instead (no session, no race).

2. **8GB RAM is the bottleneck.** With the gateway up *and* a per-prompt
   `openclaw infer` subprocess loading 480MB of node, RAM goes to ~110 MiB free
   and the system swaps heavily. Cold prompts then take 100–300s and frequently
   time out. The tutorial's quoted "~20 tok/s, first-warm ~3s" requires no other
   user load — close the Control UI and any extra openclaw processes when
   benchmarking, and stop the gateway entirely if running `infer` standalone.

3. **systemd `--user` PATH is minimal.** Because openclaw lives under
   `/home/linuxbrew/.linuxbrew/bin` and its shebang is `#!/usr/bin/env node`,
   the unit must inject `PATH` (and ideally call `node` directly). Plain
   `systemd-run --user --unit=openclaw-gateway openclaw gateway run` exits 127.
