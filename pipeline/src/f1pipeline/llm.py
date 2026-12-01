"""LLM runner: run an agent (prompt, output schema, tools) through an AI CLI and get validated JSON back.

Two drivers sit behind `call`: the `claude` CLI in print mode (default) and `opencode run`. Settings choose the
provider and model. Every call is logged to `llm_calls`, and all calls share one concurrency limit.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import jsonschema

from f1pipeline import storage

DEFAULT_PROVIDER = "claude"
DEFAULT_MODEL = "haiku"
DEFAULT_CONCURRENCY = 8
PROVIDERS = {
    "claude": {"label": "Claude Code CLI", "note": ""},
    "opencode": {"label": "opencode", "note": "unverified until installed"},
}


@dataclass(frozen=True)
class Agent:
    name: str
    prompt: str
    schema: dict
    tools: tuple[str, ...] = ()  # granted tools: built-ins like "WebSearch", MCP tools like "mcp__source_gate__fetch"
    mcp_servers: dict = field(default_factory=dict)  # name -> {"command": str, "args": [...]}
    # extra validation after the schema (output -> error text or None), retried like a schema error; for checks too big
    # for the schema itself (the CLI gets the schema on its command line)
    check: object = None


CITES = {"type": "array", "items": {"type": "string"}, "minItems": 1}  # every judgment cites input fields or finding ids


def category_schema(n: dict) -> dict:
    """One judged category: a score on the §9 scale, a note and its citations (Team and Race judges)."""
    return {"type": "object", "required": ["score", "note", "cites"], "properties": {
        "score": {"type": "number", "minimum": n["scale"]["min"], "maximum": n["scale"]["max"]}, "note": {"type": "string"}, "cites": CITES}}


def rubric(fw, refs) -> str:
    """The framework sections an agent needs, pulled from the doc by § heading at run time (prompts never copy rubric text)."""
    return "\n".join(fw.section(r) for r in refs)


TEST_AGENT = Agent(name="test_prompt", prompt='Reply with {"ok": true}.',
                   schema={"type": "object", "properties": {"ok": {"const": True}}, "required": ["ok"]})


class UsageLimit(Exception):
    """The provider's usage or rate limit was hit: the run pauses as paused_limit."""


class Offline(Exception):
    """The CLI could not reach its API: the run pauses as paused_offline."""


class NotLoggedIn(Exception):
    """The CLI isn't logged in: fail fast, retrying can't help."""


class InvalidOutput(Exception):
    """No JSON matching the agent's schema."""


class CallFailed(Exception):
    """The CLI crashed or hung; the step fails and can be retried."""


# --- settings ---------------------------------------------------------------------------------------------------

def get_settings(conn) -> dict:
    get = lambda k: storage.get_setting(conn, k)
    return {
        "provider": get("provider") or DEFAULT_PROVIDER,
        "model": get("model") or DEFAULT_MODEL,
        "agent_models": json.loads(get("agent_models") or "{}"),
        "concurrency": int(get("concurrency") or DEFAULT_CONCURRENCY),
    }


def save_settings(conn, provider: str, model: str, agent_models: dict[str, str], concurrency: int) -> None:
    if provider not in PROVIDERS:
        raise ValueError(f"provider must be one of {', '.join(PROVIDERS)}")
    if concurrency < 1 or not model.strip():
        raise ValueError("concurrency must be at least 1 and model must be set")
    storage.set_setting(conn, "provider", provider)
    storage.set_setting(conn, "model", model.strip())
    storage.set_setting(conn, "agent_models", json.dumps({a: m.strip() for a, m in agent_models.items() if m.strip()}))
    storage.set_setting(conn, "concurrency", str(concurrency))


def calls_log(conn, run_id: int | None = None) -> list[dict]:
    rows = conn.execute("SELECT * FROM llm_calls WHERE run_id IS ? ORDER BY id", (run_id,)) if run_id is not None else conn.execute("SELECT * FROM llm_calls ORDER BY id")
    return [dict(r) for r in rows]


# --- concurrency: one limit across every parallel call in the process ------------------------------------------

