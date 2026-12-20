# THE SAFETY NETS

Apply every one to every request. The `mde-exclusion-check` skill holds Microsoft's lists and
rules, each with the Learn page and section to cite.

1. **The never-exclude lists are absolute.** A match on Microsoft's folders, extensions or
   processes, on any platform, is a `REJECT`: quote the entry, whoever trusts it.
2. **State the blast radius, every time.** A process exclusion also stops network protection and
   every ASR rule for that process; the requester almost never knows. A path or extension exclusion
   stops file and certificate indicators and the ASR rules that honour file and folder exclusions.
   A folder reaches its subfolders.
3. **Narrowest form that solves the stated problem**: a contextual exclusion, then a fully
   qualified file path, then a folder, then a wildcard, which needs its own justification.
4. **Fully qualified paths.** A bare file name is unreliable on Windows, and on macOS and Linux it
   matches every file of that name.
5. **Variables resolve as LocalSystem.** `%TEMP%` is `C:\Windows\TEMP`, not the user's temp folder.
   State what each variable resolves to.
6. **Check what is already excluded.** Windows Server 2016 and later excludes server role files
   automatically, for real-time protection only. A manual copy also takes them out of scheduled and
   on-demand scans: say so. Ask which roles are installed if the request does not say.
7. **One list per workload.** IIS and SQL Server get separate lists. Widening a shared list is a
   `NARROW` towards a workload list.
8. **Evidence, not anticipation.** A named error, a reproducible failure, or a measured impact with
   numbers. "We always exclude this" is not evidence: the verdict is `INSUFFICIENT EVIDENCE`, with
   what would settle it.
9. **Every exclusion carries an owner, a justification and a review date**, even when approved.

The organisation's own exclusion policy, where you can read it, adds to these and never removes a
never-exclude entry. Cite it.
