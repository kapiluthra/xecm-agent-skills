---
name: otcs-index-health
description: OpenText Content Management search index health — iPool architecture, index rebuild triggers, OTSE error-code reference, and health-check queries.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, search, index, ipool, otse, health, administration]
---

# OpenText Content Management Index Health

## Trigger

Load this skill when:
- Search results are returning stale, missing, or incorrect results
- Planning an index rebuild or re-crawl operation
- Diagnosing OTSE (OpenText Search Engine) connectivity or corruption errors
- Monitoring search service health as part of operations
- Content was imported or migrated and is not appearing in search

## Overview

OpenText Content Management's full-text search is powered by an internal search engine (OTSE) that maintains an inverted index called the iPool. Content changes in OTCS do not immediately appear in search — they flow through an indexing pipeline. Understanding this pipeline is necessary to diagnose why content is missing, stale, or causing errors, and to decide between a targeted re-index versus a full rebuild.

## Key Concepts

### iPool Architecture

The iPool (Index Pool) is the OTSE's on-disk index structure:

```
OTCS Content Store
      │
      ▼
 Indexing Queue (database table: LLIndexJob)
      │
      ▼
 OTSE Indexer Process
      │
      ▼
 iPool (on-disk index files)
      │
      ▼
 Search Query Handler ──► API /api/v2/search
```

Key components:
- **LLIndexJob table:** Queue of pending index operations. Rows accumulate when the indexer falls behind.
- **OTSE Indexer:** Background process that reads LLIndexJob and writes to iPool files.
- **iPool files:** Binary index files. Corruption here requires a rebuild; queue backup does not.
- **Search Query Handler:** Serves queries against the iPool; separate from the indexer.

### Index Rebuild Triggers

A full index rebuild is required when:
- iPool files are corrupted (typically after ungraceful shutdown or disk failure)
- Significant schema changes (new attribute mappings, new categories)
- After a major OTCS version upgrade
- After a large bulk import where indexing fell too far behind

A targeted re-index is sufficient when:
- A subset of nodes are missing from search results
- A recent bulk operation (move, rename, category change) is not reflected

### OTSE Error Code Reference

| Error Code | Meaning | Resolution |
|---|---|---|
| `OTSE-1001` | Index not found / iPool missing | Trigger full rebuild |
| `OTSE-1002` | Index read error (corruption) | Stop OTSE, restore from backup or rebuild |
| `OTSE-1010` | Connection timeout between OTCS and OTSE | Check OTSE service status and network connectivity |
| `OTSE-1011` | OTSE port not reachable | Verify OTSE service is running; check firewall |
| `OTSE-2001` | Index queue overflow | LLIndexJob table too large; throttle content operations or increase indexer threads |
| `OTSE-2010` | Document too large to index | Configure max document size in OTSE settings |
| `OTSE-3001` | License validation failure | Verify OTSE license; contact OpenText support |
| `OTSE-4001` | Query parse error | Malformed Livelink or OTSQL query syntax |

### Indexing Lag vs Corruption

| Symptom | Likely cause | Remediation |
|---|---|---|
| New documents missing from search, older documents present | Indexing lag (queue backup) | Monitor LLIndexJob queue depth; wait or increase indexer threads |
| Random documents missing, no pattern | iPool corruption | Rebuild iPool for affected volume |
| All search returns empty | OTSE service down | Restart OTSE service; check error logs |
| Search returns documents the user cannot see | Permission index out of sync | Re-index affected nodes or full permission sync |
| Attribute search fails but full-text works | Attribute mapping missing in index config | Update OTSE attribute mappings and re-index |

## Patterns

### Pattern: Check LLIndexJob Queue Depth

Query the OTCS database (SQL Server) to assess indexing backlog:

```sql
-- Queue depth by operation type
SELECT
    IndexJobType,
    COUNT(*) AS queue_depth,
    MIN(DateCreated) AS oldest_entry,
    MAX(DateCreated) AS newest_entry
FROM LLIndexJob WITH (NOLOCK)
GROUP BY IndexJobType
ORDER BY queue_depth DESC;
```

