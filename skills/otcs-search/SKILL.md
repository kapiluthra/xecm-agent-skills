---
name: otcs-search
description: OpenText Content Management search API — Livelink query syntax, OTSQL, faceted vs full-text vs metadata search, result slicing, and pagination patterns.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, search, livelink, otsql, faceted-search, pagination]
---

# OpenText Content Management Search

## Trigger

Load this skill when:
- Running full-text search across the OTCS repository
- Filtering search results by metadata (category attributes)
- Building faceted search interfaces or result aggregations
- Paginating through large result sets
- Using OTSQL for structured query expressions
- Diagnosing missing or stale search results

## Overview

OpenText Content Management provides a search API that supports both free-text (Livelink query syntax) and structured metadata queries (OTSQL). The API endpoint is `/api/v2/search` (preferred) or the older `/api/v1/search`. Results are paginated; the total result count and paging metadata are returned in the response envelope.

## Key Concepts

### Livelink Query Syntax

The `where` parameter accepts Livelink query syntax — a boolean, phrase-based query language:

| Operator | Example | Meaning |
|---|---|---|
| AND | `annual AND report` | Both terms must appear |
| OR | `contract OR agreement` | Either term |
| NOT | `report NOT draft` | Exclude term |
| Phrase | `"annual report"` | Exact phrase |
| Wildcard | `report*` | Prefix wildcard |
| Field | `OTName:report` | Search in node name only |

**Common field names:**
- `OTName` — node name
- `OTParentID` — parent node ID
- `OTNodeType` — node type (e.g., `OTNodeType:0` for documents)
- `OTCreateDate` — creation date
- `OTModifyDate` — last modified date

### OTSQL

OTSQL allows SQL-like expressions for metadata filtering, mixed with Livelink text search:

```
where=annual report&where_facet=OTNodeType=0 AND OTModifyDate>'2025-01-01'
```

Comparison operators: `=`, `!=`, `<`, `>`, `<=`, `>=`
Date literals: ISO 8601 strings in single quotes

### Category Attribute Search

Search within specific category attributes using the `{category_id}_{attribute_id}` key:

```
where_facet=12345_2='Project Alpha'
```

Multiple attribute filters:
```
where_facet=12345_2='Project Alpha' AND 12345_4='Approved'
```

## Patterns

### Pattern: Basic Full-Text Search

```http
GET /otcs/cs.exe/api/v2/search?where=annual+report&limit=25&page=1
OTCSTicket: <ticket>
```

Response envelope:
```json
{
  "collection": {
    "paging": {
      "limit": 25,
      "page": 1,
      "page_total": 8,
      "total_count": 187
    }
  },
  "results": [
    {
      "data": {
        "properties": {
          "id": 12345,
          "name": "Annual Report 2025.pdf",
          "type": 0,
          "type_name": "Document",
          "parent_id": 67890,
          "modify_date": "2025-11-01T10:00:00"
        }
      }
    }
  ]
}
```

### Pattern: Metadata-Only Search (No Full Text)

Find all documents with a specific attribute value:

```http
GET /otcs/cs.exe/api/v2/search?where=*&where_facet=12345_4%3D'Approved'&limit=100
OTCSTicket: <ticket>
```

The `where=*` is a wildcard that matches all documents; `where_facet` provides the metadata filter.

### Pattern: Combined Full-Text + Metadata

```python
params = {
    "where": "annual report",
    "where_facet": "12345_2='Project Alpha' AND OTNodeType=0",
    "limit": 25,
    "page": 1,
}
resp = session.get(f"{base_url}/api/v2/search", params=params)
```

### Pattern: Faceted Search with Category Constraints

```http
GET /otcs/cs.exe/api/v2/search?where=report&facets=12345_4&limit=25
OTCSTicket: <ticket>
```

Facet counts appear in the response under `facets`:
```json
{
  "facets": {
    "12345_4": [
      {"value": "Approved", "count": 42},
      {"value": "Draft", "count": 15},
      {"value": "Under Review", "count": 8}
    ]
  }
}
```

### Pattern: Pagination Loop

```python
def search_all(client, query: str, page_size: int = 100) -> list:
    results = []
    page = 1
    while True:
        resp = client.session.get(
            f"{client.base_url}/api/v2/search",
            params={"where": query, "limit": page_size, "page": page},
        )
        resp.raise_for_status()
        data = resp.json()
        results.extend(data.get("results", []))
        paging = data.get("collection", {}).get("paging", {})
        if page >= paging.get("page_total", 1):
            break
        page += 1
    return results
```

### Pattern: Search Within a Specific Folder Subtree

```http
GET /otcs/cs.exe/api/v2/search?where=report&where_facet=OTParentID=67890&limit=25
OTCSTicket: <ticket>
```

Note: `OTParentID` matches immediate children only. For deep subtree search, use the node's volume ID filter or a custom search template.

### Pattern: Sort Results

```http
GET /otcs/cs.exe/api/v2/search?where=report&sort=OTModifyDate&sort_order=desc
OTCSTicket: <ticket>
```

Common sort fields: `OTName`, `OTModifyDate`, `OTCreateDate`, `OTSizeDisplay`, `OTScore` (relevance)

## Error Handling

| Error | Meaning | Resolution |
|---|---|---|
| `400 Bad Request` | Malformed query syntax | Check OTSQL operators and quote escaping |
| Empty results despite data existing | Search index is stale | See `otcs-index-health` skill |
| `where_facet` ignored | Attribute key pattern wrong | Verify `{cat_id}_{attr_id}` — IDs start at 2 |
| Timeout on large result set | Too many results without pagination | Reduce `limit` and use pagination |

## Common Pitfalls

- **Case sensitivity:** Livelink full-text search is case-insensitive by default; OTSQL string comparisons are case-sensitive. Use `LOWER()` for case-insensitive metadata matching.
- **Date format in OTSQL:** Dates must be quoted strings in ISO 8601 format: `OTModifyDate>'2025-01-01T00:00:00'`.
- **Wildcard leading characters:** Leading wildcards (`*report`) are disabled by default for performance reasons. Trailing wildcards work fine.
- **Stale results:** Full-text search indexes may lag behind real-time content by seconds to minutes depending on the indexing schedule. Metadata-only queries via the database are always current.
- **URL encoding:** The `where_facet` value often contains characters that need URL encoding (`=` → `%3D`, `'` → `%27`). Use `params` dict in requests to handle this automatically.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — authentication and request patterns
- [otcs-index-health](../otcs-index-health/SKILL.md) — diagnosing stale or missing search results
- [acl-aware-retrieval](../acl-aware-retrieval/SKILL.md) — enforcing permissions on search results in RAG pipelines
