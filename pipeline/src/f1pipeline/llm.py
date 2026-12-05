"""Role runner: run an agent (prompt, output schema, tools) as one AI role and get validated JSON back.

Each role (research, research_facts, season_research, retriever, council_member, chair, writer) is a command line in `ai-roles.yaml`
(spec: "AI role config"; see `roles.py`): `call` renders the agent's role into argv, runs it, reads the answer the
role's way and validates it. Every call is logged to `llm_calls`; each role has its own concurrency limit and time budget.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import jsonschema

from f1pipeline import roles, storage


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
    retry_timeout: bool = False  # run a call killed for its time budget once more
    role: str = "council_member"  # the role in ai-roles.yaml this agent runs as (its command, model, tools, budget)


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


class Incomplete(str):
    """A check's error for an answer that is usable as it is: asked again, and kept if the retry is invalid."""


class InvalidOutput(Exception):
    """No JSON matching the agent's schema."""


class CallFailed(Exception):
    """The CLI crashed or hung; the step fails and can be retried."""


class TimedOut(CallFailed):
    """The call took over its role's time budget and was killed."""


# --- call log ----------------------------------------------------------------------------------------------------

def calls_log(conn, run_id: int | None = None) -> list[dict]:
    rows = conn.execute("SELECT * FROM llm_calls WHERE run_id IS ? ORDER BY id", (run_id,)) if run_id is not None else conn.execute("SELECT * FROM llm_calls ORDER BY id")
    return [dict(r) for r in rows]


# --- concurrency: one limit per role across every parallel call in the process ---------------------------------

_slots = threading.Condition()
_active: dict[str, int] = {}  # role -> calls in flight


@contextmanager
def _slot(role: str, limit: int):
    with _slots:
        _slots.wait_for(lambda: _active.get(role, 0) < limit)
        _active[role] = _active.get(role, 0) + 1
    try:
        yield
    finally:
        with _slots:
            _active[role] -= 1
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
        return NotLoggedIn(f"the AI CLI is not logged in ({text.strip()}): log in to it (Claude Code: run `claude auth login`), then resume the run")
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


# --- readers: (output, cost, the CLI's own duration in ms) from what the CLI wrote ---------------------------------

def _mcp(agent: Agent) -> dict:
    return {name: {"command": s["command"], "args": list(s.get("args", []))} for name, s in agent.mcp_servers.items()}


def _read_claude(stdout: str, out_file):
    """The --output-format json envelope: structured_output, else the JSON in result."""
    env = extract_json(stdout)
    if not isinstance(env, dict) or env.get("type") != "result":
        return env, None, None
    if env.get("is_error") or env.get("subtype") != "success":
        text = str(env.get("result") or "; ".join(env.get("errors") or []) or env.get("subtype"))
        raise classify(text, env.get("api_error_status")) or CallFailed(f"claude reported an error: {text}")
    output = env["structured_output"] if "structured_output" in env else extract_json(str(env.get("result", "")))
    return output, env.get("total_cost_usd"), env.get("duration_ms")


def _read_gemini(stdout: str, out_file):
    """`gemini --output-format json`: {"response": text} or {"error": {...}}."""
    env = extract_json(stdout)
    if not isinstance(env, dict) or not ({"response", "error"} & set(env)):
        return env, None, None
    if env.get("error"):
        text = json.dumps(env["error"])
        raise classify(text) or CallFailed(f"gemini reported an error: {text}")
    return extract_json(str(env.get("response") or "")), None, None


def _read_codex(stdout: str, out_file):
    """`codex exec --output-last-message FILE`: the final message is in the file."""
    return extract_json(out_file.read_text(encoding="utf-8") if out_file.exists() else stdout), None, None


