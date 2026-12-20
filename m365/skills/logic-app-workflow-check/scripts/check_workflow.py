"""Check an Azure Logic Apps workflow definition before anyone deploys it.

Usage: python check_workflow.py FILE [--hosting consumption|standard]

FILE is JSON in any of the usual shapes: a bare definition, the portal code view
({"definition": ..., "parameters": ...}), a Standard workflow.json ({"definition": ..., "kind": ...}),
an ARM resource ({"properties": {"definition": ...}}) or an ARM template holding one
Microsoft.Logic/workflows resource. Checks structure, run-after edges, expressions and the names
they reference, loops, variables, connections, parameters, secrets and secure inputs and outputs,
against the limits and rules in references/workflow-rules.json.

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when the file cannot be read.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inputs import InputError, emit, load_json, read_text  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
RULES = json.loads((REFS / "workflow-rules.json").read_text(encoding="utf-8"))
LIMITS = {k: v["value"] for k, v in RULES["limits"].items()}
QUOTES = RULES["quotes"]
FUNCTIONS = {f.lower(): f for f in RULES["functions"]}
MUTATORS = {
    "SetVariable",
    "AppendToArrayVariable",
    "AppendToStringVariable",
    "IncrementVariable",
    "DecrementVariable",
}
SECRET_NAME = re.compile(
    r"(password|passwd|secret|apikey|api_key|token|credential|connectionstring|"
    r"connection_string|accountkey|privatekey|clientsecret|pfx)",
    re.I,
)
SECRET_HEADERS = {"authorization", "ocp-apim-subscription-key", "x-functions-key", "api-key", "x-api-key"}
LITERAL_SECRET = re.compile(
    r"AccountKey=|SharedAccessSignature=|[?&]sig=[^&\s']+|[?&]code=[^&\s']+|"
    r"Bearer\s+ey[\w-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----",
    re.I,
)
# A key or variable whose value is a credential: password, client_secret, adminPassword, x-api-key.
SECRET_KEY = re.compile(
    r"^[a-z0-9_-]*?(password|passwd|pwd|passphrase|secret|api[_-]?key|access[_-]?key|account[_-]?key|"
    r"shared[_-]?key|token|connection[_-]?string|private[_-]?key)$",
    re.I,
)
# Tokens that page through results, not credentials.
PAGING_TOKEN = re.compile(r"^(next|nextpage|continuation|page|skip|sync|delta|resume)[_-]?token$", re.I)
# A credential written into a query or a form body: ?password=..., &client_secret=...
FORM_SECRET = re.compile(
    r"(?:^|[?&;\s])(password|passwd|pwd|client_secret|clientsecret|secret|api[_-]?key|access_token|"
    r"refresh_token|token)=([^&;\s#]+)",
    re.I,
)
REFERENCE_FUNCTIONS = {
    "body",
    "outputs",
    "actions",
    "result",
    "items",
    "iterationindexes",
    "variables",
    "parameters",
}
SECURE_PARAMETER_TYPES = ("securestring", "secureobject")


def as_types(names: list[str]) -> set[str]:
    """Microsoft's display names (Append to array variable) as types (appendtoarrayvariable)."""
    return {n.replace(" ", "").lower() for n in names}


SECURE_UNSUPPORTED = {k: as_types(v) for k, v in RULES["secure_unsupported"].items()}


