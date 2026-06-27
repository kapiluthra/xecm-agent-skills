---
name: proposition-extraction
description: RAPTOR-style proposition extraction — prompts for decomposing ECM documents into atomic, self-contained propositions, with templates for procedure docs, records, and change documents.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, rag, propositions, raptor, extraction, indexing]
---

# Proposition Extraction

## Trigger

Load this skill when:
- Building dense retrieval indexes over ECM document content
- Improving recall on fine-grained factual questions against procedure or policy documents
- Creating proposition-level embeddings for better semantic matching
- Summarizing or restructuring ECM documents into atomic facts
- Comparing proposition-based retrieval against chunk-based retrieval

## Overview

Traditional chunking splits documents at fixed token boundaries or paragraph breaks. Proposition extraction goes further — it rewrites source text into a set of atomic, self-contained statements that can each be independently retrieved and verified. Inspired by the RAPTOR and Dense Passage Retrieval literature, this approach dramatically improves retrieval precision for fact-seeking queries against procedural and regulatory ECM documents.

A proposition has three properties:
1. **Atomic** — one fact per proposition, no conjunctions hiding multiple claims
2. **Self-contained** — can be understood without the surrounding document
3. **Declarative** — a statement of fact, not a question or instruction

## Key Concepts

### Why Propositions Beat Chunks for ECM Content

ECM repositories contain many procedural, record-keeping, and structured documents where a user's question maps to a single fact buried in a long document. A chunk-based retriever often returns the right paragraph but ranks it below adjacent paragraphs that are semantically similar. Proposition-level embedding produces a distinct vector per fact, improving both recall (the fact is found) and precision (the embedding is unambiguous).

Tradeoff: proposition extraction requires an LLM inference call per document (or document section), which adds cost and latency at index time. It is a good choice for high-value, frequently queried documents — not for bulk low-value content.

### Proposition Taxonomy for ECM Documents

| Document type | Key proposition types |
|---|---|
| Procedure / SOP | Steps, conditions, responsible roles, escalation paths |
| Policy document | Rules, prohibitions, definitions, scope |
| Record / form | Captured values, dates, approvals, reference numbers |
| Change document | What changed, why, approved by, effective date |
| Contract | Obligations, rights, deadlines, parties |

## Patterns

### Pattern: Generic Proposition Extraction Prompt

```python
GENERIC_EXTRACTION_PROMPT = """
You are extracting factual propositions from a document for use in a retrieval index.

Rules:
- Each proposition must be a single, atomic, self-contained declarative statement.
- Each proposition must be understandable without the surrounding text — include subject, context, and any key identifiers.
- Resolve all pronouns. Replace "it", "they", "this" with the specific noun they refer to.
- Do not extract questions, instructions, or opinions.
- Extract every distinct fact; do not skip details that seem minor.
- Output JSON: a list of strings, one proposition per item.

Document text:
<text>
{text}
</text>

Output (JSON array of strings only, no explanation):
"""

def extract_propositions(text: str, client) -> list[str]:
    response = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": GENERIC_EXTRACTION_PROMPT.format(text=text),
        }],
    )
    import json
    return json.loads(response.content[0].text)
```

### Pattern: Procedure / SOP Extraction Template

For procedural documents, structure propositions around step ownership and conditionality:

```python
PROCEDURE_EXTRACTION_PROMPT = """
You are extracting factual propositions from a procedure or standard operating procedure (SOP).

For each step or rule in the procedure, extract propositions that capture:
1. WHO is responsible (role or team name)
2. WHAT action is performed
3. WHEN or under what condition it applies
4. ANY required inputs, outputs, or acceptance criteria

Rules for all propositions:
- One fact per proposition.
- Self-contained — include the procedure name and step number when relevant.
- Resolve all pronouns.
- Output JSON: list of strings.

Procedure name: {procedure_name}
Procedure text:
<text>
{text}
</text>

Output (JSON array):
"""
```

