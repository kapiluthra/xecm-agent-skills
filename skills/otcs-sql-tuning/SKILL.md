---
name: otcs-sql-tuning
description: SQL Server performance tuning for the OTCS schema — LLAttrData and CatRegionMap reporting patterns, Attr_{CatID}_{AttrID} column naming, index strategy, and statistics maintenance.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, sql-server, performance, tuning, attributes, reporting]
---

# OpenText Content Management SQL Tuning

## Trigger

Load this skill when:
- Diagnosing slow attribute or category reports against the OTCS database
- Writing or optimizing T-SQL queries for OTCS metadata reporting
- Performing database maintenance (index rebuild, statistics update) on an OTCS instance
- Understanding the `LLAttrData` / `CatRegionMap` / `Attr_*` table structure
- Troubleshooting query plan regressions after OTCS upgrades

Do NOT use this skill to bypass OTCS business logic — always prefer the REST API for content operations. Direct database writes (other than scheduled reporting) risk data integrity.

## Overview

OpenText Content Management stores structured metadata in a normalized attribute store (`LLAttrData`, `CatRegionMap`) and also in denormalized per-category tables (`Attr_{CatID}_{AttrID}` columns) depending on version and configuration. Understanding which table to query for which type of data — and which indexes to maintain — is the key to fast reporting.

## Key Concepts

### Core Reporting Tables

| Table / View | Contents |
|---|---|
| `DTreeCore` | Node properties: ID, name, type, parent, owner, dates |
| `DTree` | Extended node data; joins with `DTreeCore` in many queries |
| `LLAttrData` | Raw category attribute values (EAV-style: one row per attribute value) |
| `CatRegionMap` | Maps category regions (sets) to nodes; entry point for attribute queries |
| `Attr_{CatID}_{Set}_{AttrID}` | Denormalized per-category columns in some configurations |
| `WebNodes` | Materialized view / synonym used by some reports |
| `LLIndexJob` | Search indexing queue (see `otcs-index-health`) |
| `DVersions` | Document version history |
| `LLAccessControl` | Raw ACL entries |

### LLAttrData Structure

```sql
-- EAV (Entity-Attribute-Value) table
SELECT
    RegionID,      -- links to CatRegionMap.RegionID
    AttrID,        -- attribute position within the category (starts at 2)
    AttrType,      -- data type code (1=text, 2=int, 3=date, 4=user, ...)
    StringVal,     -- populated for text attributes
    IntegerVal,    -- populated for integer and boolean attributes
    DateVal,       -- populated for date attributes
    UserVal,       -- populated for user-type attributes (stores user ID)
    SetIndex       -- row index for multi-value attributes (0-based)
FROM LLAttrData WITH (NOLOCK)
WHERE RegionID = <region_id>;
```

### CatRegionMap — Entry Point for Category Queries

```sql
-- Find all nodes with category 12345 applied
SELECT
    crm.ID,        -- the node ID (same as DTreeCore.DataID)
    crm.RegionID   -- FK into LLAttrData
FROM CatRegionMap crm WITH (NOLOCK)
WHERE crm.CatID = 12345;
```

### Attr_{CatID}_{AttrID} Column Pattern

In some OTCS configurations, category attributes are stored in denormalized tables:

```sql
-- Table: Attr_12345  (all attributes for category 12345)
-- Columns: DataID, Attr_12345_2, Attr_12345_3, Attr_12345_4, ...
SELECT DataID, Attr_12345_2, Attr_12345_3
FROM Attr_12345 WITH (NOLOCK)
WHERE Attr_12345_2 = 'Project Alpha';
```

Column naming: `Attr_{category_id}_{attribute_id}` — attribute IDs start at 2, matching the REST API key pattern.

## Patterns

### Pattern: Standard Category Attribute Report

Join `DTreeCore` → `CatRegionMap` → `LLAttrData` to report on documents with a specific category:

```sql
SELECT
    n.DataID        AS NodeID,
    n.Name          AS NodeName,
    n.SubType       AS NodeType,
    n.ParentID,
    n.CreateDate,
    n.ModifyDate,
    MAX(CASE WHEN a.AttrID = 2 THEN a.StringVal END) AS ProjectName,
    MAX(CASE WHEN a.AttrID = 3 THEN CONVERT(VARCHAR, a.DateVal, 23) END) AS DueDate,
    STRING_AGG(CASE WHEN a.AttrID = 4 THEN a.StringVal END, ', ')
        WITHIN GROUP (ORDER BY a.SetIndex)              AS Status
FROM DTreeCore n WITH (NOLOCK)
INNER JOIN CatRegionMap crm WITH (NOLOCK)
    ON crm.ID = n.DataID
    AND crm.CatID = 12345
INNER JOIN LLAttrData a WITH (NOLOCK)
    ON a.RegionID = crm.RegionID
WHERE n.Deleted = 0
  AND a.AttrID IN (2, 3, 4)
GROUP BY n.DataID, n.Name, n.SubType, n.ParentID, n.CreateDate, n.ModifyDate
ORDER BY n.ModifyDate DESC;
```

