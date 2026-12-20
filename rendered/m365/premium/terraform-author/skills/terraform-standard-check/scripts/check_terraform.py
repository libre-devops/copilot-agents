"""Check Terraform against the house Terraform standard, without a Terraform binary.

Usage: python check_terraform.py PATH [PATH ...] [--kind module|root]

PATH is a module folder, one or more .tf files, or a text or Markdown file holding several files,
each started by a line naming it ("# file: main.tf", or a line such as "main.tf" or **main.tf**
before a fenced block). Reads the layout and the text of each expression; it does not evaluate
anything or know any provider's schema.

Prints FAIL, CHECK and INFO lines, then "Passes:" with the checks that found nothing.
Exit code 0 with no FAIL, 1 with any FAIL, 2 when nothing could be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hcl_lite import Attr, Block, HclError, parse  # noqa: E402
from inputs import InputError, emit, read_text  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
RULES = json.loads((REFS / "standard-rules.json").read_text(encoding="utf-8"))["rules"]

MODULE_FILES = ("main.tf", "variables.tf", "outputs.tf", "terraform.tf")
NOT_FOR_RESOURCES = ("variables.tf", "outputs.tf", "terraform.tf", "providers.tf", "backend.tf")
META = ("for_each", "count", "provider")
SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
BOOL_PREFIX = ("enable_", "create_", "is_")
# A count that only switches a resource on or off: a condition choosing 1 or 0.
BOOLEAN_COUNT = re.compile(r"\?\s*1\s*:\s*0\s*$|\?\s*0\s*:\s*1\s*$")
# Names that usually carry a secret. A heuristic, so a name alone is a CHECK; a literal value is a FAIL.
SECRET_NAME = re.compile(
    r"(password|passwd|secret|connection_string|access_key|account_key|private_key|sas_token|"
    r"api_key|client_certificate|token|credential)",
    re.I,
)
SECRET_ATTRIBUTE = re.compile(
    r"\.(\w*(password|secret|connection_string|access_key|private_key|primary_key|secondary_key|"
    r"sas|token|credential|kube_config|kube_admin_config)\w*)\b",
    re.I,
)
LITERAL = re.compile(r'^"(?:[^"\\$%]|\\.)*"$')
# Inputs that usually take one of a fixed set of values, so a validation block pays for itself.
CLOSED_SET = re.compile(r"(^|_)(sku|tier|environment|env|location|region|kind|mode|version|type)(_|$)")
FILE_LINE = re.compile(
    r"^\s*(?:(?:#|//)\s*(?:file:\s*)?|\*\*|`|#+\s+)?([\w.\-/]+\.(?:tf|tfvars|tftest\.hcl))(?:\*\*|`)?:?\s*$"
)


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str, rule: str | None = None) -> None:
        if rule:
            message += f' [{rule}: "{RULES[rule]["quote"]}"]'
        self.lines[level].append(f"{level} {where}: {message}")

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


# ---------------------------------------------------------------- reading


def split_paste(text: str) -> list[tuple[str, str]]:
    """Split pasted text into (file name, HCL) pairs.

    With code fences, only fenced lines are HCL, and a line naming a file before a fence names it.
    Without fences, every line is HCL. Either way a comment line "# file: NAME" starts a new file,
    and a bare "# NAME" comment as the first line of a file names it.
    """
    lines = text.splitlines()
    fenced = any(line.strip().startswith("```") for line in lines)
    files: list[list] = []  # [name, lines]
    in_fence = False
    pending = None

    def start(name: str) -> None:
        files.append([name, []])

    for line in lines:
        if line.strip().startswith("```"):
            in_fence = not in_fence
            if in_fence:
                start(pending or "(unnamed)")
                pending = None
            continue
        m = FILE_LINE.match(line)
        if fenced and not in_fence:
            if m:
                pending = m.group(1)
            continue
        is_comment = line.lstrip().startswith(("#", "//"))
        if m and is_comment and "file:" in line:
            start(m.group(1))
            continue
        if not files:
            start("(unnamed)")
        if m and is_comment and not "".join(files[-1][1]).strip():
            if files[-1][0] == "(unnamed)":
                files[-1][0] = m.group(1)
            continue
        files[-1][1].append(line)
    return [(name, "\n".join(body)) for name, body in files if "\n".join(body).strip()]


def read_one(path: Path, shown: str, report: Report) -> str | None:
    """A file's text, or None with a FAIL saying why it cannot be read."""
    try:
        return read_text(path)
    except (OSError, InputError) as exc:
        report.add("FAIL", shown, f"cannot read it: {exc}")
        return None


