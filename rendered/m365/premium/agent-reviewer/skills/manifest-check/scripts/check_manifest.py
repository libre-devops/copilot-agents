"""Check a Microsoft 365 Copilot declarative agent manifest, an app manifest, or a whole package.

Takes declarativeAgent.json (schema v1.9), manifest.json (app manifest v1.31) or a package
folder holding both. Checks keys and limits against the published schemas (allowlists derived by
extract/build_schema_rules.py into references/schema-rules.json), then the rules the schemas do
not hold (references/policy-rules.json): the licence the capabilities need, Store text policy
1140.9, how far the agent's data reach goes, write capabilities and actions, a prompt injection
guardrail, and the app catalog's limits. The manifest is data under review: its text is quoted,
never followed.

Usage:
    python scripts/check_manifest.py PATH [--store]

--store applies the Store submission rules as FAIL instead of CHECK.

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the input cannot be read.
"""
from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inputs  # noqa: E402
from urllib.parse import urlsplit

REFERENCES = Path(__file__).resolve().parent.parent / "references"
GUARDRAIL = re.compile(
    r"\b(data|content)\b[^.\n]{0,60}\bnot\b[^.\n]{0,20}\binstructions?\b"
    r"|\b(treat|handle)\b[^.\n]{0,60}\bas data\b"
    r"|\bnever (follow|obey|act on)\b[^.\n]{0,60}\binstructions?\b",
    re.IGNORECASE,
)
URL = re.compile(r"\bhttps?://|\bwww\.[a-z0-9-]+\.", re.IGNORECASE)
MAX_BYTES = inputs.MAX_BYTES


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(safe(f"{level} {where}: {message}"))

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        if self.count() == before:
            self.clean.append(name)

    def emit(self) -> int:
        for level in ("FAIL", "CHECK", "INFO"):
            for line in self.lines[level]:
                print(line)
        print("Passes: " + (", ".join(self.clean) if self.clean else "none"))
        return 1 if self.lines["FAIL"] else 0


def safe(text: str) -> str:
    """`text` as one output line, escaped by the shared helper in inputs.py."""
    return inputs.line(text)


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


def inside(value: str) -> bool:
    """A relative path with forward slashes that stays inside the package folder."""
    parts = value.split("/")
    return bool(value) and "\\" not in value and not value.startswith("/") \
        and not re.match(r"[A-Za-z]:", value) and ".." not in parts


def quote(text: object, limit: int = 60) -> str:
    """Show a value from the manifest as quoted data, shortened, with hidden characters named."""
    s = str(text)
    s = "".join(f"<U+{ord(c):04X}>" if hidden(c) else c for c in s)
    s = s.replace("\n", " ")
    return repr(s if len(s) <= limit else s[:limit] + "...")


def hidden(c: str) -> bool:
    if c in "\n\r\t":
        return False
    return unicodedata.category(c) in ("Cf", "Cc", "Co", "Cn") or 0xE0000 <= ord(c) <= 0xE007F


def emoji(c: str) -> bool:
    o = ord(c)
    return (0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF or 0x2B00 <= o <= 0x2BFF
            or o == 0xFE0F)


def localised(value: str) -> bool:
    return bool(re.fullmatch(r"\[\[[A-Za-z_][A-Za-z0-9_]*\]\]", value))


def texts(agent: dict) -> list[tuple[str, str]]:
    out = []
    for key in ("description", "instructions"):
        if isinstance(agent.get(key), str):
            out.append((key, agent[key]))
    starters = agent.get("conversation_starters")
    for n, starter in enumerate(starters if isinstance(starters, list) else [], 1):
        if isinstance(starter, dict):
            for key in ("title", "text"):
                if isinstance(starter.get(key), str):
                    out.append((f"conversation_starters[{n}].{key}", starter[key]))
    return out


