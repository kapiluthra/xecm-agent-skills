---
name: skill-name-here
description: One-sentence description used in marketplace listings and agent routing — be specific about what this skill enables.
version: "1.0.0"
author: Your Name
tags: [opentext, otcs, add-more-tags]
---

# Skill Name

## Trigger

Load this skill when:
- [Specific condition 1 — be precise]
- [Specific condition 2]
- [Specific condition 3]

Do NOT load this skill when:
- [Condition that looks similar but should use a different skill]

## Overview

One paragraph explaining what this skill covers and why it matters in the OpenText Content Management / xECM context. Keep it grounded — avoid marketing language.

## Key Concepts

### Concept One

Explanation of the concept. Include the invariant or constraint that an agent must know to avoid mistakes.

```python
# Code example if applicable
```

### Concept Two

...

## Patterns

### Pattern: [Name of the pattern]

When to use this pattern and what it accomplishes.

**Request:**
```http
POST /otcs/cs.exe/api/v2/nodes
Content-Type: application/x-www-form-urlencoded

body={"type":0,"parent_id":12345,"name":"Example Document"}
```

**Response:**
```json
{
  "results": {
    "data": {
      "properties": {
        "id": 67890,
        "name": "Example Document",
        "type": 0
      }
    }
  }
}
```

## Error Handling

| Status / Error | Meaning | Resolution |
|---|---|---|
| `403 Forbidden` | Insufficient permissions | Check ACL on parent node |
| `404 Not Found` | Node ID does not exist | Verify node ID; check if deleted |

## Common Pitfalls

- **Pitfall 1:** Description of the mistake and how to avoid it.
- **Pitfall 2:** Description of the mistake and how to avoid it.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — required for all API interactions
- [otcs-acl-permissions](../otcs-acl-permissions/SKILL.md) — if this skill involves access control