def _read_opencode(stdout: str, out_file):
    """`opencode run --format json`: one JSON event per line; the answer is the last text event (plain stdout otherwise)."""
    events = [e for e in map(extract_json, stdout.splitlines()) if isinstance(e, dict)]
    for e in events:
        if e.get("type") == "error":
            raise classify(json.dumps(e)) or CallFailed(f"opencode reported an error: {json.dumps(e)}")
    texts = [str((e.get("part") or {}).get("text", "")) for e in events if e.get("type") == "text"]
    return extract_json(texts[-1] if texts else stdout), None, None


READERS = {"claude_json": _read_claude, "gemini_json": _read_gemini, "codex_file": _read_codex, "opencode_events": _read_opencode}
assert set(READERS) == set(roles.OUTPUTS)


# --- the one interface ------------------------------------------------------------------------------------------

def call(config, agent: Agent, subject: str, inputs, run_id: int | None = None, cwd=None):
    """Run agent on inputs as its role (agent.role in ai-roles.yaml) and return its output, validated against agent.schema.

    The role's schema mode decides whether the CLI gets the schema as a flag or in the prompt; either way our code
    validates it. Invalid output is retried once with the validation error appended; then InvalidOutput is raised, unless the first
    answer was only Incomplete: that one is returned. agent.retry_timeout: a TimedOut call runs once more.
    UsageLimit / Offline / NotLoggedIn / CallFailed are raised as they happen, without retrying. RolesError: bad roles file.
    cwd: the CLI's working directory (the run's round folder for roles that read it with file tools); default a neutral one.
    """
    role = roles.load(config.roles_path)[agent.role]
    prompt = f"{agent.prompt}\n\nInput:\n{json.dumps(inputs, separators=(',', ':'), ensure_ascii=False)}"
    if role["schema"] == "prompt":  # the CLI has no schema flag: ask for it in the prompt, our validator enforces it
        prompt += f"\n\nReply with only a JSON value matching this JSON Schema:\n{json.dumps(agent.schema)}"
    error = fallback = None

    def attempt(text):
        with _slot(role["name"], role["concurrency"]):
            return _attempt(config, role, agent, subject, text, run_id, cwd)

    for _ in range(2):
        text = prompt if error is None else f"{prompt}\n\nYour previous reply was rejected: {error}\nReply again with JSON that matches the schema."
        try:
            output = attempt(text)
        except TimedOut:
            if not agent.retry_timeout:
                raise
            output = attempt(text)
        try:
            jsonschema.validate(output, agent.schema)
            if not (error := agent.check and agent.check(output)):
                return output
            if isinstance(error, Incomplete):
                fallback = output
        except jsonschema.ValidationError as exc:
            where = "/".join(map(str, exc.absolute_path))
            error = "the reply contained no JSON" if output is None else exc.message + (f" at {where}" if where else "")
    if fallback is not None:
        return fallback
    raise InvalidOutput(f"{agent.name} output failed the schema after a retry: {error}")


def health_check(config, role: str) -> dict:
    """One tiny schema call through the role's command (Settings): {"ok": True, "output"} or {"ok": False, "error"}, never raises."""
    try:
        return {"ok": True, "output": call(config, Agent(TEST_AGENT.name, TEST_AGENT.prompt, TEST_AGENT.schema, role=role), "settings", {"say": "ok"})}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def last_check(conn, role: str) -> dict | None:
    """The role's latest health check as logged ({ok, at, error}), or None if it was never checked."""
    row = conn.execute("SELECT started_at, error FROM llm_calls WHERE agent = ? AND role = ? ORDER BY id DESC LIMIT 1", (TEST_AGENT.name, role)).fetchone()
    return None if row is None else {"ok": row["error"] is None, "at": row["started_at"], "error": row["error"]}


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