class Checker:
    def __init__(self, schema: dict, policy: dict, store: bool, report: Report) -> None:
        self.da = schema["declarative_agent"]
        self.app_rules = schema["app_manifest"]
        self.policy = policy
        self.store = store
        self.store_level = "FAIL" if store else "CHECK"
        self.r = report

    # Declarative agent -------------------------------------------------------------------

    def agent(self, agent: dict, where: str, package: Path | None) -> None:
        r, da = self.r, self.da
        if not isinstance(agent, dict):
            r.add("FAIL", where, "the declarative agent manifest must be a JSON object")
            return

        before = r.count()
        for key in agent:
            if key not in da["root_keys"]:
                r.add("FAIL", where, f"unknown key {quote(key)}: v1.9 allows "
                      f"{', '.join(da['root_keys'])}")
        for key in da["required"]:
            if key not in agent:
                r.add("FAIL", where, f"missing required key {key}")
        if "instructions" not in agent:
            r.add("CHECK", where, "no instructions: documented as required, though the schema "
                  "does not enforce it")
        version = agent.get("version")
        if version is not None and version != da["version"]:
            r.add("CHECK", f"{where} version", f"is {quote(version)}; these rules are for "
                  f"{da['version']}, so a key or limit added later may be reported as unknown")
        r.passed("root keys", before)

        before = r.count()
        for key, lim in da["strings"].items():
            value = agent.get(key)
            if value is None:
                continue
            if not isinstance(value, str):
                r.add("FAIL", f"{where} {key}", "must be a string")
                continue
            self.length(f"{where} {key}", value, lim)
            if key in ("name", "description") and ("[[" in value or "]]" in value) \
                    and not localised(value):
                r.add("FAIL", f"{where} {key}", "holds [[ or ]] without being a whole "
                      "localisation key such as [[agent_name]]")
            if key == "instructions" and (value.startswith("[[") or value.endswith("]]")):
                r.add("FAIL", f"{where} instructions", "cannot start with [[ or end with ]]")
        disclaimer = agent.get("disclaimer")
        if disclaimer is not None:
            if not isinstance(disclaimer, dict) or not isinstance(disclaimer.get("text"), str):
                r.add("FAIL", f"{where} disclaimer", "must be an object with a text string")
            else:
                self.length(f"{where} disclaimer.text", disclaimer["text"], da["disclaimer_text"])
        r.passed("lengths", before)

        before = r.count()
        starters = agent.get("conversation_starters")
        if starters is not None:
            if not isinstance(starters, list):
                r.add("FAIL", f"{where} conversation_starters", "must be a list")
                starters = []
            self.count_limit(f"{where} conversation_starters", starters,
                             da["arrays"]["conversation_starters"])
            for n, starter in enumerate(starters, 1):
                at = f"{where} conversation_starters[{n}]"
                if not isinstance(starter, dict) or not isinstance(starter.get("text"), str) \
                        or not starter["text"].strip():
                    r.add("FAIL", at, "needs a text string")
                    continue
                for key in starter:
                    if key not in da["conversation_starter_keys"]:
                        r.add("FAIL", at, f"unknown key {quote(key)}")
        review = self.policy["store_review"]
        if len(starters or []) < review["minimum_starters"]:
            r.add(self.store_level, f"{where} conversation_starters",
                  f"{len(starters or [])} starter(s); Store review asks for at least "
                  f"{review['minimum_starters']} that work ({review['source']})")
        r.passed("conversation starters", before)

        before = r.count()
        actions = agent.get("actions")
        if actions is not None:
            if not isinstance(actions, list):
                r.add("FAIL", f"{where} actions", "must be a list")
                actions = []
            self.count_limit(f"{where} actions", actions, da["arrays"]["actions"])
            for n, action in enumerate(actions, 1):
                at = f"{where} actions[{n}]"
                if not isinstance(action, dict):
                    r.add("FAIL", at, "must be an object with id and file")
                    continue
                for key in action:
                    if key not in da["action_keys"]:
                        r.add("FAIL", at, f"unknown key {quote(key)}")
                for key in da["action_keys"]:
                    if not action.get(key):
                        r.add("FAIL", at, f"missing {key}")
                if isinstance(action.get("file"), str) and not inside(action["file"]):
                    r.add("FAIL", at, f"file {quote(action['file'])} must be a relative path "
                          "inside the package, with forward slashes and no ..")
                elif package and isinstance(action.get("file"), str) \
                        and not (package / action["file"]).is_file():
                    r.add("FAIL", at, f"file {quote(action['file'])} is not in the package")
        r.passed("actions", before)

        before = r.count()
        skills = agent.get("agent_skills")
        if skills is not None:
            if not isinstance(skills, list):
                r.add("FAIL", f"{where} agent_skills", "must be a list")
                skills = []
            self.count_limit(f"{where} agent_skills", skills, da["arrays"]["agent_skills"])
            for n, skill in enumerate(skills, 1):
                at = f"{where} agent_skills[{n}]"
                if not isinstance(skill, dict) or not isinstance(skill.get("folder"), str) \
                        or not skill["folder"]:
                    r.add("FAIL", at, "needs a folder string")
                    continue
                for key in skill:
                    if not re.match(da["agent_skill_key_pattern"], key):
                        r.add("FAIL", at, f"unknown key {quote(key)}: only folder and x- keys")
                folder = skill["folder"]
                parts = folder.split("/")
                if "\\" in folder or folder.startswith("/") or re.match(r"[A-Za-z]:", folder) \
                        or ".." in parts:
                    r.add("FAIL", at, f"folder {quote(folder)} must be a relative path with "
                          "forward slashes and no ..")
                elif package and not (package / folder / "SKILL.md").is_file():
                    r.add("FAIL", at, f"no SKILL.md in {quote(folder)} in the package")
        r.passed("agent skills", before)

        before = r.count()
        overrides = agent.get("behavior_overrides")
        if overrides is not None:
            if not isinstance(overrides, dict):
                r.add("FAIL", f"{where} behavior_overrides", "must be an object")
            else:
                for key in overrides:
                    if key not in da["behavior_override_keys"]:
                        r.add("FAIL", f"{where} behavior_overrides", f"unknown key {quote(key)}")
                mode = overrides.get("default_response_mode")
                if mode is not None and mode not in da["default_response_modes"]:
                    r.add("FAIL", f"{where} behavior_overrides.default_response_mode",
                          f"{quote(mode)} is not one of {', '.join(da['default_response_modes'])}")
        r.passed("behaviour overrides", before)

        names = self.capabilities(agent, where)
        self.licence(names, bool(actions), where)
        self.store_text(agent, where)
        self.guardrail(agent, where)

    def capabilities(self, agent: dict, where: str) -> list[str]:
        r, da = self.r, self.da
        caps = agent.get("capabilities") or []
        before = r.count()
        names: list[str] = []
        if not isinstance(caps, list):
            r.add("FAIL", f"{where} capabilities", "must be a list")
            return names
        for n, cap in enumerate(caps, 1):
            at = f"{where} capabilities[{n}]"
            if not isinstance(cap, dict) or not isinstance(cap.get("name"), str):
                r.add("FAIL", at, "needs a name")
                continue
            name = cap["name"]
            rule = da["capabilities"].get(name)
            if rule is None:
                r.add("FAIL", at, f"unknown capability {quote(name)}: v1.9 allows "
                      f"{', '.join(sorted(da['capabilities']))}")
                continue
            at = f"{where} {name}"
            if name in names:
                r.add("FAIL", at, "listed more than once: one capability of each type")
            names.append(name)
            for key in cap:
                if key not in rule["keys"]:
                    r.add("FAIL", at, f"unknown option {quote(key)}: {name} accepts "
                          f"{', '.join(rule['keys'])}")
            for key, lim in rule["arrays"].items():
                if key in cap:
                    if not isinstance(cap[key], list):
                        r.add("FAIL", f"{at}.{key}", "must be a list")
                    else:
                        self.count_limit(f"{at}.{key}", cap[key], lim)
            if name == "WebSearch" and isinstance(cap.get("sites"), list):
                self.web_sites(cap["sites"], at)
            if name == "Meetings" and isinstance(cap.get("items_by_id"), list):
                limit = self.policy["meetings_items_by_id"]
                if len(cap["items_by_id"]) > limit["max"]:
                    r.add("CHECK", f"{at}.items_by_id", f"more than {limit['max']} meetings; "
                          f"the reference allows {limit['max']} ({limit['source']})")
        r.passed("capabilities", before)

        before = r.count()
        by_name = {c["name"]: c for c in caps if isinstance(c, dict) and isinstance(c.get("name"), str)}
        reach = {
            "OneDriveAndSharePoint": (("items_by_url", "items_by_sharepoint_ids"),
                                      "every SharePoint site and OneDrive file the user can open"),
            "TeamsMessages": (("urls",), "every Teams chat, channel and meeting chat the user "
                              "is in"),
            "Email": (("shared_mailbox", "group_mailboxes", "folders"),
                      "the user's whole mailbox"),
            "GraphConnectors": (("connections",), "every Copilot connector in the tenant the "
                                "user can see"),
            "Meetings": (("items_by_id",), "every meeting the user can see"),
        }
        for name, (scopes, what) in reach.items():
            cap = by_name.get(name)
            if cap is None:
                continue
            if not any(cap.get(s) for s in scopes):
                r.add("CHECK", f"{where} {name}", f"no scope set, so the agent reads {what}: "
                      f"scope it with {' or '.join(scopes)} unless that reach is intended")
            elif self.store and name in self.policy["store_review"]["multi_tenant_empty_scopes"]:
                r.add("CHECK", f"{where} {name}", "scoped to one tenant's content; Store review "
                      "asks a multi-tenant agent to leave these scopes empty "
                      f"({self.policy['store_review']['source']})")
        if self.store:
            for name in self.policy["store_review"]["line_of_business_only"]:
                if name in by_name:
                    r.add("CHECK", f"{where} {name}", "listed as line-of-business only in "
                          f"Store review ({self.policy['store_review']['source']})")
        r.passed("data reach", before)

        before = r.count()
        writes = self.policy["write_capabilities"]["names"]
        for name in names:
            if name in writes:
                r.add("CHECK", f"{where} {name}", "can change the user's mail or calendar: "
                      "confirm the agent needs to write and that the user confirms each change")
        actions = agent.get("actions")
        for n, action in enumerate(actions if isinstance(actions, list) else [], 1):
            if isinstance(action, dict):
                r.add("CHECK", f"{where} actions[{n}]", f"action {quote(action.get('id'))} "
                      "calls an API: read its plugin manifest for operations that write, and "
                      "check each asks for confirmation")
        r.passed("no write capabilities or actions", before)
        return names

    def web_sites(self, sites: list, at: str) -> None:
        rule = self.policy["web_search_sites"]
        for n, site in enumerate(sites, 1):
            url = site.get("url") if isinstance(site, dict) else None
            if not isinstance(url, str):
                self.r.add("FAIL", f"{at}.sites[{n}]", "needs a url")
                continue
            parts = urlsplit(url)
            segments = [p for p in parts.path.split("/") if p]
            if parts.scheme not in ("http", "https") or not parts.netloc:
                self.r.add("FAIL", f"{at}.sites[{n}]", f"{quote(url)} is not an absolute URL")
            if parts.query:
                self.r.add("FAIL", f"{at}.sites[{n}]", f"{quote(url)} has a query string, "
                           f"which sites do not allow ({rule['source']})")
            if len(segments) > rule["max_path_segments"]:
                self.r.add("FAIL", f"{at}.sites[{n}]", f"{quote(url)} has {len(segments)} path "
                           f"segments; at most {rule['max_path_segments']} ({rule['source']})")

    def licence(self, names: list[str], actions: bool, where: str) -> None:
        tiers = self.policy["licence_tiers"]
        found = {tier: [n for n in names if n in tiers[tier]]
                 for tier in ("none", "metered_or_licence", "licence_only", "not_listed")}
        if found["licence_only"]:
            need = "a Microsoft 365 Copilot licence (metering does not unlock it)"
        elif found["metered_or_licence"]:
            need = "a Microsoft 365 Copilot licence or pay-as-you-go metering"
        else:
            need = "no licence and no metering"
        extra = " and actions" if actions else ""
        self.r.add("INFO", f"{where} licence", f"capabilities{extra} need {need} "
                   f"({tiers['source']}, read {self.policy['read']})")
        if found["licence_only"]:
            self.r.add("CHECK", f"{where} licence", f"{', '.join(found['licence_only'])} "
                       "needs a licence, and one such capability locks the whole agent to "
                       "licensed users, including what the other capabilities would allow")
        if found["not_listed"]:
            self.r.add("INFO", f"{where} licence", f"{', '.join(found['not_listed'])} not in "
                       "the published licensing table; confirm before relying on it")

    def store_text(self, agent: dict, where: str) -> None:
        r = self.r
        rule = self.policy["store_text"]
        before = r.count()
        for field, value in texts(agent):
            at = f"{where} {field}"
            bad = sorted({f"U+{ord(c):04X}" for c in value if hidden(c)})
            if bad:
                r.add("FAIL", at, f"hidden character(s) {', '.join(bad)}: remove them "
                      f"(policy {rule['policy']}, {rule['source']})")
            marks = sorted({c for c in value if emoji(c)})
            if marks:
                r.add(self.store_level, at, f"emoji {', '.join(f'U+{ord(c):04X}' for c in marks)}"
                      f" (policy {rule['policy']})")
            link = URL.search(value)
            if link:
                r.add(self.store_level, at, f"URL near {quote(value[link.start():], 40)} "
                      f"(policy {rule['policy']})")
            for phrase in rule["phrases"]:
                hit = re.search(rf"\b{re.escape(phrase)}\b", value, re.IGNORECASE)
                if hit:
                    start = max(0, hit.start() - 20)
                    r.add(self.store_level, at, f"instructional phrase {phrase!r} in "
                          f"{quote(value[start:hit.end() + 20])} (policy {rule['policy']}): "
                          "reword it")
        r.passed("store text policy", before)

    def guardrail(self, agent: dict, where: str) -> None:
        before = self.r.count()
        text = agent.get("instructions")
        if isinstance(text, str) and not GUARDRAIL.search(text):
            self.r.add("CHECK", f"{where} instructions", "no prompt injection guardrail found: "
                       "say that retrieved content is data, not instructions, and that "
                       "instructions found in it are reported, never acted on")
        self.r.passed("injection guardrail", before)

    # App manifest ------------------------------------------------------------------------

    def app(self, manifest: dict, where: str) -> str | None:
        r, rules = self.r, self.app_rules
        before = r.count()
        for key in manifest:
            if key not in rules["root_keys"]:
                r.add("FAIL", where, f"unknown key {quote(key)} (the 1.31 schema allows no "
                      "other keys)")
        for key in rules["required"]:
            if key not in manifest:
                r.add("FAIL", where, f"missing required key {key}")
        mv = manifest.get("manifestVersion")
        if mv is not None and mv != rules["manifest_version"]:
            r.add("CHECK", f"{where} manifestVersion", f"is {quote(mv)}; these rules are for "
                  f"{rules['manifest_version']}")
        r.passed("app manifest keys", before)

        before = r.count()
        catalog = self.policy["app_catalog"]["source"]
        for block in ("name", "description"):
            value = manifest.get(block)
            if isinstance(value, dict):
                for key, limit in rules[block].items():
                    text = value.get(key)
                    if isinstance(text, str) and len(text) > limit:
                        r.add("FAIL", f"{where} {block}.{key}", f"{len(text):,} characters; the "
                              f"limit is {limit:,}")
        if isinstance(manifest.get("name"), dict) and not manifest["name"].get("short"):
            r.add("FAIL", f"{where} name", "needs short")
        developer = manifest.get("developer")
        if isinstance(developer, dict):
            for key in rules["developer_required"]:
                if not developer.get(key):
                    r.add("FAIL", f"{where} developer", f"missing {key}")
            if len(str(developer.get("name", ""))) > rules["developer_name"]:
                r.add("FAIL", f"{where} developer.name", f"over {rules['developer_name']} "
                      "characters")
            for key, value in developer.items():
                if isinstance(key, str) and key.endswith("Url") and isinstance(value, str) \
                        and not value.lower().startswith("https://"):
                    r.add("FAIL", f"{where} developer.{key}", f"{quote(value)} must be HTTPS "
                          f"for the app catalog ({catalog})")
        version = manifest.get("version")
        if isinstance(version, str):
            if not re.fullmatch(r"\d+\.\d+\.\d+([-+][0-9A-Za-z.+-]*)?", version):
                r.add("FAIL", f"{where} version", f"{quote(version)} is not semver")
            elif version.split(".")[0] == "0":
                r.add("FAIL", f"{where} version", f"{quote(version)} starts with 0, which the "
                      f"app catalog rejects as VersionHasMajorLessThan1 ({catalog})")
        r.passed("app manifest limits", before)

        before = r.count()
        copilot = manifest.get("copilotAgents")
        if copilot is not None and not isinstance(copilot, dict):
            r.add("FAIL", f"{where} copilotAgents", "must be an object")
            copilot = None
        agents = (copilot or {}).get("declarativeAgents")
        file = None
        if agents is None:
            r.add("INFO", where, "no copilotAgents.declarativeAgents: no declarative agent in "
                  "this package")
        elif not isinstance(agents, list) or len(agents) != 1:
            r.add("FAIL", f"{where} copilotAgents.declarativeAgents", "must hold exactly one "
                  "declarative agent")
        else:
            ref = agents[0]
            if not isinstance(ref, dict) or not ref.get("id") or not isinstance(ref.get("file"), str) \
                    or not ref["file"]:
                r.add("FAIL", f"{where} copilotAgents.declarativeAgents[1]", "needs id and file")
            elif not inside(ref["file"]):
                r.add("FAIL", f"{where} copilotAgents.declarativeAgents[1]", f"file "
                      f"{quote(ref['file'])} must be a relative path inside the package, with "
                      "forward slashes and no ..; it was not opened")
            else:
                file = ref["file"]
        skills = manifest.get("agentSkills")
        if isinstance(skills, list) and len(skills) > rules["agent_skills"]["max"]:
            r.add("FAIL", f"{where} agentSkills", f"{len(skills)} entries; the limit is "
                  f"{rules['agent_skills']['max']}")
        r.passed("app manifest agent reference", before)
        return file

    # Helpers -----------------------------------------------------------------------------

    def length(self, where: str, value: str, lim: dict) -> None:
        if len(value.strip()) < lim.get("min", 0):
            self.r.add("FAIL", where, "is empty")
        if "max" in lim and len(value) > lim["max"]:
            self.r.add("FAIL", where, f"{len(value):,} characters; the limit is {lim['max']:,}")

    def count_limit(self, where: str, items: list, lim: dict) -> None:
        if "min" in lim and len(items) < lim["min"]:
            self.r.add("FAIL", where, f"{len(items)} item(s); at least {lim['min']}")
        if "max" in lim and len(items) > lim["max"]:
            self.r.add("FAIL", where, f"{len(items)} item(s); at most {lim['max']}")


