---
name: otcs-rest-api
description: OpenText Content Management REST API — authentication ticket flow, node CRUD, the application/x-www-form-urlencoded + body JSON-string write contract, pagination, and error handling.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, rest-api, authentication, nodes, crud]
---

# OpenText Content Management REST API

## Trigger

Load this skill when:
- Authenticating against OpenText Content Management
- Creating, reading, updating, or deleting any node (document, folder, workspace)
- Uploading or downloading document versions
- Writing category attributes or permissions via the API
- Handling API errors or decoding HTTP status codes

Do NOT load this skill when:
- The task is purely about ACL logic → use `otcs-acl-permissions`
- The task is purely about category attribute patterns → use `otcs-categories-attributes`

## Overview

OpenText Content Management exposes a REST API at `/otcs/cs.exe/api/v1` and `/api/v2`. All authenticated requests require an `OTCSTicket` header obtained via the auth endpoint. Write operations (POST/PUT/PATCH) use a non-standard content type: the body is sent as an `application/x-www-form-urlencoded` form with a single field named `body` whose value is a JSON string. Getting this contract wrong is the most common source of 400 errors.

## Key Concepts

### Authentication Ticket Flow

OTCS uses a session ticket rather than API keys or OAuth. Tickets expire after inactivity (default: 30 minutes). Re-authenticate on 401 responses.

```http
POST /otcs/cs.exe/api/v1/auth
Content-Type: application/x-www-form-urlencoded

username=svc-account&password=<password>
```

Response:
```json
{ "ticket": "64b4e3a1c2d...long-hex-string..." }
```

Subsequent requests:
```http
GET /otcs/cs.exe/api/v2/nodes/12345
OTCSTicket: 64b4e3a1c2d...long-hex-string...
Accept: application/json
```

### The Write Contract

**Critical:** POST, PUT, and PATCH requests to `/api/v2/` must use `application/x-www-form-urlencoded` with the JSON payload serialized as a string in a field named `body`. Standard `application/json` bodies are rejected with `400 Bad Request` on most v2 endpoints.

```python
import json, requests

# CORRECT
requests.post(
    "https://otcs.example.com/otcs/cs.exe/api/v2/nodes",
    headers={"OTCSTicket": ticket},
    data={"body": json.dumps({"type": 136, "parent_id": 12345, "name": "My Folder"})},
)

# WRONG — will return 400
requests.post(
    "https://otcs.example.com/otcs/cs.exe/api/v2/nodes",
    headers={"OTCSTicket": ticket, "Content-Type": "application/json"},
    json={"type": 136, "parent_id": 12345, "name": "My Folder"},
)
```

### Node Types

| Type ID | Description |
|---------|-------------|
| 0 | Document |
| 136 | Folder |
| 1 | Shortcut |
| 258 | URL item |
| 848 | Business Workspace |

### v1 vs v2 Endpoints

- **v1** (`/api/v1/`): older, simpler responses, some operations only available here (e.g., auth, classic search)
- **v2** (`/api/v2/`): structured `results.data` envelope, richer metadata, preferred for new integrations

## Patterns

### Pattern: Get Node Properties

```http
GET /otcs/cs.exe/api/v2/nodes/{node_id}
OTCSTicket: <ticket>
```

Response envelope:
```json
{
  "results": {
    "data": {
      "properties": {
        "id": 12345,
        "name": "Annual Report 2025",
        "type": 0,
        "type_name": "Document",
        "parent_id": 67890,
        "create_date": "2025-03-01T09:00:00",
        "modify_date": "2025-11-15T14:32:00",
        "size": 204800,
        "owner_user_id": 1001
      }
    }
  }
}
```

### Pattern: Create a Folder

```http
POST /otcs/cs.exe/api/v2/nodes
OTCSTicket: <ticket>
Content-Type: application/x-www-form-urlencoded

body={"type":136,"parent_id":67890,"name":"2025 Reports","description":"Annual and quarterly reports"}
```

### Pattern: Create a Document (with version upload)

Step 1 — create the document node:
```http
POST /otcs/cs.exe/api/v2/nodes
Content-Type: application/x-www-form-urlencoded

body={"type":0,"parent_id":67890,"name":"Q1 Report.pdf"}
```

Step 2 — upload the first version (multipart):
```http
POST /otcs/cs.exe/api/v2/nodes/{new_node_id}/versions
OTCSTicket: <ticket>
Content-Type: multipart/form-data

file=<binary PDF content>
```

### Pattern: Rename a Node

```http
PATCH /otcs/cs.exe/api/v2/nodes/{node_id}
Content-Type: application/x-www-form-urlencoded

body={"name":"Q1 Report Final.pdf"}
```

### Pattern: Paginate a Folder's Children

```http
GET /otcs/cs.exe/api/v2/nodes/{node_id}/nodes?limit=100&page=1
OTCSTicket: <ticket>
```

Pagination metadata is in `collection.paging`:
```json
{
  "collection": {
    "paging": {
      "limit": 100,
      "page": 1,
      "page_total": 5,
      "range_max": 100,
      "range_min": 1,
      "total_count": 487
    }
  },
  "results": [...]
}
```

Iterate by incrementing `page` until `page >= page_total`.

## Error Handling

| HTTP Status | Typical Cause | Resolution |
|---|---|---|
| `400 Bad Request` | Malformed body (e.g., JSON sent as `application/json` instead of form body) | Ensure `Content-Type: application/x-www-form-urlencoded` and `body=<json-string>` |
| `401 Unauthorized` | Missing or expired OTCSTicket | Re-authenticate and retry once |
| `403 Forbidden` | Authenticated user lacks rights on the target node | Check ACL — see `otcs-acl-permissions` |
| `404 Not Found` | Node ID does not exist or was deleted | Verify node ID; check recycle bin |
| `409 Conflict` | Duplicate name in same folder (when naming enforcement is on) | Use a unique name or check before creating |
| `500 Internal Server Error` | Server-side fault; may indicate index corruption or DB issue | Check OTCS logs; see `otcs-index-health` |

## Common Pitfalls

- **Wrong content type on writes:** Using `Content-Type: application/json` fails silently or returns 400. Always use `application/x-www-form-urlencoded` with `body=<json-string>`.
- **Ticket expiry mid-operation:** Implement a retry-once on 401 with fresh authentication.
- **Assuming v1 and v2 response shapes match:** They differ significantly. The `results.data.properties` nesting is v2-specific.
- **Off-by-one on pagination:** `page` is 1-indexed. `offset`-style math: `page = (offset // limit) + 1`.
- **Node type 0 vs 144:** Both refer to documents in different API contexts. Use 0 for creation; the API may return 144 in some responses.

## Related Skills

- [otcs-acl-permissions](../otcs-acl-permissions/SKILL.md) — rights model and ACL operations
- [otcs-categories-attributes](../otcs-categories-attributes/SKILL.md) — setting metadata on nodes
- [otcs-search](../otcs-search/SKILL.md) — querying the repository