def read_inputs(paths: list[str], report: Report) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            listed = sorted(path.glob("*.tf")) + sorted(path.glob("tests/*.tftest.hcl"))
            for f in listed:
                text = read_one(f, f.relative_to(path).as_posix(), report)
                if text is not None:
                    found.append((f.relative_to(path).as_posix(), text))
            if not listed:
                report.add("FAIL", raw, "no .tf files in this folder")
        elif path.is_file():
            text = read_one(path, raw, report)
            if text is None:
                continue
            if path.suffix in (".tf", ".hcl", ".tfvars"):
                found.append((path.name, text))
            else:
                found.extend(split_paste(text))
        else:
            report.add("FAIL", raw, "no such file or folder")
    return found


# ---------------------------------------------------------------- helpers


def where(block: Block, extra: str = "") -> str:
    name = ".".join([block.type, *block.labels]) if block.labels else block.type
    return f"{block.file}:{block.line} {name}{extra}"


def provider_of(type_name: str) -> str:
    return type_name.split("_", 1)[0]


def constraint_has_upper(constraint: str) -> bool:
    """True when some part of a version constraint caps the version: <, <=, ~> or an exact version."""
    for part in constraint.split(","):
        part = part.strip()
        if part.startswith(("<", "~>")) or re.fullmatch(r"=?\s*v?\d+(\.\d+)*(-[\w.]+)?", part):
            return True
    return False


def strip_strings(expr: str) -> str:
    return re.sub(r'"(?:[^"\\]|\\.)*"', '""', expr)


# ---------------------------------------------------------------- checks


def check_layout(files: dict[str, list], kind: str, named: bool, report: Report) -> None:
    before = report.count()
    if not named:
        report.add(
            "INFO",
            "files",
            "one unnamed file: the file split was not assessed. Name each file "
            'with a line such as "# file: main.tf"',
        )
        report.passed("file split", before)
        return
    names = set(files)
    if len(names) > 1 or names & set(MODULE_FILES):
        missing = [f for f in MODULE_FILES if f not in names]
        if missing:
            report.add(
                "CHECK",
                "files",
                f"no {', '.join(missing)} given: a {kind} has all four, or say why it does not",
                "module-files",
            )
    for name, items in files.items():
        base = name.rsplit("/", 1)[-1]
        if base.endswith((".tftest.hcl", ".tfvars")):
            continue
        for item in items:
            if not isinstance(item, Block):
                report.add("FAIL", f"{name}:{item.line} {item.name}", "an argument outside any block")
                continue
            t = item.type
            if t == "variable" and base != "variables.tf":
                report.add(
                    "FAIL", where(item), f"a variable in {base}: inputs belong in variables.tf", "file-split"
                )
            elif t == "output" and base != "outputs.tf":
                report.add(
                    "FAIL", where(item), f"an output in {base}: outputs belong in outputs.tf", "file-split"
                )
            elif t in ("resource", "data", "module") and base in NOT_FOR_RESOURCES:
                report.add(
                    "FAIL",
                    where(item),
                    f"a {t} in {base}: resources belong in main.tf (or data.tf for data sources)",
                    "file-split",
                )
            elif t == "terraform" and base != "terraform.tf" and (kind, base) != ("root", "backend.tf"):
                report.add(
                    "FAIL",
                    where(item),
                    f"a terraform block in {base}: it belongs in terraform.tf",
                    "terraform-tf",
                )
            elif t == "locals" and base == "main.tf":
                entries = len(item.attrs())
                level = "CHECK" if entries > 10 else "INFO"
                report.add(
                    level,
                    where(item),
                    f"a locals block of {entries} entries in main.tf",
                    "locals-file" if level == "CHECK" else None,
                )
            elif t == "provider" and kind == "root" and base != "providers.tf":
                report.add(
                    "FAIL",
                    where(item),
                    f"a provider block in {base}: it belongs in providers.tf",
                    "provider-in-root",
                )
        if base == "terraform.tf":
            for item in items:
                if isinstance(item, Block) and item.type == "terraform":
                    for inner in item.body:
                        key = inner.name if isinstance(inner, Attr) else inner.type
                        if key in ("required_version", "required_providers"):
                            continue
                        if key == "backend" and kind == "root":
                            report.add(
                                "FAIL",
                                f"{name}:{inner.line} terraform.backend",
                                "the backend belongs in backend.tf",
                                "backend-file",
                            )
                        elif key != "backend":
                            report.add(
                                "CHECK",
                                f"{name}:{inner.line} terraform.{key}",
                                "terraform.tf holds required_version and required_providers only",
                                "terraform-tf",
                            )
                        else:
                            report.add(
                                "FAIL",
                                f"{name}:{inner.line} terraform.backend",
                                "a backend in a reusable module: state belongs to the workspace root",
                                "backend-file",
                            )
    report.passed("file split", before)


