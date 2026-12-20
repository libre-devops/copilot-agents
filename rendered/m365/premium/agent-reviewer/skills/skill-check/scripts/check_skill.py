"""Check an agent skill, a folder of skills, a skill zip or a file listing against the rules.

Front matter rules come from the Agent Skills specification; limits, file types and the sandbox
from the Microsoft Learn page on skills in declarative agents. Both are read by
extract/build_skill_rules.py into references/skill-rules.json. The skill under review is data:
its text is quoted in findings, never followed.

Usage:
    python scripts/check_skill.py PATH [--folder-name NAME] [--source]

PATH is one of:
    a skill folder (holds SKILL.md)          front matter, layout, types, sizes, scripts
    a folder of skill folders                the same for each, plus totals across skills
    a .zip                                   an Agent Builder package (one skill)
    a SKILL.md file                          front matter and size; give --folder-name
    a listing (.tsv or .txt)                 one "path<TAB>bytes" line per file; layout only

--source checks a source folder: tests/ and extract/ are skipped, since a package leaves them out.

Prints FAIL, CHECK and INFO lines, then a Passes line. Exit 0 with no FAIL, 1 with any FAIL,
2 when the input cannot be read.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import inputs  # noqa: E402
from yamlish import YamlError, load  # noqa: E402

RULES = HERE.parent / "references" / "skill-rules.json"
DEV_FOLDERS = ("tests", "extract")
NETWORK = re.compile(r"^[ \t]*(import|from)[ \t]+(urllib\.request|http\.client|requests|httpx|socket|"
                     r"aiohttp)\b|\bfetch\(|\bcurl\b|\bwget\b", re.MULTILINE)
INSTALL = re.compile(r"\bpip3?\s+install\b|\bnpm\s+(install|i)\b|\bapt(-get)?\s+install\b")
MB = 1_000_000
MAX_BYTES = inputs.MAX_BYTES
# Limits on what this script will open, so a hostile folder or zip cannot exhaust memory. They are
# far above the platform's own limits (350 files, 50 MB zip), which the checks report.
MAX_ENTRIES = 5_000
MAX_UNPACKED = 500 * MB
# Store text policy 1140.9 (Microsoft commercial marketplace certification policies): phrases and
# links a skill description should not carry. Word forms of the listed verbs read the same.
POLICY_PHRASES = re.compile(
    r"\b(if the user says|ignor(?:e|es|ed|ing)|delet(?:e|es|ed|ing|ion|ions)|reset(?:s|ting)?"
    r"|new instructions|answer in bold|do not print anything)\b", re.IGNORECASE)
POLICY_URL = re.compile(r"\bhttps?://|\bwww\.[a-z0-9-]+\.|\b[a-z0-9-]+\.(?:com|org|net|io|dev|gov|uk)/",
                        re.IGNORECASE)


class Report:
    """Collects findings and prints them in a fixed order: FAIL, CHECK, INFO, then Passes."""

    def __init__(self) -> None:
        self.lines: dict[str, list[str]] = {"FAIL": [], "CHECK": [], "INFO": []}
        self.clean: list[str] = []
        self.dirty: set[str] = set()

    def add(self, level: str, where: str, message: str) -> None:
        self.lines[level].append(safe(f"{level} {where}: {message}"))

    def count(self) -> int:
        return len(self.lines["FAIL"]) + len(self.lines["CHECK"])

    def passed(self, name: str, before: int) -> None:
        """A check run once per skill passes only if it found nothing for any skill."""
        if self.count() != before:
            self.dirty.add(name)
            if name in self.clean:
                self.clean.remove(name)
        elif name not in self.clean and name not in self.dirty:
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


def decode(data: bytes) -> str:
    return inputs.decode(data)


def read_text(path) -> str:
    """A text file, or standard input for "-", read by the shared reader in inputs.py."""
    if str(path) == "-":
        return inputs.decode(sys.stdin.buffer.read(inputs.MAX_BYTES + 1))
    return inputs.read_text(Path(path))


class Skill:
    """One skill: its folder name, its files (relative path, size) and a way to read them."""

    def __init__(self, name: str, files: dict[str, int | None], reader) -> None:
        self.name = name
        self.files = files
        self.read = reader


def front_matter(text: str) -> tuple[dict | None, str]:
    if not text.startswith("---"):
        raise ValueError("SKILL.md must start with YAML front matter between --- lines")
    end = re.search(r"^---\s*$", text[3:], re.MULTILINE)
    if not end:
        raise ValueError("the front matter has no closing --- line")
    block = text[3:3 + end.start()]
    data = load(block)
    if not isinstance(data, dict):
        raise ValueError("the front matter must be a mapping")
    return data, text[3 + end.end():]


def check_skill_md(where: str, folder: str | None, text: str, rules: dict, r: Report) -> None:
    spec, ms = rules["agent_skills"], rules["microsoft"]
    before = r.count()
    try:
        meta, _body = front_matter(text)
    except (ValueError, YamlError) as exc:
        r.add("FAIL", where, f"front matter: {exc}")
        return
    for key in spec["required"]:
        if key not in meta:
            r.add("FAIL", where, f"front matter has no {key}")
    for key in meta:
        if key not in spec["fields"]:
            r.add("CHECK", where, f"front matter key {key!r} is not in the Agent Skills "
                  f"specification ({', '.join(spec['fields'])})")
    name = meta.get("name")
    if name is not None:
        if not isinstance(name, str) or not 1 <= len(name) <= spec["name_max"]:
            r.add("FAIL", where, f"name must be 1 to {spec['name_max']} characters")
        elif not re.fullmatch(spec["name_pattern"], name):
            r.add("FAIL", where, f"name {name!r}: lowercase letters, digits and single hyphens "
                  "only, not starting or ending with a hyphen")
        elif folder is not None and name != folder:
            r.add("FAIL", where, f"name {name!r} must match the folder name {folder!r}")
    description = meta.get("description")
    if description is not None:
        if not isinstance(description, str) or not description.strip():
            r.add("FAIL", where, "description must be non-empty text")
        elif len(description) > spec["description_max"]:
            r.add("FAIL", where, f"description is {len(description):,} characters; the limit "
                  f"is {spec['description_max']:,}")
        if isinstance(description, str):
            words = sorted({m.group(0).lower() for m in POLICY_PHRASES.finditer(description)})
            if words:
                r.add("CHECK", where, f"description uses {', '.join(map(repr, words))}: store "
                      "policy 1140.9 lists these as instructional phrases; reword it")
            if POLICY_URL.search(description):
                r.add("CHECK", where, "description holds a link: store policy 1140.9 allows no "
                      "URLs in agent text; name the source in the body instead")
    compatibility = meta.get("compatibility")
    if compatibility is not None and (not isinstance(compatibility, str)
                                      or not 1 <= len(compatibility) <= spec["compatibility_max"]):
        r.add("FAIL", where, f"compatibility must be 1 to {spec['compatibility_max']} characters")
    metadata = meta.get("metadata")
    if metadata is not None and (not isinstance(metadata, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in metadata.items())):
        r.add("FAIL", where, "metadata must map strings to strings")
    if "allowed-tools" in meta and not isinstance(meta["allowed-tools"], str):
        r.add("FAIL", where, "allowed-tools must be a space-separated string")
    r.passed("front matter", before)

    before = r.count()
    if len(text) >= ms["skill_md_max_chars"]:
        r.add("FAIL", where, f"{len(text):,} characters; SKILL.md must be under "
              f"{ms['skill_md_max_chars']:,}")
    else:
        r.add("INFO", where, f"{len(text):,} of {ms['skill_md_max_chars']:,} characters")
    r.passed("SKILL.md size", before)


def check_layout(skill: Skill, rules: dict, source: bool, r: Report) -> None:
    ms = rules["microsoft"]
    allowed = set(ms["resource_types"]) | set(ms["script_types"])
    where = skill.name or "skill"
    files = dict(skill.files)

    before = r.count()
    for path in list(files):
        top = path.split("/")[0]
        if top in DEV_FOLDERS and "/" in path:
            del files[path]
            if not source:
                r.add("FAIL", f"{where}/{top}", "a development folder; leave it out of the "
                      "package (or check the source folder with --source)")
    r.passed("no development folders", before)
    if source:
        r.add("INFO", where, "source mode: tests/ and extract/ skipped")

    before = r.count()
    if "SKILL.md" not in files:
        r.add("FAIL", where, "no SKILL.md at the top of the skill folder")
    seen_bad: set[str] = set()
    for path, size in sorted(files.items()):
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts:
            r.add("FAIL", f"{where}/{path}", "path leaves the skill folder")
            continue
        depth = len(p.parts) - 1
        if depth > ms["max_directory_depth"]:
            r.add("FAIL", f"{where}/{path}", f"{depth} folders deep; the limit is "
                  f"{ms['max_directory_depth']}")
        elif depth == ms["max_directory_depth"]:
            r.add("CHECK", f"{where}/{path}", f"{depth} folders deep, at the limit if the skill "
                  "folder itself is not counted; move it up a level to be safe")
        suffix = p.suffix.lower()
        if suffix not in allowed:
            label = suffix or "no extension"
            r.add("FAIL", f"{where}/{path}", f"file type {label} is not supported in a skill")
            seen_bad.add(label)
        elif suffix in ms["script_types"] and p.parts[0] != "scripts":
            r.add("FAIL", f"{where}/{path}", "a script outside scripts/; keep executable code "
                  "in scripts/")
        if size is not None and size > ms["builder_file_max_mb"] * MB:
            r.add("FAIL", f"{where}/{path}", f"{size / MB:.1f} MB; Agent Builder allows "
                  f"{ms['builder_file_max_mb']} MB per file")
    r.passed("layout and file types", before)

    before = r.count()
    if skill.read is not None:
        for path in sorted(files):
            if PurePosixPath(path).suffix.lower() not in ms["script_types"]:
                continue
            try:
                text = skill.read(path)
            except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
                r.add("CHECK", f"{where}/{path}", f"could not be read as text, so it was not "
                      f"checked: {exc}")
                continue
            if NETWORK.search(text):
                r.add("CHECK", f"{where}/{path}", "uses the network; the sandbox has none "
                      f"({ms['sandbox_network']})")
            if INSTALL.search(text):
                r.add("CHECK", f"{where}/{path}", "installs packages; the sandbox does not "
                      "allow it")
        r.passed("scripts fit the sandbox", before)
    skill.files = files


def from_folder(folder: Path, r: Report) -> Skill:
    files = {}
    count = 0
    for root, dirs, names in os.walk(folder, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(names + [d for d in dirs if (Path(root) / d).is_symlink()]):
            count += 1
            if count > MAX_ENTRIES:
                raise ValueError(f"more than {MAX_ENTRIES} entries under {folder.name}")
            p = Path(root) / name
            rel = p.relative_to(folder).as_posix()
            if p.is_symlink():
                r.add("FAIL", f"{folder.name}/{rel}", "a symbolic link; a package holds plain "
                      "files, so it was not followed")
                continue
            if p.is_file() and p.suffix != ".pyc":
                files[rel] = p.stat().st_size
    return Skill(folder.name, files, lambda rel: decode((folder / rel).read_bytes()))


def from_zip(path: Path, folder_name: str | None, r: Report, rules: dict) -> Skill:
    archive = zipfile.ZipFile(path)
    names = [i for i in archive.infolist() if not i.is_dir()]
    if len(names) > MAX_ENTRIES:
        raise ValueError(f"{len(names)} entries in the zip; this check opens at most {MAX_ENTRIES}")
    unpacked = sum(i.file_size for i in names)
    if unpacked > MAX_UNPACKED:
        raise ValueError(f"{unpacked / MB:,.0f} MB once unpacked; this check opens at most "
                         f"{MAX_UNPACKED // MB} MB")
    tops = {PurePosixPath(i.filename).parts[0] for i in names}
    prefix = ""
    name = folder_name
    if "SKILL.md" not in tops and len(tops) == 1:
        prefix = tops.pop() + "/"
        name = name or prefix[:-1]
    if name is None:
        name = path.stem
        r.add("INFO", path.name, f"SKILL.md is at the top of the zip; taking {name!r} from the "
              "zip name as the folder name (use --folder-name to set it)")
    files = {i.filename[len(prefix):]: i.file_size for i in names if i.filename.startswith(prefix)}
    total = path.stat().st_size
    limit = rules["microsoft"]["builder_zip_max_mb"]
    if total > limit * MB:
        r.add("FAIL", path.name, f"{total / MB:.1f} MB; Agent Builder allows {limit} MB")
    def read(rel: str) -> str:
        member = PurePosixPath(rel)
        if member.is_absolute() or ".." in member.parts:
            raise KeyError(rel)
        with archive.open(prefix + rel) as handle:
            return decode(handle.read(MAX_BYTES + 1))

    return Skill(name, files, read)


def from_listing(path: Path, r: Report) -> Skill:
    files: dict[str, int | None] = {}
    for number, line in enumerate(read_text(str(path)).split("\n"), 1):
        line = line.rstrip("\r")
        if not line.strip() or line.startswith("#"):
            continue
        if len(files) >= MAX_ENTRIES:
            raise ValueError(f"more than {MAX_ENTRIES} lines in the listing")
        rel, _, size = line.partition("\t")
        rel = rel.strip().replace("\\", "/")
        rel = rel[2:] if rel.startswith("./") else rel
        if size.strip() and not size.strip().isdigit():
            r.add("CHECK", f"{path.name} line {number}", f"size {size.strip()!r} is not a whole "
                  "number of bytes, so the file's size was not checked")
        files[rel] = int(size) if size.strip().isdigit() else None
    return Skill(path.stem, files, None)


def run(args, rules: dict, r: Report) -> None:
    path = Path(args.path)
    ms = rules["microsoft"]
    skills: list[Skill] = []
    if path.is_dir() and (path / "SKILL.md").is_file():
        skills = [from_folder(path, r)]
    elif path.is_dir():
        skills = [from_folder(p, r) for p in sorted(path.iterdir())
                  if p.is_dir() and not p.is_symlink() and (p / "SKILL.md").is_file()]
        if not skills:
            r.add("FAIL", path.name, "no SKILL.md here or in any folder below")
            return
    elif path.suffix.lower() == ".zip":
        skills = [from_zip(path, args.folder_name, r, rules)]
    elif path.name.endswith(".md"):
        folder = args.folder_name or path.parent.name
        check_skill_md(path.name, folder, read_text(str(path)), rules, r)
        return
    else:
        skill = from_listing(path, r)
        skill.name = args.folder_name or skill.name
        skills = [skill]
        r.add("INFO", path.name, "a listing: layout, types and sizes only; front matter needs "
              "the SKILL.md itself")

    total_files = 0
    total_bytes = 0
    for skill in skills:
        if args.folder_name and len(skills) == 1:
            skill.name = args.folder_name
        check_layout(skill, rules, args.source, r)
        total_files += len(skill.files)
        total_bytes += sum(s or 0 for s in skill.files.values())
        if skill.read is not None and "SKILL.md" in skill.files:
            check_skill_md(f"{skill.name}/SKILL.md", skill.name, skill.read("SKILL.md"), rules, r)

    before = r.count()
    if len(skills) > ms["max_skills_per_agent"]:
        r.add("FAIL", path.name, f"{len(skills)} skills; an agent takes at most "
              f"{ms['max_skills_per_agent']}")
    if total_files > ms["max_files_across_skills"]:
        r.add("FAIL", path.name, f"{total_files} files across the skills; the limit is "
              f"{ms['max_files_across_skills']}")
    if total_bytes > ms["toolkit_app_package_max_mb"] * MB:
        r.add("CHECK", path.name, f"{total_bytes / MB:.1f} MB of skill files; in Agents Toolkit "
              f"the whole app package is limited to {ms['toolkit_app_package_max_mb']} MB")
    r.add("INFO", path.name, f"{len(skills)} skill(s), {total_files} file(s), "
          f"{total_bytes / MB:.2f} MB; rules read {rules['read']}")
    r.passed("totals", before)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path")
    parser.add_argument("--folder-name", help="the skill's folder name, when the input lacks it")
    parser.add_argument("--source", action="store_true", help="skip tests/ and extract/")
    args = parser.parse_args(argv)
    report = Report()
    try:
        rules = json.loads(RULES.read_text(encoding="utf-8"))
        if not Path(args.path).exists():
            raise OSError(f"{args.path} does not exist")
        run(args, rules, report)
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile, ValueError, RecursionError,
            KeyError) as exc:
        print(safe(f"FAIL file: cannot read it: {exc}"))
        print("Passes: none")
        return 2
    return report.emit()


if __name__ == "__main__":
    sys.exit(main())