def _attempt(config, role, agent, subject, prompt, run_id, folder=None):
    cwd = config.data_dir / "agent_cwd"  # neutral cwd: the CLI must not pick up this repo's CLAUDE.md or .mcp.json
    cwd.mkdir(parents=True, exist_ok=True)
    tmp = cwd / f"call-{uuid.uuid4().hex}"
    schema_file, out_file = tmp.with_suffix(".schema.json"), tmp.with_suffix(".out")
    schema_file.write_text(json.dumps(agent.schema), encoding="utf-8")
    tools = list(dict.fromkeys([*role["tools"], *agent.tools]))
    servers = _mcp(agent)
    argv, env = roles.render(role, {
        "model": role["model"], "effort": role["effort"], "schema": json.dumps(agent.schema), "schema_file": str(schema_file),
        # a tool may carry a permission rule ("Read(./**)": inside the cwd only); {tools} takes the bare built-in names
        "tools": ",".join(dict.fromkeys(t.split("(")[0] for t in tools if not t.startswith("mcp__"))), "allowed_tools": ",".join(tools),
        "mcp_config": json.dumps({"mcpServers": servers}), "output_file": str(out_file), "prompt": prompt,
        "opencode_config": json.dumps({"$schema": "https://opencode.ai/config.json", "tools": {"webfetch": False},
                                       "mcp": {n: {"type": "local", "command": [s["command"], *s["args"]]} for n, s in servers.items()}}),
    })
    exe = config.commands.get(argv[0], [argv[0]])  # tests point an executable (claude, opencode, ...) at the fake AI CLI
    argv = [shutil.which(exe[0]) or exe[0], *exe[1:], *argv[1:]]
    on_stdin = "{prompt}" not in str(role["command"])
    name, model, timeout = role["name"], role["model"], role["time_budget"]
    started, t0 = datetime.now(UTC).isoformat(), time.monotonic()
    raw, cost, error, inner_ms = "", None, None, None
    try:
        with _procs_lock:  # registered under the lock, so a cancel either stops this launch or sees the process to kill
            if run_id in _interrupted:
                raise Interrupted("the run was cancelled")
            try:
                proc = subprocess.Popen(argv, stdin=subprocess.PIPE if on_stdin else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, cwd=folder or cwd, env={**os.environ, **env} if env else None)
            except FileNotFoundError:
                raise CallFailed(f"{exe[0]} not found: install it, or change roles.{name}.command in {config.roles_path.name}")
            _procs.setdefault(run_id, set()).add(proc)
        try:
            out, errb = proc.communicate(prompt.encode("utf-8") if on_stdin else None, timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise TimedOut(f"{name} ({role['preset']}) took over its {timeout:g}s time budget and was killed; retry the step")
        finally:
            with _procs_lock:
                _procs.get(run_id, set()).discard(proc)
        if run_id in _interrupted:
            raise Interrupted("the run was cancelled")
        raw = out.decode("utf-8", "replace")
        err = errb.decode("utf-8", "replace")
        output, cost, inner_ms = READERS[role["output"]](raw, out_file)
        if out_file.exists():  # the call log keeps the answer the CLI wrote to its output file too
            raw += "\n" + out_file.read_text(encoding="utf-8")
        if proc.returncode != 0 and output is None:
            raise classify(raw + "\n" + err) or CallFailed(f"{name} ({argv[0]}) exited {proc.returncode}: {(err or raw).strip()[-500:]}")
        return output
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        duration = round((time.monotonic() - t0) * 1000)
        schema_file.unlink(missing_ok=True)
        out_file.unlink(missing_ok=True)
        with storage.connect(config.db_path) as conn:
            conn.execute(
                "INSERT INTO llm_calls (run_id, agent, subject, provider, model, prompt_sha256, started_at, duration_ms, cost_usd, raw_output, error,"
                " role, command, startup_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, agent.name, subject, role["preset"], model, hashlib.sha256(prompt.encode()).hexdigest(), started,
                 duration, cost, raw, error, name, json.dumps([a if a != prompt else "{prompt}" for a in argv]),
                 # startup: wall time the CLI didn't account for (launch, login, plugins); unknown when it reports no duration
                 None if inner_ms is None else max(0, duration - round(inner_ms))),
            )