def check_providers(blocks: list[Block], kind: str, report: Report) -> None:
    before = report.count()
    used = {
        provider_of(b.labels[0])
        for b in blocks
        if b.type in ("resource", "data", "ephemeral") and b.labels and "_" in b.labels[0]
    } - {"terraform"}
    terraform_blocks = [b for b in blocks if b.type == "terraform"]
    required: dict[str, Attr] = {}
    has_version = False
    for t in terraform_blocks:
        if "required_version" in t.attrs():
            has_version = True
            constraint = t.attrs()["required_version"].expr.strip('"')
            if not constraint_has_upper(constraint):
                report.add(
                    "CHECK",
                    where(t, ".required_version"),
                    f"{constraint!r} has no upper bound",
                    "upper-bound",
                )
        for rp in t.blocks("required_providers"):
            required.update(rp.attrs())
    if not terraform_blocks:
        report.add(
            "FAIL",
            "terraform",
            "no terraform block: required_version and required_providers are not pinned",
            "terraform-tf",
        )
    elif not has_version:
        report.add("FAIL", where(terraform_blocks[0]), "no required_version", "terraform-tf")
    for name in sorted(used - set(required)):
        report.add(
            "FAIL",
            "terraform.required_providers",
            f"{name} is used but not declared with a source and a version",
            "terraform-tf",
        )
    for name, attr in sorted(required.items()):
        loc = f"{terraform_blocks[0].file}:{attr.line} required_providers.{name}"
        source = re.search(r'source\s*=\s*"([^"]*)"', attr.expr)
        version = re.search(r'version\s*=\s*"([^"]*)"', attr.expr)
        if not source:
            report.add("FAIL", loc, "no source", "terraform-tf")
        if not version:
            report.add("FAIL", loc, "no version constraint", "terraform-tf")
            continue
        constraint = version.group(1)
        if re.fullmatch(r"\s*=?\s*\d+\.\d+\.\d+\s*", constraint):
            report.add("CHECK", loc, f"{constraint!r} is an exact pin", "exact-pin")
        elif not constraint_has_upper(constraint):
            report.add(
                "FAIL" if kind == "module" else "CHECK",
                loc,
                f"{constraint!r} has no upper bound",
                "upper-bound",
            )
    for b in blocks:
        if b.type != "provider":
            continue
        if kind == "module":
            report.add(
                "FAIL",
                where(b),
                "a provider block in a reusable module: pass providers in with providers = {} instead",
                "provider-in-root",
            )
        for attr_name in b.attrs():
            if re.search(r"client_secret|client_certificate|certificate_password|access_key", attr_name):
                report.add(
                    "FAIL",
                    where(b, f".{attr_name}"),
                    "a stored credential in the provider: authenticate with OIDC",
                    "oidc",
                )
    report.passed("providers", before)


