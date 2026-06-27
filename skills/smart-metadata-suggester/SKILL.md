---
name: smart-metadata-suggester
description: AI-driven metadata suggestion using Claude — propose category attribute values for uploaded documents, then write them via the OTCS write contract and attribute key patterns.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, metadata, ai, classification, tagging, attributes]
---

# Smart Metadata Suggester

## Trigger

Load this skill when:
- Auto-classifying or tagging documents on upload to OpenText Content Management
- Bulk backfilling missing metadata across existing nodes
- Suggesting metadata values before a user commits a document
- Validating proposed metadata against allowed values
- Building an AI-assisted document intake workflow

## Overview

OpenText Content Management repositories accumulate documents with incomplete or missing category attributes, making search and classification ineffective. This skill provides a pattern for using an LLM to extract or infer metadata from document content and write the values back via the OTCS REST API. The pattern is composable: the same approach works for single-document intake, bulk backfill, and human-in-the-loop validation workflows.

## Key Concepts

### The Three-Step Pattern

1. **Extract** — Parse the document content and send a structured prompt asking the LLM to propose attribute values.
2. **Validate** — Check proposed values against allowed values lists or data type constraints.
3. **Write** — Use the OTCS write contract to set validated values on the node.

Each step is independently testable and replaceable.

### Attribute Schema Discovery

Before suggesting values, you need the category's attribute schema:

```python
def get_category_schema(client, category_id: int) -> dict:
    """Fetch attribute definitions for a category."""
    resp = client.session.get(
        f"{client.base_url}/api/v2/nodes/{category_id}",
        params={"metadata": True},
    )
    resp.raise_for_status()
    # Returns attribute names, types, allowed values, and required flags
    return resp.json()["results"]["data"]
```

### Allowed Values Enforcement

OTCS supports popup lists (closed allowed-value lists) on attributes. Always validate suggestions against the allowed values before writing:

```python
def validate_attribute_value(proposed: str, allowed_values: list[str]) -> str | None:
    """Return the best matching allowed value, or None if no match."""
    if not allowed_values:
        return proposed  # free-text field, no validation needed
    exact = next((v for v in allowed_values if v.lower() == proposed.lower()), None)
    if exact:
        return exact
    # Fuzzy fallback: find closest allowed value
    from difflib import get_close_matches
    matches = get_close_matches(proposed, allowed_values, n=1, cutoff=0.6)
    return matches[0] if matches else None
```

## Patterns

### Pattern: Metadata Extraction Prompt

```python
METADATA_EXTRACTION_PROMPT = """
You are extracting metadata to be stored in a document management system.

Category: {category_name}

Attributes to extract (name → data type → allowed values if any):
{attribute_schema}

Document content:
<content>
{content}
</content>

Instructions:
- For each attribute, propose a value based only on the document content.
- If you cannot determine a value from the content, return null for that attribute.
- For attributes with allowed values, only propose values from the allowed list.
- For date attributes, use ISO 8601 format: YYYY-MM-DD.
- For multi-value attributes, return a JSON array.
- Return a JSON object with attribute names as keys.

Output (JSON object only, no explanation):
"""

def suggest_metadata(
    content: str,
    category_name: str,
    attribute_schema: list[dict],
    llm_client,
) -> dict:
    schema_text = "\n".join(
        f"- {a['name']} ({a['type']})"
        + (f" — allowed: {a['allowed_values']}" if a.get("allowed_values") else "")
        for a in attribute_schema
    )
    prompt = METADATA_EXTRACTION_PROMPT.format(
        category_name=category_name,
        attribute_schema=schema_text,
        content=content[:8000],  # truncate to fit context
    )
    response = llm_client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        temperature=0.0,  # deterministic for metadata extraction
        messages=[{"role": "user", "content": prompt}],
    )
    import json
    return json.loads(response.content[0].text)
```

### Pattern: Full Single-Document Intake