`IndexJobType` values: `A` = Add, `D` = Delete, `M` = Modify, `P` = Permission change

A queue depth > 10,000 indicates the indexer is falling behind. A queue depth of 0 with missing content indicates the item was never queued (import bypass) or the iPool is corrupted.

### Pattern: Identify Nodes Not in the Search Index

```sql
-- Documents in OTCS that have no corresponding index entry
-- (requires the OTSE to expose its indexed-node list — approach varies by version)
SELECT n.DataID, n.Name
FROM DTreeCore n WITH (NOLOCK)
WHERE n.SubType = 0             -- documents only
  AND n.DataID NOT IN (
      SELECT CAST(ObjectID AS INT)
      FROM LLIndexJob WITH (NOLOCK)
      WHERE IndexJobType = 'A'  -- only pending adds remain
  )
  AND n.DataID NOT IN (
      SELECT NodeID FROM OTSearchIndex  -- if this view exists in your version
  )
ORDER BY n.DataID;
```

Note: The exact table/view name for the search index varies by OTCS version. Consult the schema documentation for your version.

### Pattern: Trigger a Targeted Re-Index via API

```http
POST /otcs/cs.exe/api/v2/nodes/{node_id}/actions/reindex
OTCSTicket: <admin-ticket>
Content-Type: application/x-www-form-urlencoded

body={"include_subitems": true}
```

This queues the node (and optionally all descendants) for re-indexing. Results appear in search after the indexer processes the queue.

### Pattern: Health Check Script

```python
import requests

def check_index_health(base_url: str, ticket: str) -> dict:
    health = {}

    # 1. Simple search probe
    resp = requests.get(
        f"{base_url}/api/v2/search",
        params={"where": "test", "limit": 1},
        headers={"OTCSTicket": ticket},
    )
    health["search_reachable"] = resp.status_code == 200

    # 2. Check indexer status endpoint (admin only)
    resp = requests.get(
        f"{base_url}/api/v2/search/status",
        headers={"OTCSTicket": ticket},
    )
    if resp.status_code == 200:
        status = resp.json()
        health["indexer_running"] = status.get("indexer_status") == "running"
        health["queue_depth"] = status.get("pending_items", -1)
    else:
        health["indexer_running"] = None
        health["queue_depth"] = -1

    return health
```

### Pattern: Initiate Full iPool Rebuild

Full rebuilds are done via the OTCS Administration interface or the admin API. This is a disruptive operation — search is unavailable during rebuild.

```http
POST /otcs/cs.exe/api/v2/search/admin/rebuild
OTCSTicket: <admin-ticket>
Content-Type: application/x-www-form-urlencoded

body={"volume_ids": [2000], "include_permissions": true}
```

**Pre-rebuild checklist:**
1. Schedule during a maintenance window — search is offline during rebuild
2. Ensure sufficient disk space: iPool rebuild requires ~2× current index size temporarily
3. Notify users of the maintenance window
4. Monitor LLIndexJob queue — it will fill during rebuild, then drain as indexing completes

## Common Pitfalls

- **Rebuilding when a targeted re-index is sufficient:** Full rebuilds take hours on large repositories. Try targeted re-indexing first.
- **Not monitoring queue after bulk import:** Large imports via API or migration tools bypass normal queue flow in some configurations. Verify content appears in search after import.
- **OTSE running but disconnected:** The OTSE service may be running but OTCS cannot connect to it (e.g., firewall change, port conflict). Search returns empty results rather than an error. Always check connectivity separately from service status.
- **Permission sync lag:** After `apply_to: self_and_sub` permission changes, the permission index must also be updated. This is a separate queue from the content index.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — authentication and API patterns
- [otcs-search](../otcs-search/SKILL.md) — search API usage
- [otcs-sql-tuning](../otcs-sql-tuning/SKILL.md) — querying LLIndexJob and related tables in SQL Server