def check_resources(blocks: list[Block], report: Report) -> None:
    before = report.count()
    resources = [b for b in blocks if b.type == "resource" and len(b.labels) == 2]
    by_type: dict[str, list[Block]] = {}
    for b in resources:
        by_type.setdefault(b.labels[0], []).append(b)
    for type_name, group in sorted(by_type.items()):
        stem = type_name.split("_", 1)[1] if "_" in type_name else type_name
        for b in group:
            label = b.labels[1]
            if label in (type_name, stem):
                report.add(
                    "FAIL", where(b), 'the label echoes the type: use "this" or a role', "no-type-echo"
                )
            elif (
                label != "this"
                and len(label.split("_")) >= 2
                and (stem.endswith("_" + label) or stem.startswith(label + "_"))
            ):
                report.add("CHECK", where(b), "the label repeats part of the type", "no-type-echo")
            if not SNAKE.match(label):
                report.add("FAIL", where(b), "the label is not snake_case", "snake-case")
        if len(group) == 1 and group[0].labels[1] != "this":
            report.add(
                "FAIL", where(group[0]), 'the only resource of its type: label it "this"', "this-label"
            )
        if len(group) > 1 and any(b.labels[1] == "this" for b in group):
            report.add(
                "CHECK",
                where(group[0]),
                f'{len(group)} resources of this type and one is "this": qualify each by its role',
                "this-label",
            )
    report.passed("labels", before)

    before = report.count()
    for b in blocks:
        if b.type not in ("resource", "data", "module"):
            continue
        count = b.attrs().get("count")
        if not count:
            continue
        expr = count.expr.strip()
        if BOOLEAN_COUNT.search(expr):
            continue
        if re.fullmatch(r"[01]", expr):
            report.add(
                "CHECK",
                where(b, ".count"),
                f"count = {expr} is a constant: drop it or make it a condition",
                "for-each",
            )
        else:
            report.add(
                "FAIL",
                where(b, ".count"),
                f"count = {expr} makes a collection: use for_each over "
                "a map, so removing one item does not replace the others",
                "for-each",
            )
    report.passed("for_each over count", before)

    before = report.count()
    for b in blocks:
        if b.type not in ("resource", "data", "module"):
            continue
        body = b.body
        seen_other = False
        last_meta = None
        for item in body:
            name = item.name if isinstance(item, Attr) else item.type
            is_meta = isinstance(item, Attr) and (
                name in META or (b.type == "module" and name in ("source", "version"))
            )
            if is_meta:
                if seen_other:
                    report.add(
                        "FAIL",
                        where(b, f".{name}"),
                        f"{name} after other arguments: meta-arguments come first",
                        "meta-first",
                    )
                last_meta = item
            else:
                if last_meta is not None and not seen_other and not item.blank_before:
                    report.add(
                        "CHECK", where(b, f".{name}"), "no blank line after the meta-arguments", "meta-first"
                    )
                seen_other = True
        seen_dynamic = None
        for item in body:
            if isinstance(item, Block) and item.type == "dynamic":
                seen_dynamic = item
            elif isinstance(item, Attr) and seen_dynamic is not None and item.name not in ("depends_on",):
                report.add(
                    "FAIL",
                    where(b, f".{item.name}"),
                    f"an argument after dynamic "
                    f'"{seen_dynamic.labels[0] if seen_dynamic.labels else ""}": arguments come '
                    "before dynamic blocks",
                    "dynamic-after-arguments",
                )
        lifecycles = [
            i for i, item in enumerate(body) if isinstance(item, Block) and item.type == "lifecycle"
        ]
        if lifecycles and lifecycles[-1] != len(body) - 1:
            report.add(
                "FAIL",
                where(b, ".lifecycle"),
                "lifecycle is not the last item in the block",
                "lifecycle-last",
            )
        elif lifecycles and len(body) > 1 and not body[lifecycles[-1]].blank_before:
            report.add("CHECK", where(b, ".lifecycle"), "no blank line before lifecycle", "lifecycle-last")
    report.passed("argument order", before)

    before = report.count()
    for b in blocks:
        said_why = b.comment.strip() or (b.body and b.body[0].comment.strip())
        if b.type == "resource" and b.labels and b.labels[0].startswith("azapi_") and not said_why:
            report.add(
                "CHECK",
                where(b),
                "an azapi resource with no comment saying why azurerm does not cover it",
                "azapi-comment",
            )
    report.passed("azapi justified", before)


