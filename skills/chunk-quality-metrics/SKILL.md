---
name: chunk-quality-metrics
description: Generalized chunk quality scoring framework — tiered metrics covering completeness, coherence, density, and boundary quality, with composite scoring and pipeline wiring for RAG ingestion.
version: "1.0.0"
author: Kapil Uthra
tags: [opentext, otcs, rag, chunking, quality, metrics, evaluation]
---

# Chunk Quality Metrics

## Trigger

Load this skill when:
- Evaluating the quality of a chunking strategy for ECM documents
- Comparing chunking parameters (size, overlap, strategy) against each other
- Building automated quality gates for a RAG ingestion pipeline
- Diagnosing poor retrieval quality — when the LLM gets context but answers poorly
- Scoring chunks to filter low-quality inputs before embedding

## Overview

Retrieval quality in a RAG system is bounded by chunk quality. A chunk that is too short loses context; one that is too long dilutes the signal. Chunks that split mid-sentence or mid-table break coherence. This skill provides a tiered, composable metric framework that scores chunks along four dimensions and produces a composite score suitable for pipeline gating or comparative evaluation.

## Key Concepts

### The Four Metric Tiers

**Tier 1 — Structural Integrity (fast, rule-based)**
- Does the chunk start and end at a natural boundary?
- Does it avoid splitting mid-sentence, mid-table, or mid-list-item?
- Is the chunk within acceptable token bounds?

**Tier 2 — Semantic Completeness (medium cost)**
- Does the chunk express a complete thought or fact?
- Is context available for pronoun resolution ("it", "they", "this")?
- Does the chunk avoid dangling references to prior or following content?

**Tier 3 — Information Density (LLM or embedding-based)**
- Is the chunk signal-rich or mostly boilerplate?
- Ratio of informative tokens to formatting/structural tokens
- Uniqueness relative to other chunks (low duplication)

**Tier 4 — Retrieval Fitness (evaluation-based)**
- Does the chunk appear in top-k results for relevant queries?
- Mean reciprocal rank (MRR) and NDCG for a test query set
- Faithfulness: does the chunk support the ground-truth answer?

### Composite Score

Each tier produces a score in [0, 1]. Combine with configurable weights:

```python
def composite_score(
    structural: float,
    semantic: float,
    density: float,
    weights: tuple[float, float, float] = (0.4, 0.35, 0.25),
) -> float:
    w1, w2, w3 = weights
    return w1 * structural + w2 * semantic + w3 * density
```

Tier 4 (retrieval fitness) is typically computed offline during periodic evaluation, not inline during ingestion.

## Patterns

### Pattern: Tier 1 — Structural Integrity Scorer

```python
import re

def score_structural(chunk: str, min_tokens: int = 50, max_tokens: int = 512) -> float:
    token_count = len(chunk.split())

    # Length bounds
    if token_count < min_tokens or token_count > max_tokens:
        length_score = 0.0
    else:
        # Penalize proximity to bounds
        ideal = (min_tokens + max_tokens) / 2
        deviation = abs(token_count - ideal) / (max_tokens - min_tokens)
        length_score = 1.0 - deviation

    # Boundary quality: chunk should start with a capital letter or heading
    starts_clean = bool(re.match(r"^[A-Z#\d]", chunk.strip()))

    # Chunk should end with sentence-ending punctuation or a heading marker
    ends_clean = bool(re.search(r"[.!?:)\]}\n]$", chunk.strip()))

    # Penalize mid-table splits (unbalanced pipe characters)
    pipe_count = chunk.count("|")
    table_split_penalty = 0.3 if pipe_count % 2 != 0 else 0.0

    boundary_score = (0.5 * starts_clean + 0.5 * ends_clean) - table_split_penalty
    return 0.5 * max(0.0, length_score) + 0.5 * max(0.0, boundary_score)
```

### Pattern: Tier 2 — Semantic Completeness Scorer

