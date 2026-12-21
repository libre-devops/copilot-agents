"""Logical datasets and reference lists, and how a profile resolves each one.

A dataset (`datasets/<name>.yaml`) names canonical columns and one adapter per backend. The profile
picks an adapter for each dataset the agents read:

- not named in `datasets:`: the first backend in the profile's `backend` order whose adapter is
  not null;
- `null`: off, so every skill that reads it is removed at render time;
- `{adapter: <backend>}`: that backend's adapter;
- `{query: <kql>, target: <Target>}`: the organisation's own KQL (target defaults to the target of
  the adapter the backend order would have picked, else Sentinel).

A reference list (`{{list:<name>}}`) is a one-column table, `Value`. The profile's `lists:` entry
wins: `{watchlist: <alias>}` (Sentinel), `{values: [...]}` (a datatable, any target),
`{adapter: <name>}` (an adapter of `datasets/<name>.yaml`, such as a named integration) or
`{query: <kql>, target: <Target>}`; `null` is off. Without a profile entry a list resolves like a
dataset from `datasets/<name>.yaml`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .common import (
    DATASET_SCHEMA,
    DATASETS_DIR,
    NEUTRAL,
    ScaError,
    read_yaml,
    rel,
    substitute_profile,
)

DEFAULT_QUERY_TARGET = "Sentinel"
WATCHLIST_TARGET = "Sentinel"
LIST_ENTRY_FORMS = "expected null, {watchlist: ...}, {values: [...]}, {adapter: ...} or {query: ...}"


@dataclass
class Dataset:
    name: str
    path: Path
    data: dict

    @property
    def columns(self) -> list[dict]:
        return list(self.data.get("columns") or [])

    @property
    def adapters(self) -> dict[str, Any]:
        return dict(self.data.get("adapters") or {})


@dataclass
class Resolution:
    """What one `{{dataset:X}}` or `{{list:X}}` becomes for one profile."""

    kind: str  # "dataset" or "list"
    name: str
    on: bool
    target: str | None = None  # a KQL Target, or NEUTRAL
    expression: str | None = None  # the parenthesised tabular expression
    source: str = ""  # which adapter or profile entry it came from
    reason: str = ""  # why it is off
    settings: dict = field(default_factory=dict)  # extra skill settings an adapter needs (Kusto)


def load_datasets(root: Path) -> dict[str, Dataset]:
    base = root / DATASETS_DIR
    found: dict[str, Dataset] = {}
    if not base.is_dir():
        return found
    for path in sorted(base.glob("*.yaml")):
        data = read_yaml(path)
        if not isinstance(data, dict):
            raise ScaError(f"{rel(path, root)}: a dataset is a map with name, columns and adapters")
        found[path.stem] = Dataset(path.stem, path, data)
    return found


def validate_datasets(root: Path, datasets: dict[str, Dataset]) -> list[str]:
    """Schema and consistency errors for every dataset file."""
    from jsonschema import Draft7Validator

    schema_path = root / DATASET_SCHEMA
    if not schema_path.is_file():
        schema_path = Path(__file__).resolve().parents[2] / DATASET_SCHEMA
    errors: list[str] = []
    validator = (
        Draft7Validator(json.loads(schema_path.read_text(encoding="utf-8")))
        if schema_path.is_file()
        else None
    )
    for name, ds in sorted(datasets.items()):
        where = rel(ds.path, root)
        if validator is not None:
            for issue in sorted(validator.iter_errors(ds.data), key=lambda e: list(e.path)):
                path = "/".join(str(p) for p in issue.path) or "<root>"
                errors.append(f"{where}: schema: {path}: {issue.message}")
        if ds.data.get("name") != name:
            errors.append(f"{where}: name is {ds.data.get('name')!r}, expected the file stem {name!r}")
        names = [c.get("name") for c in ds.columns if isinstance(c, dict)]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            errors.append(f"{where}: duplicate columns {dupes}")
        for opt in ds.data.get("optional_columns") or []:
            if opt not in names:
                errors.append(f"{where}: optional column {opt!r} is not in columns (give it a type there)")
    return errors


def _parenthesise(query: str) -> str:
    body = query.strip().rstrip(";").strip()
    # A // comment on a single line would swallow the closing parenthesis, so it goes on its own line.
    if "\n" in body or "//" in body:
        indented = "\n".join(("    " + line) if line.strip() else "" for line in body.splitlines())
        return "(\n" + indented + "\n)"
    return f"({body})"


def _kql_string(value: str) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def _from_adapter(kind: str, name: str, backend: str, adapter: dict, view: dict, where: str) -> Resolution:
    query = substitute_profile(str(adapter.get("query", "")), view, where)
    target = adapter.get("target")
    if not target:
        raise ScaError(f"{where}: adapter {backend} has no target")
    return Resolution(
        kind,
        name,
        True,
        target=target,
        expression=_parenthesise(str(query)),
        source=f"adapter {backend}",
        settings=dict(adapter.get("settings") or {}),
    )


def _default_adapter(ds: Dataset, view: dict) -> tuple[str, dict] | None:
    for backend in view["backend"]:
        adapter = ds.adapters.get(backend)
        if isinstance(adapter, dict):
            return backend, adapter
    return None


def _adapter_for_target(ds: Dataset, view: dict, target: str) -> tuple[str, dict] | None:
    """The first adapter, in the profile's backend order, whose target is `target`."""
    for backend in view["backend"]:
        adapter = ds.adapters.get(backend)
        if isinstance(adapter, dict) and adapter.get("target") == target:
            return backend, adapter
    return None