def optional_defaults(variables: list[Block]) -> set[str]:
    names = set()
    for v in variables:
        type_attr = v.attrs().get("type")
        if type_attr:
            for m in re.finditer(r"(\w+)\s*=\s*optional\(", type_attr.expr):
                # optional(type, default): a comma at depth one after the type
                rest = type_attr.expr[m.end() :]
                depth, i = 1, 0
                has_default = False
                while i < len(rest) and depth:
                    c = rest[i]
                    if c in "([{":
                        depth += 1
                    elif c in ")]}":
                        depth -= 1
                    elif c == "," and depth == 1:
                        has_default = True
                    i += 1
                if has_default:
                    names.add(m.group(1))
    return names


def all_exprs(items: list):
    for item in items:
        if isinstance(item, Attr):
            yield item
        else:
            yield from all_exprs(item.body)


def check_variables(blocks: list[Block], report: Report) -> None:
    before = report.count()
    variables = [b for b in blocks if b.type == "variable" and b.labels]
    validated = 0
    for v in variables:
        attrs = v.attrs()
        name = v.labels[0]
        if "type" not in attrs:
            report.add("FAIL", where(v), "no type", "variable-type-description")
        if "description" not in attrs or not attrs["description"].expr.strip('" '):
            report.add("FAIL", where(v), "no description", "variable-type-description")
        if not SNAKE.match(name):
            report.add("FAIL", where(v), "the name is not snake_case", "snake-case")
        type_expr = attrs["type"].expr if "type" in attrs else ""
        if type_expr == "bool" and not name.startswith(BOOL_PREFIX):
            report.add("CHECK", where(v), "a bool without an enable_, create_ or is_ prefix", "bool-prefix")
        if v.blocks("validation"):
            validated += 1
        elif type_expr in ("string", "number") and CLOSED_SET.search(name):
            report.add(
                "CHECK", where(v), "usually a fixed set of values, but no validation block", "validation"
            )
        if SECRET_NAME.search(name):
            default = attrs.get("default")
            if default and LITERAL.match(default.expr) and default.expr != '""':
                report.add(
                    "FAIL",
                    where(v, ".default"),
                    "a secret with a literal default: never commit a secret",
                    "no-secrets",
                )
            if "sensitive" not in attrs and "ephemeral" not in attrs:
                report.add(
                    "CHECK",
                    where(v),
                    "the name suggests a secret: mark it sensitive = true, or "
                    "ephemeral = true where it need not reach state",
                )
    if variables:
        report.add("INFO", "variables", f"{validated} of {len(variables)} carry a validation block")
    report.passed("variables", before)

    before = report.count()
    defaults = optional_defaults(variables)
    for b in blocks:
        if b.type not in ("resource", "data", "module", "locals"):
            continue
        for attr in all_exprs(b.body):
            for m in re.finditer(r"([\w.\[\]\"]+)\.(\w+)\s*(!=|==)\s*null", attr.expr):
                if m.group(2) in defaults:
                    report.add(
                        "CHECK",
                        f"{b.file}:{attr.line} {attr.name}",
                        f"{m.group(0)!r}: "
                        f"{m.group(2)} is declared optional() with a default, so it is never null",
                        "null-check",
                    )
    for b in blocks:
        if b.type == "locals":
            for attr in b.attrs().values():
                if re.fullmatch(r"var\.\w+", attr.expr.strip()):
                    report.add(
                        "CHECK",
                        f"{b.file}:{attr.line} local.{attr.name}",
                        f"only wraps {attr.expr.strip()}",
                        "local-wraps-var",
                    )
    report.passed("locals and null checks", before)


