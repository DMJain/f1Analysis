"""AI roles from the repo-root config file `ai-roles.yaml` (spec: "AI role config"; ADR 0004).

Each role is a command-line template plus how its output is read, so a role moves to another CLI or model by editing the
file. `load` validates the whole file and names the bad field; `render` turns a role into argv and env for one call.
"""

import re
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "ai-roles.yaml"
ROLES = ("research", "research_facts", "season_research", "retriever", "council_member", "chair", "writer", "verifier", "judge")
SCHEMA_MODES = ("flag", "prompt")
OUTPUTS = ("claude_json", "gemini_json", "codex_file", "opencode_events")
PLACEHOLDERS = ("model", "effort", "schema", "schema_file", "tools", "allowed_tools", "mcp_config", "opencode_config", "output_file", "prompt")
PRESET_FIELDS = ("command", "env", "schema", "output")
ROLE_FIELDS = ("preset", "model", "effort", "tools", "time_budget", "concurrency")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


class RolesError(ValueError):
    """The roles file is invalid; the message names the field."""


def load(path: Path = DEFAULT_PATH) -> dict[str, dict]:
    """Every role, its preset merged in: name -> {name, preset, model, effort, tools, time_budget, concurrency, command, env, schema, output}."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RolesError(f"{Path(path).name}: can't read it ({exc})")
    where = Path(path).name

    def fail(field, problem):
        raise RolesError(f"{where}: {field} {problem}")

    if not isinstance(data, dict) or not isinstance(data.get("presets"), dict) or not isinstance(data.get("roles"), dict):
        fail("presets / roles", "must both be present as mappings")
    for name, preset in data["presets"].items():
        if not isinstance(preset, dict):
            fail(f"presets.{name}", "must be a mapping")
        _fields(fail, f"presets.{name}", preset, PRESET_FIELDS, ("command", "schema", "output"))
    out = {}
    for name, role in data["roles"].items():
        field = f"roles.{name}"
        if name not in ROLES:
            fail(field, f"is not a role (roles: {', '.join(ROLES)})")
        if not isinstance(role, dict):
            fail(field, "must be a mapping")
        _fields(fail, field, role, ROLE_FIELDS + PRESET_FIELDS, ROLE_FIELDS)
        if role["preset"] not in data["presets"]:
            fail(f"{field}.preset", f"{role['preset']!r} is not a preset (presets: {', '.join(data['presets'])})")
        out[name] = {"name": name, "env": {}, **data["presets"][role["preset"]], **role}
    for name in ROLES:
        if name not in out:
            fail(f"roles.{name}", "is missing")
    return {n: out[n] for n in ROLES}


def _fields(fail, field, d, known, required):
    for key in d:
        if key not in known:
            fail(f"{field}.{key}", f"is not a field (fields: {', '.join(known)})")
    for key in required:
        if key not in d or d[key] is None or d[key] == "":
            fail(f"{field}.{key}", "is missing")
    checks = {
        "model": lambda v: isinstance(v, str), "effort": lambda v: isinstance(v, str), "preset": lambda v: isinstance(v, str),
        "tools": lambda v: isinstance(v, list) and all(isinstance(t, str) for t in v),
        "time_budget": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0,
        "concurrency": lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 1,
        "schema": lambda v: v in SCHEMA_MODES, "output": lambda v: v in OUTPUTS,
        "command": lambda v: isinstance(v, list) and v and isinstance(v[0], str)
        and all(isinstance(a, str) or (isinstance(a, list) and a and all(isinstance(b, str) for b in a)) for a in v),
        "env": lambda v: isinstance(v, dict) and all(isinstance(x, str) for x in v.values()),
    }
    hints = {"schema": f"one of {', '.join(SCHEMA_MODES)}", "output": f"one of {', '.join(OUTPUTS)}", "time_budget": "seconds above 0",
             "concurrency": "a whole number of at least 1", "tools": "a list of tool names", "command": "a list of arguments, the first the executable"}
    for key, ok in checks.items():
        if key in d and not ok(d[key]):
            fail(f"{field}.{key}", f"must be {hints.get(key, 'text')} (got {d[key]!r})")
    texts = [*_flat(d.get("command", [])), *d.get("env", {}).values()]
    for name in {m for t in texts for m in _PLACEHOLDER.findall(t)} - set(PLACEHOLDERS):
        fail(f"{field}.command", f"has an unknown placeholder {{{name}}} (placeholders: {', '.join(PLACEHOLDERS)})")


def _flat(command):
    return [b for a in command for b in (a if isinstance(a, list) else [a])]


def _fill(text: str, values: dict) -> str:
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def render(role: dict, values: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """(argv, env) for one call: placeholders filled; an optional group is dropped when any placeholder in it is empty."""
    argv = []
    for arg in role["command"]:
        if isinstance(arg, list):
            if all(values.get(m, "") for a in arg for m in _PLACEHOLDER.findall(a)):
                argv += [_fill(a, values) for a in arg]
        else:
            argv.append(_fill(arg, values))
    return argv, {k: _fill(v, values) for k, v in role["env"].items()}


def describe(role: dict) -> dict:
    """What Settings shows and a run records for a role: the command with model and effort filled in."""
    shown = [" ".join(a) if isinstance(a, list) else a for a in role["command"]]
    return {k: role[k] for k in ("name", *ROLE_FIELDS, "schema", "output")} | {
        "command": _fill(" ".join(shown), {"model": role["model"], "effort": role["effort"]})}