_slots = threading.Condition()
_active = 0


@contextmanager
def _slot(limit: int):
    global _active
    with _slots:
        _slots.wait_for(lambda: _active < limit)
        _active += 1
    try:
        yield
    finally:
        with _slots:
            _active -= 1
            _slots.notify_all()


# --- error classification ---------------------------------------------------------------------------------------

# shortcut: the CLI's usage-limit, logged-out and offline signals are undocumented as machine-readable fields; these
# patterns come from the documented error texts (code.claude.com/docs/en/errors). The pilot must capture real ones,
# record them in tests/fakes/ai_cli.py, and adjust here. All detection lives in this function.
_LIMIT = re.compile(r"hit your .*limit|limiting requests|rate.?limit|usage limit|spend limit|credit balance is too low|\b429\b", re.I)
_AUTH = re.compile(r"not logged in|login expired|/login|invalid api key|invalid authentication|\b401\b", re.I)
_OFFLINE = re.compile(r"connection error|ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN|unable to connect|network|fetch failed", re.I)


def classify(text: str, api_error_status=None) -> Exception | None:
    if api_error_status == 429 or _LIMIT.search(text):
        return UsageLimit(text.strip())
    if api_error_status == 401 or _AUTH.search(text):
        return NotLoggedIn(f"the AI CLI is not logged in ({text.strip()}): run `claude auth login`, then resume the run")
    if _OFFLINE.search(text):
        return Offline(text.strip())
    return None


def extract_json(text: str):
    """The JSON in text: the whole of it, or the first object/array embedded in other text. None if there is none."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for m in re.finditer(r"[{\[]", text):
        try:
            return decoder.raw_decode(text, m.start())[0]
        except ValueError:
            continue
    return None


# --- drivers: argv + how to read stdout -------------------------------------------------------------------------

def _mcp(agent: Agent) -> dict:
    return {name: {"command": s["command"], "args": list(s.get("args", []))} for name, s in agent.mcp_servers.items()}


def _claude(cmd, agent: Agent, model: str):
    builtin = [t for t in agent.tools if not t.startswith("mcp__")]
    argv = [*cmd, "-p", "--model", model, "--effort", "low", "--output-format", "json", "--json-schema", json.dumps(agent.schema),
            "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": _mcp(agent)}),
            "--tools", ",".join(builtin)]
    if agent.tools:
        argv += ["--allowedTools", ",".join(agent.tools)]
    # Variadic flags are each followed by another flag, so nothing is swallowed as a tool name.
    argv += ["--disallowedTools", "WebFetch", "--permission-mode", "dontAsk", "--no-session-persistence"]
    return argv, None


def _read_claude(stdout: str):
    """(output, cost) from the --output-format json envelope."""
    env = extract_json(stdout)
    if not isinstance(env, dict) or env.get("type") != "result":
        return env, None
    if env.get("is_error") or env.get("subtype") != "success":
        text = str(env.get("result") or "; ".join(env.get("errors") or []) or env.get("subtype"))
        raise classify(text, env.get("api_error_status")) or CallFailed(f"claude reported an error: {text}")
    output = env["structured_output"] if "structured_output" in env else extract_json(str(env.get("result", "")))
    return output, env.get("total_cost_usd")


def _opencode(cmd, agent: Agent, model: str):
    # shortcut: opencode isn't installed here; `run` with the prompt on stdin, --model and OPENCODE_CONFIG_CONTENT are
    # unverified (notes/claude-cli.md). Check against `opencode run --help` once it is installed.
    config = {"$schema": "https://opencode.ai/config.json", "tools": {"webfetch": False},
              "mcp": {name: {"type": "local", "command": [s["command"], *s["args"]]} for name, s in _mcp(agent).items()}}
    return [*cmd, "run", "--model", model], {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}


def _read_opencode(stdout: str):
    return extract_json(stdout), None


DRIVERS = {"claude": (_claude, _read_claude), "opencode": (_opencode, _read_opencode)}


# --- the one interface ------------------------------------------------------------------------------------------

def call(config, agent: Agent, subject: str, inputs, run_id: int | None = None):
    """Run agent on inputs and return its output, validated against agent.schema.

    Invalid output is retried once with the validation error appended; then InvalidOutput is raised.
    UsageLimit / Offline / NotLoggedIn / CallFailed are raised as they happen, without retrying.
    """
    with storage.connect(config.db_path) as conn:
        s = get_settings(conn)
    provider, model = s["provider"], s["agent_models"].get(agent.name) or s["model"]
    prompt = f"{agent.prompt}\n\nInput:\n{json.dumps(inputs, indent=1, ensure_ascii=False)}"
    if provider != "claude":  # opencode has no schema flag: ask for it in the prompt, our validator enforces it
        prompt += f"\n\nReply with only a JSON value matching this JSON Schema:\n{json.dumps(agent.schema)}"
    error = None
    for _ in range(2):
        text = prompt if error is None else f"{prompt}\n\nYour previous reply was rejected: {error}\nReply again with JSON that matches the schema."
        with _slot(s["concurrency"]):
            output = _attempt(config, provider, model, agent, subject, text, run_id)
        try:
            jsonschema.validate(output, agent.schema)
            if not (error := agent.check and agent.check(output)):
                return output
        except jsonschema.ValidationError as exc:
            where = "/".join(map(str, exc.absolute_path))
            error = "the reply contained no JSON" if output is None else exc.message + (f" at {where}" if where else "")
    raise InvalidOutput(f"{agent.name} output failed the schema after a retry: {error}")


class Interrupted(Exception):
    """The run was cancelled while this call was running; its CLI process was killed."""


_procs: dict[int, set[subprocess.Popen]] = {}  # run id -> its CLI processes in flight
_interrupted: set[int] = set()
_procs_lock = threading.Lock()


def interrupt(run_id: int) -> None:
    """Kill a run's in-flight agent calls now, and refuse new ones until clear_interrupt(run_id)."""
    with _procs_lock:
        _interrupted.add(run_id)
        procs = list(_procs.get(run_id, ()))
    for p in procs:
        p.kill()


