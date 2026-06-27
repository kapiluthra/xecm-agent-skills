---
name: xecm-business-workspace
description: Extended ECM Business Workspace operations — template resolution, Business Workspace type mappings, and the generic external-object to workspace linking pattern.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, xecm, business-workspace, template, external-object, linking]
---

# Extended ECM Business Workspace

## Trigger

Load this skill when:
- Creating a Business Workspace from a template
- Linking an external business object to a workspace
- Resolving which Business Workspace template to use for a given object type
- Looking up an existing workspace by external system key
- Checking Business Workspace type mappings

## Overview

Extended ECM (xECM) adds Business Workspaces on top of OpenText Content Management. A Business Workspace is a structured content container tied to a business object (e.g., a project, case, contract, or vendor record) from an external system. Each workspace is created from a template that defines its folder structure, category templates, and access roles. The external-system link is maintained through a combination of `ext_system_id` (the source system identifier) and `ext_object_id` (the unique object key in that system).

## Key Concepts

### Business Workspace vs Regular Folder

| Aspect | Regular Folder (type 136) | Business Workspace (type 848) |
|---|---|---|
| Creation | Manual or API | Driven by external-object events |
| Structure | Arbitrary | Defined by a BW template |
| External link | None | `ext_system_id` + `ext_object_id` |
| Lifecycle | Manual delete | Can be tied to external object lifecycle |
| Roles | Standard ACL | BW-specific roles mapped to OTCS groups |

### Business Workspace Templates

Templates (node type 848 with `subtype=848`) define:
- Folder structure within the workspace
- Pre-applied categories and attribute defaults
- Default permissions / role assignments
- Workspace type label (e.g., "Vendor", "Contract", "Project")

Templates are typically created by administrators and referenced by their node ID in API calls.

### External Object Linking

The link between a workspace and an external object is stored as metadata on the workspace:

- `ext_system_id`: identifies the source system (e.g., `"ERP"`, `"CRM"`, `"HR"`)
- `ext_object_id`: the unique key in that system (e.g., a record ID)
- `ext_object_type`: the object category in the source system (e.g., `"Vendor"`, `"PurchaseOrder"`)

These three values form a composite lookup key. A given `(ext_system_id, ext_object_id)` pair should correspond to exactly one workspace.

### BW Type Mappings

Administrators map object types from the external system to Business Workspace templates. The mapping determines which template is instantiated when an object of a given type is linked. When making API calls, you need the template's node ID — query the mapping table or maintain a local configuration:

```python
BW_TEMPLATE_MAP = {
    ("ERP", "Vendor"):          101234,
    ("ERP", "PurchaseOrder"):   101235,
    ("CRM", "Account"):         101236,
    ("HR",  "Employee"):        101237,
}

def resolve_template(ext_system_id: str, ext_object_type: str) -> int:
    key = (ext_system_id, ext_object_type)
    if key not in BW_TEMPLATE_MAP:
        raise ValueError(f"No BW template configured for {key}")
    return BW_TEMPLATE_MAP[key]
```

## Patterns

### Pattern: Look Up an Existing Workspace

Always check before creating — creating duplicates violates the one-workspace-per-object invariant.

```http
GET /otcs/cs.exe/api/v2/businessworkspaces?ext_system_id=ERP&ext_object_id=V-00042
OTCSTicket: <ticket>
```

Returns an empty `results` array if no workspace exists for this key:
```json
{ "results": [] }
```

### Pattern: Create a Business Workspace

```http
POST /otcs/cs.exe/api/v2/businessworkspaces
Content-Type: application/x-www-form-urlencoded

body={
  "template_id": 101234,
  "parent_id": 200000,
  "name": "Vendor: Acme Supplies",
  "ext_system_id": "ERP",
  "ext_object_id": "V-00042",
  "ext_object_type": "Vendor"
}
```

Response includes the new workspace's node ID, which becomes the root for all content linked to this business object.

### Pattern: Idempotent Workspace Provision

```python
def provision_workspace(
    client,
    ext_system_id: str,
    ext_object_id: str,
    ext_object_type: str,
    parent_id: int,
    name: str,
) -> dict:
    """Return existing workspace or create one — never creates duplicates."""
    existing = client.get_business_workspace(ext_system_id, ext_object_id)
    if existing:
        return existing

    template_id = resolve_template(ext_system_id, ext_object_type)
    return client.create_business_workspace(
        template_id=template_id,
        parent_id=parent_id,
        name=name,
        ext_system_id=ext_system_id,
        ext_object_id=ext_object_id,
        ext_object_type=ext_object_type,
    )
```

### Pattern: Add a Document to a Business Workspace

Once the workspace node ID is known, all OTCS node operations work normally within it:

```python
workspace = client.get_business_workspace("ERP", "V-00042")
workspace_id = workspace["data"]["properties"]["id"]

doc = client.create_node(
    parent_id=workspace_id,
    name="Vendor Agreement.pdf",
    node_type=0,
)
client.upload_version(doc["properties"]["id"], file_path="agreement.pdf")
```

### Pattern: List All Workspaces for a Given External System

```http
GET /otcs/cs.exe/api/v2/businessworkspaces?ext_system_id=ERP&limit=100&page=1
OTCSTicket: <ticket>
```

Paginate as with standard search results using `page` parameter.

## Error Handling

| Error | Meaning | Resolution |
|---|---|---|
| `404` on GET businessworkspaces | Workspace does not exist | Safe — proceed with creation |
| `409 Conflict` on POST | Duplicate `ext_object_id` for same `ext_system_id` | Look up and return existing workspace |
| `400 Bad Request` | Missing required field or invalid template_id | Verify `template_id` exists and is a BW template node |
| `403 Forbidden` | Insufficient rights on parent folder | Grant `add_items` right on the target parent |

## Common Pitfalls

- **Duplicate workspace creation:** Always check before creating. Concurrent processes can create race conditions — consider using a distributed lock or database-side idempotency key.
- **Template ID hardcoding:** BW template node IDs vary between environments (dev, test, production). Externalize them in configuration rather than hardcoding.
- **Parent folder selection:** Workspaces are created under a configured parent folder. The parent folder must have `add_items` permission for the service account. Some implementations use a flat parent; others organize by object type.
- **Name uniqueness:** OTCS may enforce unique names within a folder depending on configuration. Generate names that include the `ext_object_id` to ensure uniqueness.
- **Workspace root vs sub-folder:** Content should go into the pre-defined sub-folders created by the template (e.g., "Contracts", "Correspondence") rather than directly at the workspace root.

## Related Skills

- [otcs-rest-api](../otcs-rest-api/SKILL.md) — authentication and write contract
- [otcs-acl-permissions](../otcs-acl-permissions/SKILL.md) — role-based access within workspaces
- [otcs-categories-attributes](../otcs-categories-attributes/SKILL.md) — writing business-object metadata to workspace attributes