**Example output for a change management procedure:**
```json
[
  "The Change Manager is responsible for assessing the impact of all proposed changes before approval.",
  "Standard changes in the Change Management Procedure require approval from the Change Advisory Board (CAB).",
  "Emergency changes in the Change Management Procedure may be approved by the Emergency CAB without a standard CAB meeting.",
  "The post-implementation review for any change must be completed within five business days of the change going live.",
  "A change request is considered failed if the success criteria defined in the change record are not met within the implementation window."
]
```

### Pattern: Record / Form Extraction Template

For filled-in records, extract the captured data points as attribute-value propositions:

```python
RECORD_EXTRACTION_PROMPT = """
You are extracting data from a completed record or form.

For each field in the record, create a proposition in the form:
"The [field name] of [record type] [record ID] is [value]."

If a field is empty or not applicable, do not include it.
Include the record type and identifier in every proposition.

Record type: {record_type}
Record identifier: {record_id}
Record content:
<text>
{text}
</text>

Output (JSON array):
"""
```

### Pattern: Change Document Extraction Template

```python
CHANGE_DOC_PROMPT = """
You are extracting facts from a change document, change request, or engineering change notice.

Extract propositions capturing:
- The system, process, or artifact being changed
- The nature of the change (what was changed and to what)
- The reason or justification for the change
- Who approved the change and when
- The effective date of the change
- Any rollback or contingency instructions

Change document ID: {doc_id}
Text:
<text>
{text}
</text>

Output (JSON array):
"""
```

### Pattern: Index Propositions with Source Traceability

```python
def index_as_propositions(
    client_otcs,
    client_llm,
    node_id: int,
    vector_store,
    embedder,
    doc_type: str = "generic",
):
    node = client_otcs.get_node(node_id)
    text = download_and_parse(client_otcs, node_id)

    prompt_map = {
        "procedure": PROCEDURE_EXTRACTION_PROMPT,
        "record": RECORD_EXTRACTION_PROMPT,
        "change": CHANGE_DOC_PROMPT,
        "generic": GENERIC_EXTRACTION_PROMPT,
    }
    prompt_template = prompt_map.get(doc_type, GENERIC_EXTRACTION_PROMPT)
    propositions = extract_propositions_with_template(text, prompt_template, client_llm)

    for i, prop in enumerate(propositions):
        vector_store.upsert(
            id=f"prop_{node_id}_{i}",
            vector=embedder.embed(prop),
            payload={
                "text": prop,
                "source_node_id": node_id,
                "source_name": node["properties"]["name"],
                "proposition_index": i,
                "doc_type": doc_type,
            },
        )
```

## Common Pitfalls

- **Hallucinated propositions:** The LLM may generate plausible-sounding facts not present in the source. Always use low-temperature settings (`temperature=0.0` or `0.1`) and validate propositions against the source text for high-stakes use cases.
- **Over-extraction:** A 10-page document may produce hundreds of propositions. Many will be near-duplicates. Deduplicate by embedding cosine similarity before indexing (threshold ~0.97).
- **Missing context in propositions:** The most common failure mode. "The approval must be completed within five days" — of what? Always instruct the model to include the subject explicitly.
- **Cost at scale:** Proposition extraction uses an LLM per document section. Apply only to high-value documents; use standard chunking for the long tail.
- **Proposition vs summary confusion:** Propositions are facts, not summaries. If the LLM produces multi-sentence paragraphs, tighten the prompt to enforce atomic output.

## Related Skills

- [document-parsing-ecm](../document-parsing-ecm/SKILL.md) — parsing documents before proposition extraction
- [chunk-quality-metrics](../chunk-quality-metrics/SKILL.md) — alternative quality framework for conventional chunks
- [acl-aware-retrieval](../acl-aware-retrieval/SKILL.md) — permission enforcement on proposition-indexed content
