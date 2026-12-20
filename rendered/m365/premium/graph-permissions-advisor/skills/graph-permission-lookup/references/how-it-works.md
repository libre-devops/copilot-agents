# How the lookup works

## The data

`graph-paths.json` is built from `permissions/new/permissions.json` in Microsoft's
microsoft-graph-devx-content repository, the data behind Graph Explorer and the Graph permissions
reference. For every permission it keeps the privilege level (1 least to 5 most, which Microsoft
calls a hint) and whether admin consent is needed, per scheme. For every path and method it keeps
the permissions allowed, the schemes each is marked least privileged for, any `AlsoRequires` text
as published, and any query the path depends on.

Schemes: `D` delegated for a work or school account, `P` delegated for a personal Microsoft
account, `A` application.

## Matching a call

1. The host, `/v1.0` or `/beta`, the query string and any fragment are dropped. A dropped query is
   a `CHECK`, because a few paths need one.
2. Path-based addressing (`/drive/root:/folder/file.txt:/content`) is read as `{id}` segments, and
   key syntax (`users('a@b.c')`) as `users/{id}`. Both are a `CHECK`.
3. The call is compared with every published path of the same length. Text segments must match
   (case-insensitive); an `{id}` in the call matches only an `{id}` in the path. The path with the
   most matching text segments wins. Two equal winners are a `CHECK`.

## Choosing the least privileged permission

Within each scheme the lookup takes the permissions the data marks least privileged and sorts them
by privilege level, then by whether the operation part writes, then by name. The Graph naming
pattern is `{resource}.{operation}.{constraint}`, and `ReadWrite` means read, create, update and
delete, so `User.Read.All` is listed before `User.ReadWrite.All` when both are marked least at the
same level. Two that are still equal are a `CHECK`: choose by what the app does.

When no permission is marked least, the one with the lowest level is shown with a `CHECK`.

## Narrower options

| Option | What it limits | Set up by |
|---|---|---|
| A permission with a narrow constraint (`AppFolder`, `OwnedBy`, `Selected`, `Shared`) on the same path | The objects the app created, was given, or that were shared with the user | Granting that permission instead |
| `Sites.Selected` and the other Selected scopes | Only the sites, lists, items or files the app is then granted one by one | An admin grants the app each site or item after consent |
| Resource-specific consent (RSC) | The teams, chats, meetings or users where the app is installed | The Teams app manifest; owners or admins consent at install |
| RBAC for Applications in Exchange Online | A set of mailboxes, by management scope or administrative unit | An Exchange administrator; the Entra grant must then be removed, or the scope has no effect |
| An Entra role at administrative unit scope | The users, groups or devices in that unit | A Privileged Role Administrator assigns the role to the service principal |

Exchange RBAC for Applications replaces Application Access Policies. Changes take from 30 minutes
to 2 hours to apply. See
[RBAC for Applications in Exchange Online](https://learn.microsoft.com/en-us/exchange/permissions-exo/application-rbac).

## What it cannot see

- Whether the API itself is in preview, has licence requirements, or needs a separate role: read
  the API's own page.
- Permissions on other APIs, such as SharePoint REST or Exchange Web Services.
- What a tenant has already granted.
