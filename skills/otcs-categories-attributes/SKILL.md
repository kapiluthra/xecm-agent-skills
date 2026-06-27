---
name: otcs-categories-attributes
description: OpenText Content Management category and attribute operations — the {category_id}_{attribute_id} key pattern, single vs multi-value attributes, and examples for setting, updating, and clearing attribute values.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, categories, attributes, metadata]
---

# OpenText Content Management Categories & Attributes

## Trigger

Load this skill when:
- Reading metadata attributes from any node
- Writing or updating category attribute values
- Clearing attribute values
- Mapping display names to API key patterns (`{category_id}_{attribute_id}`)
- Handling multi-value attributes or date/user-type attributes

## Overview

OpenText Content Management stores structured metadata through a category-attribute model. Categories are templates (defined in the administration area) that group related attributes. When applied to a node, the attribute values are stored and retrieved using a compound key pattern. Getting the key pattern right is the single most common source of metadata write failures.

## Key Concepts

### The Key Pattern

Every attribute in the API is identified by its category ID and its position within that category:

```
{category_id}_{attribute_id}
```

- `category_id`: the node ID of the category definition (e.g., `12345`)
- `attribute_id`: the 1-based position of the attribute within the category — **starts at 2** (position 1 is reserved for the category's own name field)

**Examples:**
- Category ID `12345`, first attribute → key `12345_2`
- Category ID `12345`, second attribute → key `12345_3`
- Category ID `67890`, first attribute → key `67890_2`

```python
def attr_key(category_id: int, attribute_position: int) -> str:
    """attribute_position is 1-based (1 = first user attribute → ID 2)."""
    return f"{category_id}_{attribute_position + 1}"
```

### Attribute Data Types

| OTCS Type | API Representation | Notes |
|---|---|---|
| Text | `"string value"` | Plain string |
| Integer | `42` | JSON number |
| Date | `"2025-03-15T00:00:00"` | ISO 8601; time portion ignored for date fields |
| User | `1001` | Integer user ID |
| Boolean | `true` / `false` | JSON boolean |
| Multi-value text | `["val1", "val2"]` | JSON array |
| Multi-value user | `[1001, 1002]` | Array of user IDs |

### Single vs Multi-Value Attributes

Single-value attributes accept a scalar. Multi-value attributes must always be sent as arrays — sending a scalar to a multi-value field is silently ignored or causes a 400.

To clear a multi-value attribute, send an empty array `[]`. To clear a single-value attribute, send `null` or an empty string depending on the data type.

## Patterns

### Pattern: Apply a Category to a Node

```http
POST /otcs/cs.exe/api/v2/nodes/{node_id}/categories
Content-Type: application/x-www-form-urlencoded

body={
  "category_id": 12345,
  "roles": {
    "categories": {
      "12345": {
        "12345_2": "Project Alpha",
        "12345_3": "2025-06-01T00:00:00",
        "12345_4": ["Draft", "Under Review"]
      }
    }
  }
}
```

### Pattern: Update Attributes on an Applied Category

Use PUT to replace all attribute values within a category. Omitting an attribute key clears it.

```http
PUT /otcs/cs.exe/api/v2/nodes/{node_id}/categories/{category_id}
Content-Type: application/x-www-form-urlencoded

body={
  "roles": {
    "categories": {
      "12345": {
        "12345_2": "Project Alpha — Final",
        "12345_3": "2025-09-30T00:00:00",
        "12345_4": ["Approved"]
      }
    }
  }
}
```

### Pattern: Read All Categories and Their Values

```http
GET /otcs/cs.exe/api/v2/nodes/{node_id}/categories
OTCSTicket: <ticket>
```

Response (abbreviated):
```json
{
  "results": [
    {
      "data": {
        "categories": {
          "12345": {
            "12345_2": "Project Alpha",
            "12345_3": "2025-06-01T00:00:00",
            "12345_4": ["Draft", "Under Review"],
            "12345_2_name": "Project Name",
            "12345_3_name": "Due Date",
            "12345_4_name": "Status"
          }
        }
      }
    }
  ]
}
```

The `{key}_name` fields provide the human-readable attribute labels — useful for display but not needed for writes.

### Pattern: Clear a Single Attribute

```python
client.update_category(node_id, category_id=12345, attributes={
    "12345_2": None,      # clear a text attribute
    "12345_4": [],        # clear a multi-value attribute
})
```

### Pattern: Discovering Category IDs

If you have a display name but not the category ID, search by category name:

```http
GET /otcs/cs.exe/api/v2/search?where=OTName:"Document Metadata"&type=131
OTCSTicket: <ticket>
```

Node type 131 is the Category object type. The returned node ID is the `category_id` to use in attribute keys.

### Pattern: Bulk Attribute Write Across Multiple Nodes

```python
nodes = [12345, 12346, 12347]
attributes = {
    "99001_2": "Bulk Department",
    "99001_3": True,
}
for node_id in nodes:
    try:
        client.update_category(node_id, category_id=99001, attributes=attributes)
    except requests.HTTPError as exc:
        if exc.response.status_code == 404:
            # Category not applied yet — apply it first
            client.set_category(node_id, category_id=99001, attributes=attributes)
        else:
            raise
```

## Error Handling

| Error | Meaning | Resolution |
|---|---|---|
| `400 Bad Request` | Malformed body or wrong data type for attribute | Check key pattern and data type table above |
| `404 Not Found` on category endpoint | Category not applied to node | Use POST to apply it first, then PUT to update |
| `409 Conflict` | Category already applied (on POST) | Use PUT instead of POST |
| Attribute silently not saved | Wrong key pattern or off-by-one on attribute ID | Verify `{cat_id}_{attr_id}` — attr IDs start at 2 |

## Common Pitfalls

- **Attribute ID starts at 2:** The most common mistake. The first user-visible attribute in a category is always `{category_id}_2`. There is no `_1` user attribute.
- **PUT clears omitted keys:** A PUT replaces the entire category payload. If you only include `12345_2`, all other attributes in category 12345 are cleared. Use partial updates carefully or always send the full set.
- **Category must be applied before updating:** PUT to a category that hasn't been applied returns 404. POST first, then PUT for subsequent updates.
- **Multi-value fields need arrays even for single values:** Sending `"Draft"` instead of `["Draft"]` for a multi-value field may silently fail or be rejected.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — write contract and authentication
- [smart-metadata-suggester](../smart-metadata-suggester/SKILL.md) — AI-driven attribute value suggestions
- [otcs-sql-tuning](../otcs-sql-tuning/SKILL.md) — querying attribute data in the database directly