### Pattern: Find All Versions of a Document

```sql
SELECT
    v.DocID         AS NodeID,
    v.Version,
    v.CreateDate    AS VersionDate,
    v.FileSize,
    v.MimeType,
    u.Name          AS CreatedBy
FROM DVersions v WITH (NOLOCK)
INNER JOIN KUAFUsers u WITH (NOLOCK)
    ON u.ID = v.OwnerID
WHERE v.DocID = 12345
ORDER BY v.Version DESC;
```

### Pattern: Index Strategy for Attribute Reporting

The most impactful indexes for OTCS attribute reporting:

```sql
-- CatRegionMap: filter by category + join to LLAttrData
CREATE INDEX IX_CatRegionMap_CatID_RegionID
ON CatRegionMap (CatID, RegionID)
INCLUDE (ID)
WITH (ONLINE = ON, FILLFACTOR = 85);

-- LLAttrData: join from RegionID, filter by AttrID
CREATE INDEX IX_LLAttrData_RegionID_AttrID
ON LLAttrData (RegionID, AttrID)
INCLUDE (StringVal, IntegerVal, DateVal, UserVal, SetIndex)
WITH (ONLINE = ON, FILLFACTOR = 85);

-- DTreeCore: filter by parent and type for folder scoped reports
CREATE INDEX IX_DTreeCore_ParentID_SubType_Deleted
ON DTreeCore (ParentID, SubType, Deleted)
INCLUDE (DataID, Name, CreateDate, ModifyDate)
WITH (ONLINE = ON, FILLFACTOR = 85);
```

### Pattern: Statistics Maintenance

OTCS workloads create statistics drift quickly due to bulk imports and version uploads:

```sql
-- Update statistics on high-churn tables (schedule nightly)
UPDATE STATISTICS LLAttrData WITH FULLSCAN;
UPDATE STATISTICS CatRegionMap WITH FULLSCAN;
UPDATE STATISTICS DTreeCore WITH FULLSCAN;
UPDATE STATISTICS DVersions WITH FULLSCAN;
GO

-- Rebuild fragmented indexes (schedule weekly, during maintenance window)
ALTER INDEX IX_LLAttrData_RegionID_AttrID ON LLAttrData REBUILD WITH (ONLINE = ON);
ALTER INDEX IX_CatRegionMap_CatID_RegionID ON CatRegionMap REBUILD WITH (ONLINE = ON);
```

### Pattern: Query Plan Analysis

```sql
-- Enable actual execution plan and I/O stats before running slow queries
SET STATISTICS IO ON;
SET STATISTICS TIME ON;

-- Run the slow query here

SET STATISTICS IO OFF;
SET STATISTICS TIME OFF;
```

Look for:
- **Table scans on LLAttrData:** Almost always a missing index on `(RegionID, AttrID)`.
- **Key lookups on DTreeCore:** The covering `INCLUDE` columns on the index may be incomplete.
- **Nested loop on large CatRegionMap:** Consider a hash or merge join hint if the category has millions of entries.
- **Implicit conversion warnings:** OTCS stores some IDs as `VARCHAR` in some versions. Explicit `CAST` in the WHERE clause prevents index scans.

## Common Pitfalls

- **Reading without NOLOCK:** OTCS has high concurrent write volume. Production reporting queries should use `WITH (NOLOCK)` or `READ UNCOMMITTED` isolation to avoid blocking content operations. Accept the risk of dirty reads in reporting contexts.
- **Joining to `DTree` instead of `DTreeCore`:** `DTree` is a view or synonym that includes soft-deleted and archived nodes in some versions. Always filter on `Deleted = 0` or join to `DTreeCore` directly.
- **Pivot vs STRING_AGG for multi-value attributes:** `PIVOT` requires knowing attribute IDs at query-write time. `MAX(CASE WHEN ...)` with `GROUP BY` is more flexible and performs similarly.
- **Statistics on `LLAttrData` after bulk import:** Bulk imports via migration tools can insert millions of rows. Run `UPDATE STATISTICS LLAttrData WITH FULLSCAN` immediately after large imports, before running reports.
- **`Attr_{CatID}` table availability:** Not all OTCS configurations use denormalized `Attr_*` tables. Verify before querying — fall back to `LLAttrData` if they don't exist.

## Related Skills

- [otcs-index-health](../otcs-index-health/SKILL.md) — LLIndexJob queue and search index tables
- [otcs-categories-attributes](../otcs-categories-attributes/SKILL.md) — REST API perspective on the same attribute model
