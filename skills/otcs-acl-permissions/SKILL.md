---
name: otcs-acl-permissions
description: OpenText Content Management rights model — the five core rights, explicit vs inherited permissions, group resolution order, and examples for reading and setting ACLs via the REST API.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, permissions, acl, security, access-control]
---

# OpenText Content Management ACL Permissions

## Trigger

Load this skill when:
- Checking whether a user or group can access a specific node
- Granting or revoking permissions on folders or documents
- Diagnosing "403 Forbidden" or "access denied" errors
- Propagating permissions from a parent node to its children
- Auditing permission configurations across the repository

## Overview

OpenText Content Management uses an ACL (Access Control List) model where every node carries explicit permission entries that are evaluated in a defined resolution order. Permissions can be inherited from a parent (by default) or set explicitly to override. Understanding the difference between inherited and explicit entries — and how group membership is resolved — is essential for both correct API calls and access troubleshooting.

## Key Concepts

### The Five Core Rights

OTCS has a layered set of rights. The five most important for API interactions:

| Right | API Flag | What it controls |
|---|---|---|
| **See** | `see` | Node is visible in the repository; user can navigate to it |
| **See Contents** | `see_contents` | Can list children of a container (folder/workspace) |
| **Modify** | `modify` | Can rename, describe, and add new versions |
| **Edit Attributes** | `edit_attributes` | Can write category/attribute values |
| **Edit Permissions** | `edit_permissions` | Can change the ACL on the node |

Additional rights exist (reserve, delete, add_major_version, etc.) but the five above cover the majority of API use cases.

### Explicit vs Inherited Permissions

- **Inherited:** A node takes its permissions from its parent by default. Adding a user to a folder grants them the same access to all children unless overridden.
- **Explicit:** Setting permissions directly on a node overrides inheritance for that node. The node's ACL then stands alone — changes to the parent no longer flow down.

```
/Projects (owner: alice, group: engineers — Modify)
  /Project-Alpha (inherits from /Projects)
    /Confidential (EXPLICIT: only bob — Modify; alice loses access)
```

### Permission Types in the API

The REST API organizes permissions into named slots:

| Permission Type | Applies To |
|---|---|
| `owner` | The node's owner user |
| `group` | The node's owner group |
| `public` | All authenticated users ("Everyone") |
| `custom` | Explicitly named users and groups |

### Group Resolution Order

When evaluating effective rights for a user:
1. Owner rights (if user is the node owner)
2. Owner group rights (if user belongs to the owner group)
3. Custom ACL entries — most permissive entry wins (OTCS does not deny-override)
4. Public rights (Everyone)

**There are no explicit deny entries.** Rights accumulate — you cannot subtract rights granted by a higher-priority group. To restrict access, remove the user/group from permissive entries rather than adding a deny.

## Patterns

### Pattern: Read ACL on a Node

```http
GET /otcs/cs.exe/api/v2/nodes/{node_id}/permissions
OTCSTicket: <ticket>
```

Response:
```json
{
  "results": {
    "data": {
      "owner": {
        "permissions": {
          "see": true,
          "see_contents": true,
          "modify": true,
          "edit_attributes": true,
          "edit_permissions": true,
          "delete": true
        },
        "right_id": 1001,
        "type": "owner"
      },
      "group": {
        "permissions": {
          "see": true,
          "see_contents": true,
          "modify": false,
          "edit_attributes": false,
          "edit_permissions": false
        },
        "right_id": 2001,
        "type": "group"
      },
      "public": {
        "permissions": { "see": false }
      },
      "custom": [
        {
          "right_id": 3001,
          "right_name": "bob",
          "type": "user",
          "permissions": {
            "see": true,
            "see_contents": true,
            "modify": true,
            "edit_attributes": true
          }
        }
      ]
    }
  }
}
```

### Pattern: Grant Read Access to a User

```http
PUT /otcs/cs.exe/api/v2/nodes/{node_id}/permissions/custom
Content-Type: application/x-www-form-urlencoded

body={
  "permissions": [
    {
      "right_id": 3002,
      "type": "user",
      "permissions": {
        "see": true,
        "see_contents": true,
        "modify": false,
        "edit_attributes": false,
        "edit_permissions": false,
        "delete": false
      }
    }
  ],
  "apply_to": "self"
}
```

### Pattern: Propagate Permissions to All Subitems

Set `apply_to` to `"self_and_sub"` to write the ACL to the node and all descendants:

```python
payload = {
    "permissions": [...],
    "apply_to": "self_and_sub",
}
requests.put(
    f"{base_url}/api/v2/nodes/{node_id}/permissions/custom",
    data={"body": json.dumps(payload)},
    headers={"OTCSTicket": ticket},
)
```

**Warning:** This is a bulk operation. On deep trees it can be slow and generates significant audit log entries. Prefer inheritance over explicit propagation when possible.

### Pattern: Check Effective Access Before an Operation

Use the permissions endpoint to pre-flight access before attempting a write:

```python
acl = client.get_acl(node_id)
custom = {e["right_id"]: e for e in acl["results"]["data"].get("custom", [])}
user_entry = custom.get(user_id, {})
can_edit = user_entry.get("permissions", {}).get("edit_attributes", False)
```

## Error Handling

| Error | Meaning | Resolution |
|---|---|---|
| `403 Forbidden` on GET | User cannot see the node | Check `see` right; may need owner or admin to grant |
| `403 Forbidden` on PUT permissions | User lacks `edit_permissions` right | Requires node owner, owner group with edit_permissions, or admin |
| `404 Not Found` | Node does not exist | Verify node ID |
| Custom entry not saving | `right_id` may refer to a deleted user/group | Validate user/group exists first |

## Common Pitfalls

- **No deny mechanism:** You cannot deny access to a subgroup of a group. Use separate groups or explicit custom entries instead.
- **Implicit inheritance break:** Setting any explicit permission on a node breaks inheritance from the parent — the parent's ACL no longer flows down. Always include all desired entries when writing explicit permissions.
- **Propagation performance:** `apply_to: self_and_sub` on a folder with thousands of documents blocks the request thread. Schedule during low-traffic periods or use background jobs.
- **Group expansion at evaluation time:** OTCS resolves group membership dynamically. A user added to a group immediately gains access — no cache invalidation needed. Conversely, removing a user from a group immediately revokes access.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — write contract and authentication
- [acl-aware-retrieval](../acl-aware-retrieval/SKILL.md) — enforcing OTCS ACL in RAG pipelines
