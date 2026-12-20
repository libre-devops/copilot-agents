# How the exclusion check works

The check reads each exclusion, works out its platform (a backslash, drive letter or `%` means
Windows; a leading `/` means Linux or macOS; otherwise `--platform`), and runs six checks. Every
exclusion also gets an `INFO` line with its blast radius.

## Matching paths

Windows values are compared in lower case with system variables expanded to what LocalSystem
resolves them to, and a trailing `\` or `\*` dropped (Microsoft lists `C:\Temp`, `C:\Temp\` and
`C:\Temp\*` as one entry). `*` and `?` match within one folder. Placeholders on Microsoft's list
(`<UserProfileName>`, the `Contoso` program folder) match any one folder name; in the exclusion
under review they are literal.

| Relation | Meaning | Result |
|---|---|---|
| is | the exclusion is the listed folder | `FAIL` |
| covers | the listed folder sits under the exclusion, so the exclusion includes it | `FAIL` |
| inside | the exclusion sits under a listed folder other than the root | `CHECK` |

## Checks

| Check | What it finds |
|---|---|
| never-exclude lists | listed folders (is or covers), folders under them, listed extensions (`.gif`, `.jpg`, `.jpeg` and `.png` are a `CHECK`: Microsoft allows them with strict update policies), `*.ext` in a folder for a listed extension, listed processes by image name or full path |
| form and scope | a file name without a path (`FAIL` on Windows, `CHECK` on Linux and macOS), image-name process exclusions, wildcards in an image name, extension exclusions (they apply everywhere) |
| wildcards and variables | more than six wildcards (variables count), a wildcard for the drive letter, variables that resolve elsewhere for LocalSystem or are not in Microsoft's table |
| contextual syntax | no backslash before the colon, keywords or values in the wrong case or unknown, the same keyword with two values (ANDed, so never true), contextual exclusions on Linux or macOS |
| server roles | a value equal to a built-in or automatic Windows Server role exclusion |
| record | no owner, justification or review date, a review date that has passed, duplicates, one list for several workloads |

## What it cannot see

- Whether the evidence is real, or whether a narrower exclusion would fix it.
- Which roles a server has, and whether automatic exclusions are turned off.
- Exclusions set elsewhere: per-rule ASR exclusions, indicators, other policies.
- Mapped drive letters and symbolic links. Exclude the real network path, and on Linux a hard link
  (rules `mapped-drives` and `symlinks`).

## Sources

Each line ends with the Microsoft Learn page and section behind it, as `[Learn, page: section]`.
`references/exclusion-rules.json` holds the page URLs and each rule in our own words. It keeps
facts only, not the pages' text, because a licence to copy that text cannot be confirmed.