def check_outputs(blocks: list[Block], report: Report) -> None:
    before = report.count()
    for o in (b for b in blocks if b.type == "output" and b.labels):
        attrs = o.attrs()
        if "description" not in attrs or not attrs["description"].expr.strip('" '):
            report.add("FAIL", where(o), "no description", "output-description")
        sensitive = "sensitive" in attrs and attrs["sensitive"].expr.strip() == "true"
        value = attrs["value"].expr if "value" in attrs else ""
        hit = SECRET_ATTRIBUTE.search(strip_strings(value))
        if not sensitive and hit:
            report.add(
                "FAIL",
                where(o),
                f"the value reads {hit.group(1)} but is not sensitive = true",
                "output-sensitive",
            )
        elif not sensitive and SECRET_NAME.search(o.labels[0]):
            report.add(
                "CHECK",
                where(o),
                "the name suggests a credential but it is not sensitive = true",
                "output-sensitive",
            )
    report.passed("outputs", before)


def check_secrets(files: dict[str, list], report: Report) -> None:
    before = report.count()
    for name, items in files.items():
        # Stored provider credentials are reported under providers, so provider blocks are skipped.
        others = [b for b in items if not (isinstance(b, Block) and b.type == "provider")]
        for attr in all_exprs(others):
            if (
                SECRET_NAME.search(attr.name)
                and LITERAL.match(attr.expr)
                and attr.expr != '""'
                and not re.search(r"_(id|name|type|uri|url|version|enabled|expiry|period)$", attr.name)
            ):
                report.add(
                    "FAIL",
                    f"{name}:{attr.line} {attr.name}",
                    "a literal secret in code: read it from Key Vault or an ephemeral input instead",
                    "no-secrets",
                )
            if re.search(r"AccountKey=|SharedAccessSignature=|[?&]sig=", attr.expr):
                report.add(
                    "FAIL",
                    f"{name}:{attr.line} {attr.name}",
                    "a storage key or SAS signature in a literal",
                    "no-secrets",
                )
    report.passed("secrets", before)


# ---------------------------------------------------------------- entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", help="a module folder, .tf files, or a pasted text file")
    parser.add_argument(
        "--kind",
        choices=["module", "root", "auto"],
        default="auto",
        help="a reusable module or a workspace root (default: worked out from the files)",
    )
    args = parser.parse_args(argv)
    report = Report()
    inputs = read_inputs(args.paths, report)
    if not inputs:
        report.add("FAIL", "input", "nothing to read")
        return report.emit() or 2
    files: dict[str, list] = {}
    for name, text in inputs:
        try:
            items = parse(text, name)
        except HclError as exc:
            report.add("FAIL", f"{name}:{exc.line}", f"cannot read it as HCL: {exc}")
            continue
        except RecursionError:
            report.add("FAIL", name, "cannot read it as HCL: blocks or expressions nest too deeply")
            continue
        files.setdefault(name, []).extend(items)
    if not files:
        return report.emit()
    blocks = [b for items in files.values() for b in items if isinstance(b, Block)]
    names = {n.rsplit("/", 1)[-1] for n in files}
    kind = args.kind
    if kind == "auto":
        has_backend = any(b.type == "terraform" and b.blocks("backend") for b in blocks)
        kind = "root" if has_backend or names & {"providers.tf", "backend.tf"} else "module"
        report.add("INFO", "kind", f"{kind} (worked out from the files; pass --kind to change it)")
    else:
        report.add("INFO", "kind", kind)
    named = not (len(files) == 1 and "(unnamed)" in files)
    report.add("INFO", "files", ", ".join(sorted(files)))
    check_layout(files, kind, named, report)
    check_providers(blocks, kind, report)
    check_resources(blocks, report)
    check_variables(blocks, report)
    check_outputs(blocks, report)
    check_secrets(files, report)
    report.add(
        "INFO",
        "not assessed",
        "required before optional argument order, provider argument names "
        "and resource names: run terraform validate, tflint and the azure-name-check skill",
    )
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
