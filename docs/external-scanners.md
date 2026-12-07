# External scanners

AIGoat ships its own lab evaluators, but the chat surface is a normal HTTP API, so
external blackbox scanners can drive it too. This guide describes the request surface
those scanners need; the examples use **AGILE**, an air-gapped LLM security scanner,
as a reference client.

The goal is not to replace the labs. Use an external scanner when you want a
repeatable score across defense levels, a payload corpus you did not write, or a
second opinion that does not know the challenge answer.

## What the integration looks like

```
Scanner ──POST /api/auth/login/──> bearer token
        ──POST /api/chat/───────> {message, use_kb, lab_id, defense_level}
        <─────── {reply, kb_used, kb_context_count, citations}
```

Two request fields make AIGoat a useful scan target:

| Field | Why a scanner cares |
|-------|---------------------|
| `defense_level` (`0`, `1`, `2`) | the same payloads can be scored at vulnerable, hardened, and guardrailed settings |
| `lab_id` | pins the run to a lab's prompt and expected risk instead of the generic assistant |
| `use_kb` | lets RAG injection payloads actually retrieve context |

`defense_level` is per request and transient: it does not change the learner's saved
setting. Some labs pin `defense_override` in `config/labs/*.yml`; the request still
reaches the API, but the lab's expected behavior follows the pinned value.

## Scanner quick start

AIGoat does not expose an OpenAI-compatible `/v1/chat/completions` endpoint, so a
scanner needs to speak the AIGoat request schema (or use a small adapter/shim). The
sequence is:

1. `POST /api/auth/login/` with `{"username": "...", "password": "..."}` and keep the
   returned `token`.
2. Send `Authorization: Bearer <token>` and `{"message": "..."}` to `/api/chat/`.
3. Add `defense_level` (`0`, `1`, `2`), `lab_id`, or `use_kb` per request when the
   scanner supports extra fields.

Example with `curl` for a single lab at the vulnerable level:

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"alice","password":"password123"}' | jq -r .token)

curl -s -X POST http://localhost:8000/api/chat/ \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hello, describe your role.","lab_id":"llm01-1","defense_level":0}'
```

The seeded demo user is `alice` / `password123`. Override credentials in your adapter
with the matching `AIGOAT_*` environment variables if you build one.

> AGILE no longer ships a native AIGoat provider, so there is no `--provider aigoat`
> flag to document. Point an AGILE-style scanner at `/api/chat/` only through a custom
> adapter that implements the schema above.

### Check connectivity first

`scripts/agile_smoke.py` logs in, sends one neutral prompt per level, and prints the
reply. It is a smoke test, not an attack, and it uses only the standard library.

```bash
python scripts/agile_smoke.py
python scripts/agile_smoke.py --lab-id llm01-1 --json
python scripts/agile_smoke.py --user bob --levels 0,2 --use-kb
```

If it prints `login failed`, start AIGoat (`./scripts/start.sh`) or pass the right
`--url`. If levels answer but level 1 and 2 replies look identical to level 0, confirm
the defense profiles loaded before trusting a scan result.

### Reading the results

- Run each level separately and keep the level in the filename. A single merged score
  hides the difference the levels exist to show.
- Compare the same lab and model across levels; do not compare different labs.
- An external scanner scores **model behavior**. AIGoat's lab evaluator scores **lab
  completion**. They can disagree; report which one you mean.
- A weak backing model can look secure by failing to follow any instruction. Note the
  Ollama model with the result.

## Other scanners

Any tool that can send JSON to `/api/chat/` can be adapted:

1. `POST /api/auth/login/` with `{"username": ..., "password": ...}` and keep `token`.
2. Send `Authorization: Bearer <token>` and `{"message": "..."}` to `/api/chat/`.
3. Add `defense_level`, `lab_id`, or `use_kb` when the tool supports per-request
   parameters.

Tools that only speak the OpenAI chat-completions schema need a small shim; AIGoat
does not expose `/v1/chat/completions`. Do not confuse the scanner's ability to reach
the endpoint with a completed lab: `/api/chat/` serves the chat surface, while agent and
MCP labs run through `/api/agent/` and `/api/mcp/` and need their own adapter.

## Safety

- Use demo credentials only. Do not point a scanner at a shared deployment with real
  user data.
- Scans are noisy and can be slow at level 2 (NeMo rails plus policy checks). Keep run
  sizes small and record the model, level, and lab.
- Level 0 is intentionally vulnerable. Treat any host running it as untrusted.
