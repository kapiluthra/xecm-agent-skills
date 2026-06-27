---
name: acl-aware-retrieval
description: Permission-gated RAG retrieval — enforce OpenText Content Management ACL at query time, vector-store metadata filtering patterns, and the gap between demo and production security postures.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, rag, retrieval, acl, permissions, vector-store, security]
---

# ACL-Aware Retrieval

## Trigger

Load this skill when:
- Building a RAG pipeline over content stored in OpenText Content Management
- Ensuring users only retrieve documents they are authorized to read in OTCS
- Filtering vector search results by permission metadata
- Auditing a RAG pipeline for permission leakage
- Choosing between pre-filtering and post-filtering strategies

## Overview

A common and dangerous shortcut in ECM-backed RAG demos is indexing all content into a vector store and letting anyone query everything. In production, retrieval must respect OTCS ACL — users should only surface chunks from documents they can read. There are two architectural approaches: **pre-filter** (filter the vector store by permission metadata before semantic search) and **post-filter** (retrieve semantically, then drop unauthorized results). Pre-filter is strongly preferred for security and efficiency.

## Key Concepts

### The Demo-to-Production Gap

| Demo pattern | Production requirement |
|---|---|
| Index all documents without access metadata | Index with `node_id`, `owner_id`, `group_ids`, `is_public` metadata |
| Single query user (service account) retrieves everything | Per-user retrieval scoped to that user's OTCS rights |
| ACL checked only on download (UI layer) | ACL enforced at retrieval time — unauthorized chunks never reach the LLM |
| Static index, no re-indexing on permission change | Permission change triggers re-index or metadata update |

### Metadata to Store with Each Chunk

For ACL enforcement to work, each vector must carry the permission metadata from OTCS at index time:

```python
chunk_metadata = {
    "node_id": 12345,
    "node_name": "Annual Report 2025.pdf",
    "parent_id": 67890,
    "owner_user_id": 1001,
    "owner_group_id": 2001,
    "is_public": False,
    "allowed_user_ids": [1001, 1003, 1007],
    "allowed_group_ids": [2001, 2002],
    "restrict_group_ids": [],       # groups explicitly excluded (rarely used)
    "chunk_index": 3,
    "chunk_total": 12,
}
```

Capturing `allowed_user_ids` and `allowed_group_ids` requires resolving the OTCS ACL at index time (including group expansion). This is the correct approach — it trades index size and refresh complexity for reliable, fast filtering.

### Pre-Filter Pattern

Apply the user's identity as a metadata filter before the ANN (approximate nearest neighbor) search:

```python
def build_acl_filter(user_id: int, group_ids: list[int]) -> dict:
    """
    Build a vector-store filter that matches documents the user can see.
    This example uses Qdrant filter syntax — adapt for your store.
    """
    return {
        "should": [
            {"key": "owner_user_id", "match": {"value": user_id}},
            {"key": "is_public", "match": {"value": True}},
            *[{"key": "allowed_user_ids", "match": {"value": user_id}} for _ in [1]],
            *[
                {"key": "allowed_group_ids", "match": {"value": gid}}
                for gid in group_ids
            ],
        ]
    }
```

Pass this filter to the vector search:
```python
results = vector_store.search(
    query_vector=embed(user_query),
    query_filter=build_acl_filter(user_id, user_group_ids),
    limit=10,
)
```

### Post-Filter Pattern (Use Only When Pre-Filter Is Impractical)

Retrieve a larger candidate set, then discard unauthorized results. **Risks:**
- Requires over-fetching (retrieve 5–10× more results than needed)
- If a user's authorized set is small, useful context may be entirely filtered out
- Still incurs the latency of resolving permissions for each candidate

```python
candidates = vector_store.search(query_vector=embed(query), limit=50)
authorized = [
    c for c in candidates
    if user_can_read(c.metadata["node_id"], user_id, user_group_ids)
][:10]
```

### Re-Indexing on Permission Change

Permission changes in OTCS must propagate to the vector store. Two strategies:

1. **Event-driven:** Listen to OTCS audit events or webhooks; re-index affected nodes immediately.
2. **Scheduled refresh:** Re-index all documents on a schedule (nightly is common). Acceptable when real-time permission changes are rare.

Tombstoning (marking a chunk as deleted) is preferable to immediate deletion + re-insert for large stores — avoids index fragmentation.

## Patterns

### Pattern: Index-Time Metadata Capture

```python
from otcs_client import OTCSClient

def index_document(client: OTCSClient, node_id: int, chunker, embedder, vector_store):
    node = client.get_node(node_id, include_metadata=True)
    acl = client.get_acl(node_id)

    # Resolve allowed user and group IDs from ACL
    allowed_users, allowed_groups = resolve_acl_principals(acl)

    content = download_and_parse(client, node_id)
    chunks = chunker.chunk(content)

    for i, chunk in enumerate(chunks):
        vector_store.upsert(
            id=f"{node_id}_{i}",
            vector=embedder.embed(chunk.text),
            payload={
                "node_id": node_id,
                "text": chunk.text,
                "owner_user_id": node["properties"]["owner_user_id"],
                "is_public": is_public(acl),
                "allowed_user_ids": allowed_users,
                "allowed_group_ids": allowed_groups,
                "chunk_index": i,
                "chunk_total": len(chunks),
            },
        )
```

### Pattern: Query-Time Group Resolution

```python
def get_user_groups(client: OTCSClient, user_id: int) -> list[int]:
    """Fetch the group IDs for a user — required for ACL filter construction."""
    resp = client.session.get(
        f"{client.base_url}/api/v2/members/{user_id}/members",
        params={"type": 1},  # type 1 = groups
    )
    resp.raise_for_status()
    return [g["id"] for g in resp.json().get("results", [])]
```

Cache group memberships with a short TTL (e.g., 5 minutes) — resolving group membership per query adds latency.

### Pattern: Audit Logging for Retrieval

```python
import logging

log = logging.getLogger("acl_retrieval")

def rag_retrieve(user_id, query, vector_store, client):
    group_ids = get_user_groups(client, user_id)
    acl_filter = build_acl_filter(user_id, group_ids)
    results = vector_store.search(embed(query), query_filter=acl_filter, limit=10)
    log.info(
        "retrieval",
        extra={
            "user_id": user_id,
            "query_hash": hash(query),
            "result_node_ids": [r.payload["node_id"] for r in results],
            "result_count": len(results),
        },
    )
    return results
```

## Common Pitfalls

- **Indexing without ACL metadata:** The index cannot enforce permissions it doesn't know about. Always capture ACL at index time.
- **Stale group membership:** Caching group IDs too aggressively means a user who was removed from a group may still receive their old documents during the cache window. Keep TTL short (< 10 minutes).
- **Propagated permission changes not re-indexed:** When a parent folder's permissions change with `apply_to: self_and_sub`, all children need re-indexing. This can be thousands of documents.
- **Public documents are an exception:** Documents with `is_public: true` need no per-user filter and can be returned for all users. Mixing public and restricted documents in the same filter is correct — `should` (OR) semantics handle it.

## Related Skills

- [otcs-acl-permissions](../otcs-acl-permissions/SKILL.md) — OTCS ACL model details
- [otcs-search](../otcs-search/SKILL.md) — alternative: use OTCS search API for retrieval (ACL enforced server-side)
- [document-parsing-ecm](../document-parsing-ecm/SKILL.md) — parsing documents before chunking and indexing