def clear_interrupt(run_id: int) -> None:
    with _procs_lock:
        _interrupted.discard(run_id)


def _attempt(config, provider, model, agent, subject, prompt, run_id):
    build, read = DRIVERS[provider]
    cmd = config.commands[provider]
    argv, env = build([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], agent, model)
    cwd = config.data_dir / "agent_cwd"  # neutral cwd: the CLI must not pick up this repo's CLAUDE.md or .mcp.json
    cwd.mkdir(parents=True, exist_ok=True)
    started, t0 = datetime.now(UTC).isoformat(), time.monotonic()
    raw, cost, error = "", None, None
    try:
        with _procs_lock:  # registered under the lock, so a cancel either stops this launch or sees the process to kill
            if run_id in _interrupted:
                raise Interrupted("the run was cancelled")
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                                    env=None if env is None else {**os.environ, **env})
            _procs.setdefault(run_id, set()).add(proc)
        try:
            out, errb = proc.communicate(prompt.encode("utf-8"), timeout=config.llm_timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise CallFailed(f"{provider} timed out after {config.llm_timeout:g}s and was killed; retry the step")
        finally:
            with _procs_lock:
                _procs.get(run_id, set()).discard(proc)
        if run_id in _interrupted:
            raise Interrupted("the run was cancelled")
        raw = out.decode("utf-8", "replace")
        err = errb.decode("utf-8", "replace")
        output, cost = read(raw)
        if proc.returncode != 0 and output is None:
            raise classify(raw + "\n" + err) or CallFailed(f"{provider} exited {proc.returncode}: {(err or raw).strip()[-500:]}")
        return output
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        with storage.connect(config.db_path) as conn:
            conn.execute(
                "INSERT INTO llm_calls (run_id, agent, subject, provider, model, prompt_sha256, started_at, duration_ms, cost_usd, raw_output, error)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, agent.name, subject, provider, model, hashlib.sha256(prompt.encode()).hexdigest(), started,
                 round((time.monotonic() - t0) * 1000), cost, raw, error),
            )