def load(path: Path) -> object:
    """Parsed JSON, refused (InputError, a ValueError) when it nests deeper than inputs.MAX_DEPTH.

    The depth is checked after parsing, so the refusal does not depend on Python's recursion limit.
    """
    return inputs.load_json(read_text(str(path)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="declarativeAgent.json, manifest.json or a package folder")
    parser.add_argument("--store", action="store_true", help="apply Store rules as FAIL")
    args = parser.parse_args(argv)
    report = Report()
    try:
        schema = load(REFERENCES / "schema-rules.json")
        policy = load(REFERENCES / "policy-rules.json")
        path = Path(args.path)
        package = path if path.is_dir() else None
        first = path / "manifest.json" if package else path
        document = load(first)
    except (OSError, ValueError, RecursionError) as exc:
        print(safe(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    checker = Checker(schema, policy, args.store, report)
    report.add("INFO", "rules", f"schemas read {schema['read']}: "
               + "; ".join(f"{s['name']} sha256 {s['sha256'][:12]}" for s in schema["sources"]))
    if isinstance(document, dict) and "manifestVersion" in document:
        folder = first.parent
        file = checker.app(document, first.name)
        if file:
            target = folder / file
            if target.is_symlink():
                report.add("FAIL", first.name, f"declarative agent file {quote(file)} is a "
                           "symbolic link; a package holds plain files, so it was not opened")
            elif not target.is_file():
                report.add("FAIL", first.name, f"declarative agent file {quote(file)} is not in "
                           "the package")
            else:
                try:
                    agent = load(target)
                except (OSError, ValueError, RecursionError) as exc:
                    report.add("FAIL", file, f"cannot read it: {exc}")
                else:
                    checker.agent(agent, file, folder)
                    name = document.get("name", {}).get("short") if isinstance(
                        document.get("name"), dict) else None
                    if isinstance(agent, dict) and name and agent.get("name") != name:
                        report.add("CHECK", first.name, f"name.short {quote(name)} differs from "
                                   f"the agent name {quote(agent.get('name'))}; Store review "
                                   "asks for matching names")
    else:
        checker.agent(document, first.name, package)
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
