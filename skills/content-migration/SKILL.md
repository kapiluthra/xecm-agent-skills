---
name: content-migration
description: Large-scale content migration patterns for OpenText Content Management — manifest-driven runs, checkpointing for resumable transfers, zero-loss verification using hash comparison and permission audit, and generic scale guidance.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, migration, content, bulk, checkpointing, verification]
---

# Content Migration

## Trigger

Load this skill when:
- Migrating content between OTCS repositories or OTCS versions
- Bulk importing content from file shares or legacy ECM systems
- Verifying migration completeness and data integrity
- Designing a migration runbook or estimation model
- Resuming a failed or paused migration

## Overview

Large-scale ECM migrations fail in predictable ways: partial transfers that appear complete, permission drift between source and target, metadata truncation, and migrations that cannot be resumed after failure. This skill provides a manifest-driven, checkpointed migration framework with explicit verification steps. The patterns are generic and applicable to any source-to-OTCS migration scenario.

## Key Concepts

### The Four Migration Phases

```
Phase 1: Inventory      → Build source manifest (node IDs, sizes, hashes, metadata)
Phase 2: Transfer       → Move content + metadata + versions; checkpoint progress
Phase 3: Verify         → Hash comparison, metadata audit, permission comparison
Phase 4: Cutover        → Update source system pointers; decommission source
```

Never skip Phase 3. The most dangerous migration pattern is "transfer looks complete, move to cutover." Silent failures (zero-byte files, truncated content, dropped metadata) are common and only surface in Phase 3.

### Checkpoint Model

A checkpoint file records the migration state so a failed run can resume without re-transferring successful nodes:

```json
{
  "manifest_version": "1.0",
  "started": "2025-06-01T08:00:00Z",
  "last_updated": "2025-06-01T14:32:00Z",
  "source_root": "12345",
  "target_root": "67890",
  "total_nodes": 48231,
  "completed": 31450,
  "failed": 12,
  "skipped": 0,
  "nodes": {
    "12345": {"status": "done", "target_id": 67890, "hash": "sha256:abc123...", "ts": "2025-06-01T09:00:00Z"},
    "12346": {"status": "failed", "error": "timeout", "ts": "2025-06-01T09:01:00Z"},
    "12347": {"status": "pending"}
  }
}
```

Status values: `pending`, `in_progress`, `done`, `failed`, `skipped`

### Verification Dimensions

| Dimension | Method | Pass criterion |
|---|---|---|
| **File integrity** | SHA-256 hash comparison: source vs target | Hash match for every migrated document |
| **Version completeness** | Version count: source vs target | Same number of versions (or N most recent) |
| **Metadata completeness** | Category attribute count and key comparison | Same categories and non-null attributes |
| **Permission parity** | ACL comparison: source rights vs target rights | Same effective rights for same users/groups |
| **Folder structure** | Path comparison: source tree vs target tree | Same hierarchy depth and node names |

## Patterns

### Pattern: Manifest Generation

```python
import hashlib
import json
from pathlib import Path

def build_manifest(client, root_node_id: int, output_path: str) -> int:
    """Walk the source tree and build a migration manifest. Returns node count."""
    manifest = {"root": root_node_id, "nodes": {}}
    stack = [root_node_id]
    count = 0

    while stack:
        node_id = stack.pop()
        try:
            node = client.get_node(node_id, include_metadata=True)
            props = node["properties"]
            children = client.session.get(
                f"{client.base_url}/api/v2/nodes/{node_id}/nodes",
                params={"limit": 500},
                headers={"OTCSTicket": client._ticket},
            ).json().get("results", [])

            manifest["nodes"][str(node_id)] = {
                "name": props["name"],
                "type": props["type"],
                "parent_id": props["parent_id"],
                "size": props.get("size", 0),
                "status": "pending",
                "target_id": None,
                "hash": None,
            }
            stack.extend(c["data"]["properties"]["id"] for c in children)
            count += 1
        except Exception as e:
            manifest["nodes"][str(node_id)] = {"status": "inventory_failed", "error": str(e)}

    Path(output_path).write_text(json.dumps(manifest, indent=2))
    return count
```

### Pattern: Checkpointed Transfer Loop