def quote(rule: str) -> str:
    return f' [{rule}: "{QUOTES[rule]["quote"]}"]'


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        line = f"{level} {where}: {message}"
        if line not in self.lines[level]:
            self.lines[level].append(line)

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                emit(line)
        emit("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


@dataclass
class Node:
    """A trigger or an action, where it sits, and the actions that enclose it (outermost first)."""

    name: str
    body: dict
    path: str
    container: str
    depth: int
    ancestors: list = field(default_factory=list)

    @property
    def type(self) -> str:
        return str(self.body.get("type", ""))

    def inputs(self) -> dict:
        return self.body["inputs"] if isinstance(self.body.get("inputs"), dict) else {}

    def secured(self) -> list:
        props = sub(self.body, "runtimeConfiguration", "secureData").get("properties", [])
        return props if isinstance(props, list) else []

    def repetitions(self):
        return sub(self.body, "runtimeConfiguration", "concurrency").get("repetitions")

    def run_after(self) -> dict:
        value = self.body.get("runAfter")
        return value if isinstance(value, dict) else {}


def sub(value, *keys) -> dict:
    """value[k1][k2]... when every step is an object, otherwise {}."""
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


# ---------------------------------------------------------------- reading


def load(path: Path, report: Report):
    duplicates: list[str] = []

    def pairs(items):
        seen = {}
        for key, value in items:
            if key in seen:
                duplicates.append(key)
            seen[key] = value
        return seen

    data = load_json(read_text(path), object_pairs_hook=pairs)
    for key in duplicates:
        report.add("FAIL", "file", f"the key {key!r} appears twice in one object: JSON keeps only the last")
    return data


def unwrap(data: dict) -> tuple[dict, dict | None, str, str | None]:
    """(definition, parameter values or None, shape, hosting worked out from the shape).

    A Standard workflow.json gives its kind as the hosting: "stateful" or "stateless".
    """
    if isinstance(data.get("resources"), list):
        for resource in data["resources"]:
            if (
                isinstance(resource, dict)
                and str(resource.get("type", "")).lower() == "microsoft.logic/workflows"
            ):
                props = sub(resource, "properties")
                return props.get("definition"), props.get("parameters", {}), "ARM template", "consumption"
    if isinstance(data.get("properties"), dict) and "definition" in data["properties"]:
        props = data["properties"]
        return props["definition"], props.get("parameters", {}), "ARM resource", "consumption"
    if "definition" in data:
        kind = str(data.get("kind", "")).lower()
        if kind in ("stateful", "stateless"):
            return data["definition"], data.get("parameters", {}), f"Standard workflow.json ({kind})", kind
        return data["definition"], data.get("parameters", {}), "portal code view", None
    return data, None, "bare definition", None


def walk_actions(
    actions, container: str, depth: int, ancestors: list, out: list[Node], report: Report
) -> None:
    """Every action, nested ones included. A container or an action that is not a JSON object is a
    FAIL, never skipped in silence."""
    if actions is None:
        return
    if not isinstance(actions, dict):
        report.add("FAIL", container, "must be an object of actions")
        return
    for name, body in actions.items():
        if not isinstance(body, dict):
            report.add("FAIL", f"{container}.{name}", "an action must be an object")
            continue
        node = Node(name, body, f"{container}.{name}", container, depth, ancestors)
        out.append(node)
        inner = [*ancestors, node]
        walk_actions(body.get("actions"), f"{node.path}.actions", depth + 1, inner, out, report)
        for key in ("else", "default"):
            branch = body.get(key)
            if branch is None:
                continue
            if not isinstance(branch, dict):
                report.add("FAIL", f"{node.path}.{key}", "must be an object")
                continue
            walk_actions(branch.get("actions"), f"{node.path}.{key}.actions", depth + 1, inner, out, report)
        cases = body.get("cases")
        if cases is not None and not isinstance(cases, dict):
            report.add("FAIL", f"{node.path}.cases", "must be an object of cases")
            continue
        for case_name, case in (cases or {}).items():
            if not isinstance(case, dict):
                report.add("FAIL", f"{node.path}.cases.{case_name}", "a case must be an object")
                continue
            walk_actions(
                case.get("actions"), f"{node.path}.cases.{case_name}.actions", depth + 1, inner, out, report
            )


def strings(value, path: str):
    """Every string in a JSON value, with its path."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from strings(v, f"{path}[{i}]")


def keyed_strings(value, path: str, key: str | None = None):
    """Every string in a JSON value, with its path and the object key it sits under."""
    if isinstance(value, str):
        yield path, key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from keyed_strings(v, f"{path}.{k}", str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from keyed_strings(v, f"{path}[{i}]", key)


def secret_key(name) -> bool:
    return (
        isinstance(name, str)
        and len(name) <= 200
        and bool(SECRET_KEY.match(name))
        and not PAGING_TOKEN.match(name)
    )


def literal(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not is_expression(value)


def own_strings(node: Node):
    """Strings in a node, not in the actions nested inside it."""
    nested = ("actions", "else", "cases", "default")
    yield from strings({k: v for k, v in node.body.items() if k not in nested}, node.path)
    for key in ("else", "default"):
        if isinstance(node.body.get(key), dict):
            rest = {k: v for k, v in node.body[key].items() if k != "actions"}
            yield from strings(rest, f"{node.path}.{key}")
    for case_name, case in sub(node.body, "cases").items():
        if isinstance(case, dict):
            rest = {k: v for k, v in case.items() if k != "actions"}
            yield from strings(rest, f"{node.path}.cases.{case_name}")


# ---------------------------------------------------------------- expressions


def skip_quoted(text: str, i: int) -> int:
    """i is at an opening single quote; returns the index after the closing one ('' is an escape)."""
    j = i + 1
    while j < len(text):
        if text[j] == "'":
            if j + 1 < len(text) and text[j + 1] == "'":
                j += 2
                continue
            return j + 1
        j += 1
    return j


def expressions(text: str) -> list[str]:
    """The expressions in a string: the whole string after @, or each @{ } interpolation."""
    if text.startswith("@@"):
        return []
    if text.startswith("@") and not text.startswith("@{"):
        return [text[1:]]
    found = []
    i = 0
    while True:
        start = text.find("@{", i)
        if start == -1:
            return found
        depth, j = 0, start + 1
        while j < len(text):
            c = text[j]
            if c == "'":
                j = skip_quoted(text, j)
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        found.append(text[start + 2 : j])
        i = j + 1


def calls(expr: str) -> list[tuple[str, str | None]]:
    """(function name, first argument when it is a string literal) for each call in an expression."""
    out = []
    i = 0
    while i < len(expr):
        if expr[i] == "'":
            i = skip_quoted(expr, i)
            continue
        m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*\(", expr[i:])
        if m and (i == 0 or not (expr[i - 1].isalnum() or expr[i - 1] in "_.?")):
            arg = re.match(r"\s*'((?:[^']|'')*)'\s*[,)]", expr[i + m.end() :])
            out.append((m.group(1), arg.group(1).replace("''", "'") if arg else None))
            i += m.end()
            continue
        i += 1
    return out


def is_expression(value) -> bool:
    return isinstance(value, str) and (
        (value.startswith("@") and not value.startswith("@@")) or "@{" in value
    )


# ---------------------------------------------------------------- checks


def check_structure(
    definition: dict,
    triggers: list[Node],
    nodes: list[Node],
    hosting: str | None,
    report: Report,
    before: int | None = None,
) -> None:
    """before: the count to measure from; reading and shape findings made earlier count as structure."""
    before = report.count() if before is None else before
    for key in definition:
        if key not in RULES["root_keys"]:
            report.add("CHECK", f"definition.{key}", "not a property of the 2016-06-01 workflow definition")
    if not triggers:
        report.add("CHECK", "triggers", "no trigger: a workflow needs one to run")
    most, standard_most = LIMITS["triggers_max_consumption"], LIMITS["triggers_max_standard"]
    row = RULES["limits"]["triggers_max_consumption"]["row"]
    if len(triggers) > most or (hosting == "standard" and len(triggers) > standard_most):
        report.add("FAIL", "triggers", f'{len(triggers)} triggers [Microsoft: "{row}"]')
    elif len(triggers) > standard_most and hosting is None:
        report.add("CHECK", "triggers", f"{len(triggers)} triggers: Standard allows {standard_most}")
    if len(nodes) > LIMITS["actions_max"]:
        report.add("FAIL", "actions", f"{len(nodes)} actions, the limit is {LIMITS['actions_max']}")
    deepest = max((n.depth for n in nodes), default=0)
    if deepest > LIMITS["nesting_max"]:
        report.add("FAIL", "actions", f"nested {deepest} deep, the limit is {LIMITS['nesting_max']}")
    seen: dict[str, Node] = {}
    for node in triggers + nodes:
        if len(node.name) > LIMITS["action_name_max"]:
            report.add(
                "FAIL",
                node.path,
                f"the name is {len(node.name)} characters, the limit is {LIMITS['action_name_max']}",
            )
        if node.name in seen:
            report.add(
                "CHECK",
                node.path,
                f"the same name as {seen[node.name].path}: every reference to it is ambiguous",
            )
        seen.setdefault(node.name, node)
        if not node.type:
            report.add("FAIL", node.path, "no type")
        elif node.type not in RULES["operation_types"]:
            report.add(
                "CHECK",
                node.path,
                f"type {node.type!r} is not in the 2016-06-01 schema: a Standard built-in type, or a typo",
            )
        description = node.body.get("description")
        if not description:
            report.add("CHECK", node.path, "no description" + quote("descriptions-always"))
        elif len(str(description)) > LIMITS["description_max"]:
            report.add(
                "FAIL",
                node.path,
                f"the description is {len(str(description))} characters, the "
                f"limit is {LIMITS['description_max']}",
            )
    outputs = definition.get("outputs") or {}
    if len(outputs) > LIMITS["outputs_max"]:
        report.add("FAIL", "outputs", f"{len(outputs)} outputs, the limit is {LIMITS['outputs_max']}")
    report.passed("structure", before)


def check_run_after(nodes: list[Node], triggers: list[Node], report: Report) -> None:
    before = report.count()
    blocks: dict[str, dict[str, Node]] = {}
    for node in nodes:
        blocks.setdefault(node.container, {})[node.name] = node
    trigger_names = {t.name for t in triggers}
    for container, siblings in blocks.items():
        edges: dict[str, set[str]] = {}
        for node in siblings.values():
            run_after = node.body.get("runAfter", {})
            if not isinstance(run_after, dict):
                report.add("FAIL", node.path, "runAfter must be an object")
                continue
            edges[node.name] = set(run_after)
            for name, statuses in run_after.items():
                if name not in siblings:
                    what = "the trigger, not an action" if name in trigger_names else "not an action"
                    close = (
                        difflib.get_close_matches(name, list(siblings), n=1) if len(siblings) <= 500 else []
                    )
                    hint = f": did you mean {close[0]!r}?" if close else ""
                    report.add("FAIL", node.path, f"runAfter {name!r} is {what} in the same block{hint}")
                for status in statuses if isinstance(statuses, list) else [statuses]:
                    if status not in RULES["run_after_statuses_schema"]:
                        report.add("FAIL", node.path, f"runAfter status {status!r} is not a status")
                    elif status not in RULES["run_after_statuses"]:
                        report.add(
                            "CHECK", node.path, f"runAfter status {status!r}" + quote("run-after-statuses")
                        )
        for loop in loops_in(edges):
            report.add("FAIL", container, "runAfter makes a loop: " + " -> ".join(loop))
    report.passed("run after", before)


def loops_in(edges: dict[str, set[str]]) -> list[list[str]]:
    """Each loop in a runAfter graph, found depth first without recursion (a chain may be long)."""
    state: dict[str, int] = {}
    loops = []
    for root in sorted(edges):
        if state.get(root):
            continue
        chain = [root]
        stack = [iter(sorted(edges.get(root, ())))]
        state[root] = 1
        while stack:
            dep = next(stack[-1], None)
            if dep is None:
                state[chain.pop()] = 2
                stack.pop()
            elif state.get(dep) == 1:
                loops.append([*chain[chain.index(dep) :], dep])
            elif dep in edges and not state.get(dep):
                state[dep] = 1
                chain.append(dep)
                stack.append(iter(sorted(edges.get(dep, ()))))
    return loops


def branch_after(start: Node, nodes: list[Node]) -> list[Node]:
    """start, every action in its block that runs after it, and the actions nested in those."""
    block = [n for n in nodes if n.container == start.container]
    found = {start.name}
    changed = True
    while changed:
        changed = False
        for n in block:
            if n.name not in found and set(n.run_after()) & found:
                found.add(n.name)
                changed = True
    chosen = [n for n in block if n.name in found]
    return chosen + [n for n in nodes if any(a in chosen for a in n.ancestors)]


def statuses_of(node: Node) -> set[str]:
    values = node.run_after().values()
    return {s for v in values for s in (v if isinstance(v, list) else [v]) if isinstance(s, str)}


def check_control(nodes: list[Node], stateless: bool, report: Report) -> None:
    before = report.count()
    most = LIMITS["until_iterations_max_stateless" if stateless else "until_iterations_max"]
    for node in nodes:
        if node.type == "Until":
            limit = sub(node.body, "limit")
            defaults = {
                "count": f"{LIMITS['until_iterations_default']} iterations",
                "timeout": LIMITS["until_timeout_default"],
            }
            for key, default in defaults.items():
                if key not in limit:
                    report.add(
                        "CHECK",
                        node.path,
                        f"no limit.{key}: the default of {default} applies; set "
                        "it so the bound is on the page" + quote("until-runs-first"),
                    )
            count = limit.get("count")
            if isinstance(count, int) and not 1 <= count <= most:
                report.add("FAIL", node.path, f"limit.count {count}, allowed 1 to {most}")
        if node.type == "Foreach":
            reps = node.repetitions()
            low, high = LIMITS["foreach_concurrency_min"], LIMITS["foreach_concurrency_max"]
            if isinstance(reps, int) and not low <= reps <= high:
                report.add("FAIL", node.path, f"concurrency.repetitions {reps}, allowed {low} to {high}")
        if node.type == "Switch" and len(sub(node.body, "cases")) > LIMITS["switch_cases_max"]:
            report.add(
                "FAIL",
                node.path,
                f"{len(node.body['cases'])} cases, the limit is {LIMITS['switch_cases_max']}",
            )
        if node.type == "Terminate":
            status = node.inputs().get("runStatus")
            if status not in RULES["terminate_statuses"]:
                report.add("FAIL", node.path, f"runStatus {status!r}" + quote("terminate-statuses"))
        if node.type in MUTATORS:
            loops = [a for a in node.ancestors if a.type == "Foreach"]
            if loops and loops[0].repetitions() != 1:
                report.add(
                    "FAIL",
                    node.path,
                    f"{node.type} inside {loops[0].name!r}, which runs in "
                    "parallel: set runtimeConfiguration.concurrency.repetitions to 1"
                    + quote("variables-in-parallel-loops"),
                )
    for node in nodes:
        statuses = statuses_of(node)
        if statuses & {"Failed", "TimedOut"} and "Succeeded" not in statuses:
            branch = branch_after(node, nodes)
            if not any(n.type == "Terminate" and n.inputs().get("runStatus") == "Failed" for n in branch):
                report.add(
                    "CHECK",
                    node.path,
                    "a failure handler with no Terminate set to Failed after it"
                    + quote("terminate-after-catch"),
                )
    report.passed("control flow", before)


def check_variables(nodes: list[Node], report: Report) -> dict[str, Node]:
    before = report.count()
    declared: dict[str, Node] = {}
    for node in nodes:
        if node.type != "InitializeVariable":
            continue
        if node.ancestors:
            report.add(
                "FAIL", node.path, f"inside {node.ancestors[-1].name!r}" + quote("variables-global-only")
            )
        variables = node.inputs().get("variables", [])
        if not isinstance(variables, list):
            report.add("FAIL", f"{node.path}.inputs.variables", "must be a list")
            continue
        for var in variables:
            if isinstance(var, dict) and isinstance(var.get("name"), str) and var["name"]:
                declared[var["name"]] = node
            else:
                report.add("FAIL", f"{node.path}.inputs.variables", "each variable needs a name")
    if len(declared) > LIMITS["variables_max"]:
        report.add("FAIL", "variables", f"{len(declared)} variables, the limit is {LIMITS['variables_max']}")
    for node in nodes:
        if node.type in MUTATORS:
            name = node.inputs().get("name")
            if not isinstance(name, str):
                report.add("FAIL", f"{node.path}.inputs.name", "the variable name must be a string")
            elif name and not is_expression(name) and name not in declared:
                report.add("FAIL", node.path, f"variable {name!r} is never initialised")
    report.passed("variables", before)
    return declared


def check_reference(func: str, arg: str, path: str, node: Node | None, names: dict, report: Report) -> None:
    low = func.lower()
    actions, loops, triggers, declared, params = (
        names["actions"],
        names["loops"],
        names["triggers"],
        names["declared"],
        names["params"],
    )
    if low in ("body", "outputs", "actions", "result"):
        if arg not in actions:
            stored = arg.replace(" ", "_")
            if stored in actions:
                hint = f": the stored key is {stored!r}"
            elif arg in triggers:
                hint = ": that is the trigger, use triggerBody() or triggerOutputs()"
            else:
                close = difflib.get_close_matches(arg, list(actions), n=1)
                hint = f": did you mean {close[0]!r}?" if close else ""
            report.add("FAIL", path, f"{func}('{arg}') names no action{hint}")
        elif low == "result" and actions[arg].type not in ("Scope", "Foreach", "Until"):
            report.add("FAIL", path, f"result('{arg}') needs a Scope, Foreach or Until")
    elif low in ("items", "iterationindexes"):
        if arg not in loops:
            report.add("FAIL", path, f"{func}('{arg}') names no loop")
        elif node is not None and loops[arg] not in node.ancestors:
            report.add("CHECK", path, f"{func}('{arg}') is used outside that loop")
    elif low == "variables" and arg not in declared:
        report.add("FAIL", path, f"variables('{arg}') is never initialised")
    elif low == "parameters" and arg not in params:
        report.add("FAIL", path, f"parameters('{arg}') is not declared in definition.parameters")


def check_expressions(
    definition: dict, triggers: list[Node], nodes: list[Node], declared: dict[str, Node], report: Report
) -> None:
    before = report.count()
    names = {
        "actions": {n.name: n for n in nodes},
        "loops": {n.name: n for n in nodes if n.type in ("Foreach", "Until")},
        "triggers": {t.name for t in triggers},
        "declared": declared,
        "params": definition.get("parameters") or {},
    }
    sources = [(n, item) for n in triggers + nodes for item in own_strings(n)]
    sources += [(None, item) for item in strings(definition.get("outputs") or {}, "outputs")]
    for node, (path, text) in sources:
        for expr in expressions(text):
            if len(expr) > LIMITS["expression_max"]:
                report.add(
                    "FAIL",
                    path,
                    f"an expression of {len(expr)} characters, the limit is {LIMITS['expression_max']}",
                )
            for func, arg in calls(expr):
                low = func.lower()
                if low not in FUNCTIONS:
                    close = difflib.get_close_matches(low, list(FUNCTIONS), n=1, cutoff=0.8)
                    if close:
                        report.add(
                            "FAIL", path, f"{func}() is not a function: did you mean {FUNCTIONS[close[0]]}()?"
                        )
                    else:
                        report.add("CHECK", path, f"{func}() is not in Microsoft's function reference")
                    continue
                if low == "union":
                    report.add(
                        "CHECK",
                        path,
                        "union() drops duplicates: use concat() to append pages"
                        + quote("union-no-duplicates"),
                    )
                if arg is not None and low in REFERENCE_FUNCTIONS:
                    check_reference(func, arg, path, node, names, report)
    report.passed("expressions", before)


def check_parameters(
    definition: dict, values: dict | None, shape: str, hosting: str | None, report: Report
) -> None:
    before = report.count()
    params = definition.get("parameters") or {}
    limit = LIMITS["parameters_max_" + ("standard" if hosting == "standard" else "consumption")]
    if len(params) > limit:
        row = RULES["limits"]["parameters_max_consumption"]["row"]
        report.add(
            "FAIL" if hosting else "CHECK", "parameters", f'{len(params)} parameters [Microsoft: "{row}"]'
        )
    for name, given in (values or {}).items():
        value = given.get("value") if isinstance(given, dict) else None
        if secret_key(name) and literal(value):
            report.add(
                "FAIL",
                f"parameters.{name}.value",
                "a literal credential in the parameter values: give it "
                "at deploy time from Key Vault or a pipeline secret",
            )
    for name, decl in params.items():
        where = f"parameters.{name}"
        if not isinstance(decl, dict):
            report.add("FAIL", where, "a declaration must be an object with a type")
            continue
        ptype = str(decl.get("type", ""))
        if ptype.lower() not in RULES["parameter_types"]:
            report.add("FAIL", where, f"type {ptype!r} is not one of {', '.join(RULES['parameter_types'])}")
        secure = ptype.lower() in SECURE_PARAMETER_TYPES
        if SECRET_NAME.search(name) and not secure and name != "$connections":
            report.add(
                "FAIL",
                where,
                f"the name suggests a secret but the type is {ptype!r}" + quote("secure-parameter-types"),
            )
        default = decl.get("defaultValue")
        if secure and isinstance(default, str) and default and not is_expression(default):
            report.add(
                "FAIL",
                where,
                "a secure parameter with a literal defaultValue: the secret is in the definition",
            )
        if "defaultValue" not in decl and not (values is not None and name in values):
            if values is None:
                report.add(
                    "CHECK", where, "no defaultValue: give a value at deploy time, or the deploy fails"
                )
            else:
                report.add("FAIL", where, f"no defaultValue and no value in the {shape}: the deploy fails")
    report.passed("parameters", before)


def check_secrets(definition: dict, triggers: list[Node], nodes: list[Node], report: Report) -> None:
    before = report.count()
    params = definition.get("parameters") or {}
    secure_params = {
        n
        for n, d in params.items()
        if isinstance(d, dict) and str(d.get("type", "")).lower() in SECURE_PARAMETER_TYPES
    }
    for node in triggers + nodes:
        inputs, secured = node.inputs(), node.secured()
        for prop in secured:
            if prop not in ("inputs", "outputs"):
                report.add("FAIL", node.path, f'secureData property {prop!r}: use "inputs" or "outputs"')
            elif node.type.lower() in SECURE_UNSUPPORTED[prop]:
                report.add(
                    "FAIL",
                    node.path,
                    f"{node.type} cannot secure its {prop}: Microsoft lists it as unsupported",
                )
        for path, text in own_strings(node):
            if LITERAL_SECRET.search(text) and not is_expression(text):
                report.add("FAIL", path, "a literal secret (key, signature, token or private key)")
            elif not is_expression(text):
                keys = sorted({m.group(1).lower() for m in FORM_SECRET.finditer(text) if literal(m.group(2))})
                if keys:
                    report.add(
                        "FAIL",
                        path,
                        f"a literal credential after {', '.join(k + '=' for k in keys)}: "
                        "use a securestring parameter or the managed identity",
                    )
        for path, key, value in keyed_strings(inputs, f"{node.path}.inputs"):
            if path.startswith((f"{node.path}.inputs.authentication.", f"{node.path}.inputs.headers.")):
                continue
            if secret_key(key) and literal(value):
                report.add(
                    "FAIL", path, "a literal credential: use a securestring parameter or the managed identity"
                )
        if node.type in ("InitializeVariable", "SetVariable"):
            variables = inputs.get("variables") if node.type == "InitializeVariable" else [inputs]
            for i, var in enumerate(variables if isinstance(variables, list) else []):
                if isinstance(var, dict) and secret_key(var.get("name")) and literal(var.get("value")):
                    report.add(
                        "FAIL",
                        f"{node.path}.inputs.variables[{i}]"
                        if node.type == "InitializeVariable"
                        else f"{node.path}.inputs",
                        f"variable {var['name']!r} holds a literal credential: "
                        "use a securestring parameter or the managed identity",
                    )
        headers = inputs.get("headers") if isinstance(inputs.get("headers"), dict) else {}
        for header, value in headers.items():
            literal_value = isinstance(value, str) and value and not is_expression(value)
            if (header.lower() in SECRET_HEADERS or secret_key(header)) and literal_value:
                report.add(
                    "FAIL",
                    f"{node.path}.inputs.headers.{header}",
                    "a literal credential: use a securestring parameter or the managed identity",
                )
        auth = inputs.get("authentication") if isinstance(inputs.get("authentication"), dict) else {}
        for key in ("password", "secret", "pfx", "value"):
            value = auth.get(key)
            if isinstance(value, str) and value and not is_expression(value):
                report.add(
                    "FAIL",
                    f"{node.path}.inputs.authentication.{key}",
                    "a literal credential: use a securestring parameter or the managed identity",
                )
        target = (str(inputs.get("uri", "")) + str(inputs.get("path", ""))).lower()
        vault = "vault.azure.net" in target or node.type.startswith("ApiConnection")
        reads_secret = "/secrets/" in target and vault
        if reads_secret and "outputs" not in secured:
            report.add(
                "FAIL",
                node.path,
                "reads a Key Vault secret but does not secure its outputs: the secret lands in run history",
            )
        used = {
            arg
            for _, text in own_strings(node)
            for expr in expressions(text)
            for func, arg in calls(expr)
            if func.lower() == "parameters" and arg in secure_params
        }
        if used and "inputs" not in secured and node.type.lower() not in SECURE_UNSUPPORTED["inputs"]:
            report.add(
                "CHECK",
                node.path,
                f"uses {', '.join(sorted(used))} without secure inputs"
                + quote("parameters-visible-in-history"),
            )
    report.passed("secrets", before)


def check_connections(definition: dict, triggers: list[Node], nodes: list[Node], report: Report) -> None:
    before = report.count()
    uses = False
    for node in triggers + nodes:
        if node.type not in ("ApiConnection", "ApiConnectionWebhook"):
            continue
        uses = True
        inputs = node.inputs()
        conn = sub(inputs, "host", "connection").get("name", "")
        if "parameters('$connections')" not in str(conn):
            report.add(
                "FAIL",
                f"{node.path}.inputs.host.connection.name",
                f"{conn!r} does not reference the $connections parameter" + quote("connections-parameter"),
            )
        if str(inputs.get("method", "")).lower() in ("post", "put", "patch") and "body" not in inputs:
            report.add(
                "CHECK",
                node.path,
                f"{inputs.get('method')} with no body: a create call saves an empty record",
            )
    if uses and "$connections" not in (definition.get("parameters") or {}):
        report.add(
            "FAIL",
            "parameters",
            "ApiConnection actions need a $connections parameter declared in the definition",
        )
    for trigger in triggers:
        recurrence = sub(trigger.body, "recurrence")
        for key in ("frequency", "interval", "startTime"):
            if is_expression(recurrence.get(key)):
                report.add(
                    "CHECK",
                    f"{trigger.path}.recurrence.{key}",
                    "an expression where the house rule expects a literal",
                )
    report.passed("connections", before)


# ---------------------------------------------------------------- entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", help="the workflow JSON")
    parser.add_argument(
        "--hosting",
        choices=["consumption", "standard"],
        help="Consumption or Standard (default: worked out from the shape when it can be)",
    )
    args = parser.parse_args(argv)
    report = Report()
    try:
        data = load(Path(args.file), report)
    except (OSError, InputError) as exc:
        emit(f"FAIL file: cannot read it: {exc}")
        emit("Passes: none")
        return 2
    if not isinstance(data, dict):
        emit("FAIL file: the top level must be a JSON object")
        emit("Passes: none")
        return 2
    definition, values, shape, found = unwrap(data)
    if not isinstance(definition, dict):
        emit(f"FAIL definition: the {shape} holds no workflow definition object")
        emit("Passes: none")
        return 2
    definition = dict(definition)
    for key in ("triggers", "actions", "parameters", "outputs"):
        if key in definition and definition[key] is not None and not isinstance(definition[key], dict):
            report.add("FAIL", key, "must be a JSON object")
            definition[key] = {}
    if values is not None and not isinstance(values, dict):
        report.add("FAIL", "parameters", f"the parameter values in the {shape} must be an object")
        values = {}
    try:
        return run_checks(args, report, definition, values, shape, found)
    except (AttributeError, TypeError, KeyError, ValueError, RecursionError) as exc:
        report.add(
            "FAIL",
            "file",
            f"a value has a shape the checks do not expect ({type(exc).__name__}); "
            "the checks stopped there, so fix the FAIL lines above and run again",
        )
        report.emit()
        return 2


def run_checks(args, report: Report, definition: dict, values, shape: str, found) -> int:
    stateless = found == "stateless"
    hosting = args.hosting or ("standard" if found in ("stateful", "stateless") else found)
    report.add("INFO", "shape", f"{shape}; hosting {hosting or 'not known (pass --hosting)'}")
    report.add(
        "INFO",
        "rules",
        f"read {RULES['read']} from Microsoft Learn, the 2016-06-01 schema and the house Logic App standard",
    )
    triggers = []
    for name, body in (definition.get("triggers") or {}).items():
        if isinstance(body, dict):
            triggers.append(Node(name, body, f"triggers.{name}", "triggers", 0))
        else:
            report.add("FAIL", f"triggers.{name}", "a trigger must be an object")
    nodes: list[Node] = []
    walk_actions(definition.get("actions"), "actions", 1, [], nodes, report)
    check_structure(definition, triggers, nodes, hosting, report, before=0)
    check_run_after(nodes, triggers, report)
    check_control(nodes, stateless, report)
    declared = check_variables(nodes, report)
    check_expressions(definition, triggers, nodes, declared, report)
    check_parameters(definition, values, shape, hosting, report)
    check_secrets(definition, triggers, nodes, report)
    check_connections(definition, triggers, nodes, report)
    report.add(
        "INFO",
        "not assessed",
        "connector operation inputs, expression types and values, and "
        "whether the workflow does what it should: validate the deployment, then run it",
    )
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