```python
def auto_tag_document(
    otcs_client,
    llm_client,
    node_id: int,
    category_id: int,
    attribute_schema: list[dict],
) -> dict:
    # 1. Parse document
    content = download_and_parse(otcs_client, node_id)

    # 2. Get category name for the prompt
    cat_node = otcs_client.get_node(category_id)
    category_name = cat_node["properties"]["name"]

    # 3. Extract metadata
    suggestions = suggest_metadata(content, category_name, attribute_schema, llm_client)

    # 4. Validate against allowed values
    validated = {}
    for attr in attribute_schema:
        attr_key = f"{category_id}_{attr['id']}"
        proposed = suggestions.get(attr["name"])
        if proposed is None:
            continue
        if attr.get("allowed_values"):
            valid = validate_attribute_value(str(proposed), attr["allowed_values"])
            if valid:
                validated[attr_key] = valid
        else:
            validated[attr_key] = proposed

    # 5. Write to OTCS
    if validated:
        try:
            otcs_client.update_category(node_id, category_id, validated)
        except Exception:
            # Category may not be applied yet
            otcs_client.set_category(node_id, category_id, validated)

    return {"node_id": node_id, "applied": validated, "suggestions": suggestions}
```

### Pattern: Human-in-the-Loop Validation

```python
def suggest_for_review(
    otcs_client,
    llm_client,
    node_id: int,
    category_id: int,
    attribute_schema: list[dict],
) -> dict:
    """Return suggestions for human review before writing."""
    content = download_and_parse(otcs_client, node_id)
    suggestions = suggest_metadata(content, "Document Category", attribute_schema, llm_client)

    review_payload = {
        "node_id": node_id,
        "category_id": category_id,
        "suggestions": [
            {
                "attribute_name": attr["name"],
                "attribute_key": f"{category_id}_{attr['id']}",
                "proposed_value": suggestions.get(attr["name"]),
                "allowed_values": attr.get("allowed_values", []),
                "confidence": "high" if suggestions.get(attr["name"]) else "none",
            }
            for attr in attribute_schema
        ],
    }
    return review_payload


def apply_reviewed_suggestions(otcs_client, node_id: int, category_id: int, approved: dict):
    """Write human-approved attribute values to OTCS."""
    try:
        otcs_client.update_category(node_id, category_id, approved)
    except Exception:
        otcs_client.set_category(node_id, category_id, approved)
```

### Pattern: Bulk Backfill

```python
def bulk_backfill(
    otcs_client,
    llm_client,
    folder_id: int,
    category_id: int,
    attribute_schema: list[dict],
    dry_run: bool = True,
) -> list[dict]:
    """Backfill metadata for all documents in a folder that lack it."""
    results = []
    children = otcs_client.search_all(
        f"OTParentID:{folder_id} AND OTNodeType:0",
        page_size=100,
    )
    for child in children:
        node_id = child["data"]["properties"]["id"]
        # Skip nodes that already have the category
        existing_cats = otcs_client.get_categories(node_id)
        has_category = any(
            str(category_id) in str(c) for c in existing_cats
        )
        if has_category:
            results.append({"node_id": node_id, "status": "skipped_has_category"})
            continue

        result = auto_tag_document(otcs_client, llm_client, node_id, category_id, attribute_schema)
        result["dry_run"] = dry_run
        results.append(result)

    return results
```

## Common Pitfalls

- **Hallucinated metadata:** LLMs can invent plausible-sounding values. Always validate against allowed values lists; for free-text fields, consider a confidence threshold or human review step.
- **Truncating content:** Large documents must be truncated before sending to the LLM. Send the most informative sections (title page, executive summary, first few pages) rather than a random truncation.
- **Over-writing existing metadata:** The bulk backfill pattern above skips nodes that already have the category. Never overwrite manually set, reviewed metadata automatically.
- **Temperature > 0 for extraction:** Use `temperature=0.0` for metadata extraction — you want deterministic, factual output, not creative variation.
- **Missing `set_category` fallback:** `update_category` (PUT) returns 404 if the category hasn't been applied yet. Always have the `set_category` (POST) fallback.

## Related Skills

- [otcs-categories-attributes](../otcs-categories-attributes/SKILL.md) — category/attribute key patterns and write contract
- [otcs-rest-api](../otcs-rest-api/SKILL.md) — authentication and API patterns
- [document-parsing-ecm](../document-parsing-ecm/SKILL.md) — parsing document content before metadata extraction