```python
import json
import time
from pathlib import Path

def migrate_with_checkpoint(
    source_client,
    target_client,
    manifest_path: str,
    target_parent_id: int,
    batch_size: int = 50,
):
    manifest_file = Path(manifest_path)
    manifest = json.loads(manifest_file.read_text())

    pending = [nid for nid, n in manifest["nodes"].items() if n["status"] == "pending"]
    print(f"Resuming: {len(pending)} nodes pending")

    for i in range(0, len(pending), batch_size):
        batch = pending[i : i + batch_size]
        for node_id_str in batch:
            node_id = int(node_id_str)
            node_info = manifest["nodes"][node_id_str]
            manifest["nodes"][node_id_str]["status"] = "in_progress"

            try:
                result = migrate_single_node(
                    source_client, target_client, node_id, node_info, target_parent_id
                )
                manifest["nodes"][node_id_str].update({
                    "status": "done",
                    "target_id": result["target_id"],
                    "hash": result["hash"],
                })
            except Exception as e:
                manifest["nodes"][node_id_str].update({
                    "status": "failed",
                    "error": str(e),
                })

        # Checkpoint after each batch
        manifest_file.write_text(json.dumps(manifest, indent=2))
        print(f"Checkpoint: batch {i // batch_size + 1} written")
        time.sleep(0.1)  # brief pause to avoid overwhelming the target


def migrate_single_node(source_client, target_client, node_id, node_info, fallback_parent_id):
    # Download content
    resp = source_client.session.get(
        f"{source_client.base_url}/api/v2/nodes/{node_id}/content",
        headers={"OTCSTicket": source_client._ticket},
    )
    resp.raise_for_status()
    content = resp.content

    # Compute hash before transfer
    content_hash = "sha256:" + hashlib.sha256(content).hexdigest()

    # Create node in target
    new_node = target_client.create_node(
        parent_id=fallback_parent_id,
        name=node_info["name"],
        node_type=node_info["type"],
    )
    new_node_id = new_node["properties"]["id"]

    # Upload content if it's a document
    if node_info["type"] == 0 and content:
        import tempfile, os
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        try:
            target_client.upload_version(new_node_id, tmp_path)
        finally:
            os.unlink(tmp_path)

    return {"target_id": new_node_id, "hash": content_hash}
```

### Pattern: Zero-Loss Verification

```python
def verify_migration(source_client, target_client, manifest_path: str) -> dict:
    manifest = json.loads(Path(manifest_path).read_text())
    results = {"pass": 0, "fail": 0, "failures": []}

    for node_id_str, node_info in manifest["nodes"].items():
        if node_info["status"] != "done":
            continue

        target_id = node_info["target_id"]
        expected_hash = node_info.get("hash")

        # Re-download target and compare hash
        resp = target_client.session.get(
            f"{target_client.base_url}/api/v2/nodes/{target_id}/content",
            headers={"OTCSTicket": target_client._ticket},
        )
        if resp.status_code == 200:
            actual_hash = "sha256:" + hashlib.sha256(resp.content).hexdigest()
            if actual_hash == expected_hash:
                results["pass"] += 1
            else:
                results["fail"] += 1
                results["failures"].append({
                    "source_id": node_id_str,
                    "target_id": target_id,
                    "expected": expected_hash,
                    "actual": actual_hash,
                    "type": "hash_mismatch",
                })
        else:
            results["fail"] += 1
            results["failures"].append({
                "source_id": node_id_str,
                "target_id": target_id,
                "type": "content_not_found",
            })

    return results
```

### Pattern: Scale Estimation Model

```python
def estimate_migration(
    total_nodes: int,
    avg_size_mb: float,
    nodes_per_hour: int = 500,
    throughput_mb_per_hour: int = 10_000,
) -> dict:
    hours_by_count = total_nodes / nodes_per_hour
    total_gb = (total_nodes * avg_size_mb) / 1024
    hours_by_size = (total_gb * 1024) / throughput_mb_per_hour
    hours = max(hours_by_count, hours_by_size)
    return {
        "total_nodes": total_nodes,
        "total_gb": round(total_gb, 1),
        "estimated_hours": round(hours, 1),
        "estimated_days": round(hours / 8, 1),
        "bottleneck": "node count" if hours_by_count > hours_by_size else "throughput",
    }
```

## Common Pitfalls

- **No checkpointing:** A migration of 100k documents that fails at 90% cannot be restarted from where it left off. Always write checkpoints.
- **Skipping metadata migration:** Document content without categories and attributes is nearly worthless in an ECM system. Migrate metadata in the same pass as content.
- **Not migrating permissions:** Default permissions on the target may differ from the source. Capture and replay ACL explicitly.
- **Assuming migration equals cutover:** Users accessing the source during migration see the current state; users accessing the target see a snapshot. Do not cut over until Phase 3 verification passes.
- **Zero-byte files:** Some document types or export tools produce zero-byte placeholder files during extraction. Hash comparison catches these — a non-zero source with a zero-byte target is a `hash_mismatch` failure.
- **API rate limiting:** High-volume migrations may hit OTCS API rate limits. Implement exponential backoff and honor `Retry-After` headers.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — API patterns and write contract
- [otcs-acl-permissions](../otcs-acl-permissions/SKILL.md) — reading and writing permissions during migration
- [otcs-categories-attributes](../otcs-categories-attributes/SKILL.md) — migrating category attribute values