```python
DANGLING_PRONOUNS = re.compile(
    r"\b(it|they|them|their|this|these|those|he|she|we)\b",
    re.IGNORECASE,
)
INCOMPLETE_STARTERS = re.compile(
    r"^(However|Therefore|Thus|As a result|In addition|Furthermore|Moreover),",
    re.IGNORECASE,
)

def score_semantic(chunk: str) -> float:
    words = chunk.split()
    if not words:
        return 0.0

    # Penalize high ratio of dangling pronouns at start
    first_50 = " ".join(words[:50])
    pronoun_hits = len(DANGLING_PRONOUNS.findall(first_50))
    pronoun_penalty = min(pronoun_hits * 0.1, 0.4)

    # Penalize chunks that start with a connective (implies prior context required)
    connector_penalty = 0.3 if INCOMPLETE_STARTERS.match(chunk.strip()) else 0.0

    # Reward chunks that contain a subject-verb-object structure (heuristic)
    has_verb = bool(re.search(r"\b(is|are|was|were|has|have|had|can|will|does|do)\b", chunk))
    structure_score = 0.6 if has_verb else 0.3

    return max(0.0, structure_score - pronoun_penalty - connector_penalty)
```

### Pattern: Tier 3 — Information Density Scorer

```python
BOILERPLATE_PATTERNS = re.compile(
    r"(page \d+ of \d+|confidential|all rights reserved|©|\bwww\.\S+|"
    r"tel:|fax:|email:|address:|version \d+\.\d+)",
    re.IGNORECASE,
)

def score_density(chunk: str) -> float:
    tokens = chunk.split()
    if not tokens:
        return 0.0

    boilerplate_tokens = len(BOILERPLATE_PATTERNS.findall(chunk))
    boilerplate_ratio = boilerplate_tokens / len(tokens)

    # Type-token ratio (lexical diversity)
    unique_tokens = len(set(t.lower() for t in tokens))
    ttr = unique_tokens / len(tokens)

    # Penalize very repetitive or very boilerplate content
    density = ttr * (1.0 - boilerplate_ratio)
    return min(1.0, max(0.0, density))
```

### Pattern: Pipeline Gate

```python
QUALITY_THRESHOLD = 0.55

def score_chunk(chunk: str) -> dict:
    s = score_structural(chunk)
    sem = score_semantic(chunk)
    d = score_density(chunk)
    composite = composite_score(s, sem, d)
    return {
        "structural": round(s, 3),
        "semantic": round(sem, 3),
        "density": round(d, 3),
        "composite": round(composite, 3),
        "pass": composite >= QUALITY_THRESHOLD,
    }


def filter_chunks(chunks: list[str]) -> tuple[list[str], list[dict]]:
    """Return (accepted_chunks, all_scores)."""
    scores = [score_chunk(c) for c in chunks]
    accepted = [c for c, s in zip(chunks, scores) if s["pass"]]
    return accepted, scores
```

### Pattern: Comparative Chunker Evaluation

```python
from dataclasses import dataclass

@dataclass
class ChunkerResult:
    name: str
    chunks: list[str]
    scores: list[dict]

    @property
    def mean_composite(self) -> float:
        return sum(s["composite"] for s in self.scores) / len(self.scores)

    @property
    def pass_rate(self) -> float:
        return sum(1 for s in self.scores if s["pass"]) / len(self.scores)


def compare_chunkers(document: str, chunkers: dict) -> list[ChunkerResult]:
    results = []
    for name, chunker in chunkers.items():
        chunks = chunker.chunk(document)
        _, scores = filter_chunks(chunks)
        results.append(ChunkerResult(name=name, chunks=chunks, scores=scores))
    results.sort(key=lambda r: r.mean_composite, reverse=True)
    return results
```

## Common Pitfalls

- **Tuning weights without a test set:** Composite score weights are meaningless without a retrieval evaluation set to validate against. Start with the defaults and tune toward Tier 4 MRR.
- **Scoring too strictly:** A threshold of 0.55 will filter roughly 20–40% of chunks from real ECM content. Log what gets filtered and manually inspect before raising the threshold.
- **Applying length bounds universally:** Short chunks (< 50 tokens) are sometimes correct — e.g., a single policy statement or a table row. Consider per-document-type thresholds.
- **Ignoring table chunks:** Tables parsed to Markdown often score poorly on semantic completeness because they lack prose verbs. Apply a table-specific scorer or reduce penalties for `|`-heavy chunks.

## Related Skills

- [document-parsing-ecm](../document-parsing-ecm/SKILL.md) — parsing documents before chunking
- [proposition-extraction](../proposition-extraction/SKILL.md) — alternative to chunking that produces inherently complete semantic units
- [acl-aware-retrieval](../acl-aware-retrieval/SKILL.md) — what happens after chunks pass quality gates