def resolve_dataset(
    name: str, datasets: dict[str, Dataset], view: dict, kind: str = "dataset", target: str | None = None
) -> Resolution:
    """How the profile reads a dataset (or a list kept as a dataset file). A list passes `target`,
    the target of the skill that reads it, and follows it when no profile entry decides."""
    where = f"profile {view['id']}: {kind} {name}"
    ds = datasets.get(name)
    entries = view["datasets"] if kind == "dataset" else {}
    if ds is None:
        raise ScaError(
            f"{kind} {name!r} is not declared: add datasets/{name}.yaml"
            + (" or an entry under the profile's lists" if kind == "list" else "")
        )
    if name in entries:
        entry = entries[name]
        if entry is None:
            return Resolution(kind, name, False, source="profile", reason="set to null in the profile")
        if not isinstance(entry, dict):
            raise ScaError(f"{where}: expected null, {{adapter: ...}} or {{query: ...}}, got {entry!r}")
        if "adapter" in entry:
            backend = entry["adapter"]
            adapter = ds.adapters.get(backend)
            if not isinstance(adapter, dict):
                raise ScaError(f"{where}: datasets/{name}.yaml has no {backend!r} adapter")
            return _from_adapter(kind, name, backend, adapter, view, where)
        if "query" in entry:
            picked = _default_adapter(ds, view)
            target = entry.get("target") or (picked[1].get("target") if picked else DEFAULT_QUERY_TARGET)
            query = substitute_profile(str(entry["query"]), view, where)
            return Resolution(
                kind,
                name,
                True,
                target=target,
                expression=_parenthesise(str(query)),
                source="profile query",
                settings=dict(entry.get("settings") or {}),
            )
        raise ScaError(f"{where}: expected null, {{adapter: ...}} or {{query: ...}}")
    if kind == "list" and target and _default_adapter(ds, view) is not None:
        picked = _adapter_for_target(ds, view, target)
        if picked is None:
            backends = ", ".join(view["backend"])
            return Resolution(
                kind,
                name,
                False,
                source="skill target",
                reason=f"no adapter with target {target} for backends {backends}",
            )
        return _from_adapter(kind, name, picked[0], picked[1], view, where)
    picked = _default_adapter(ds, view)
    if picked is None:
        backends = ", ".join(view["backend"]) or "none"
        return Resolution(
            kind, name, False, source="backend order", reason=f"no adapter for backends {backends}"
        )
    return _from_adapter(kind, name, picked[0], picked[1], view, where)


def resolve_list(
    name: str, datasets: dict[str, Dataset], view: dict, target: str | None = None
) -> Resolution:
    """How the profile reads a reference list for a skill that runs on `target` (the target of the
    skill's datasets, or its declared Target). Literal values run on any target, a watchlist only on
    Sentinel, and a list kept as a dataset file uses its adapter for that target."""
    where = f"profile {view['id']}: list {name}"
    lists = view["lists"]
    if name in lists:
        entry = lists[name]
        if entry is None:
            return Resolution("list", name, False, source="profile", reason="set to null in the profile")
        if not isinstance(entry, dict):
            raise ScaError(f"{where}: {LIST_ENTRY_FORMS}")
        if "adapter" in entry:
            backend = entry["adapter"]
            ds = datasets.get(name)
            adapter = ds.adapters.get(backend) if ds is not None else None
            if not isinstance(adapter, dict):
                raise ScaError(f"{where}: datasets/{name}.yaml has no {backend!r} adapter")
            return _from_adapter("list", name, backend, adapter, view, where)
        if "watchlist" in entry:
            alias = str(entry["watchlist"]).replace("'", "")
            if target and target != WATCHLIST_TARGET:
                raise ScaError(
                    f"list {name} is the Microsoft Sentinel watchlist {alias}, but the skill runs on "
                    f"{target}, which has no watchlists. In profile {view['id']}, give lists.{name} as "
                    f"values: [...] or as a query with target: {target}, or read the skill's datasets "
                    "from Sentinel"
                )
            return Resolution(
                "list",
                name,
                True,
                target=WATCHLIST_TARGET,
                expression=f"(_GetWatchlist('{alias}') | project Value = SearchKey)",
                source=f"watchlist {alias}",
            )
        if "values" in entry:
            values = entry["values"] or []
            if not isinstance(values, list):
                raise ScaError(f"{where}: values is a list")
            literal = ", ".join(_kql_string(v) for v in values)
            return Resolution(
                "list",
                name,
                True,
                target=NEUTRAL,
                expression=f"(datatable(Value: string) [{literal}])",
                source="values",
            )
        if "query" in entry:
            query = substitute_profile(str(entry["query"]), view, where)
            return Resolution(
                "list",
                name,
                True,
                target=entry.get("target") or NEUTRAL,
                expression=_parenthesise(str(query)),
                source="profile query",
            )
        raise ScaError(f"{where}: {LIST_ENTRY_FORMS}")
    if name in datasets:
        return resolve_dataset(name, datasets, view, kind="list", target=target)
    raise ScaError(
        f"list {name!r} is not declared: add datasets/{name}.yaml or an entry under the profile's lists"
    )


def canonical_table(name: str, datasets: dict[str, Dataset], kind: str) -> list[dict]:
    """Columns of the table a test-mode `{{dataset:X}}` or `{{list:X}}` stands for."""
    ds = datasets.get(name)
    if ds is not None:
        return [{"name": c["name"], "type": c["type"]} for c in ds.columns]
    if kind == "list":
        return [{"name": "Value", "type": "string"}]
    raise ScaError(f"dataset {name!r} is not declared: add datasets/{name}.yaml")
