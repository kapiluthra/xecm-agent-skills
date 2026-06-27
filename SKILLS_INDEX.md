# Skills Index

Complete reference of all skills, their descriptions, and trigger conditions.

## Core Platform Skills

### [otcs-rest-api](skills/otcs-rest-api/SKILL.md)
**Description:** OpenText Content Management REST API fundamentals — authentication ticket flow, node CRUD operations, the `application/x-www-form-urlencoded` + `body` JSON-string write contract, pagination, and error handling.

**Trigger conditions:**
- Authenticating against OTCS
- Creating, reading, updating, or deleting nodes
- Uploading or downloading document versions
- Handling API errors or status codes

---

### [otcs-acl-permissions](skills/otcs-acl-permissions/SKILL.md)
**Description:** OpenText Content Management rights model — the five core rights (see, modify, delete, edit-attributes, edit-permissions), explicit vs inherited permissions, group resolution order, and examples for reading and setting ACLs.

**Trigger conditions:**
- Checking whether a user can access a node
- Granting or revoking permissions on folders or documents
- Diagnosing "access denied" errors
- Propagating permissions from a parent node

---

### [otcs-categories-attributes](skills/otcs-categories-attributes/SKILL.md)
**Description:** Category and attribute operations in OpenText Content Management — the `{category_id}_{attribute_id}` key pattern (attribute IDs start at 2), single vs multi-value attributes, and examples for setting, updating, and clearing attribute values.

**Trigger conditions:**
- Reading metadata attributes from a node
- Writing or updating category attribute values
- Clearing attribute values
- Mapping display names to API key patterns

---

### [otcs-search](skills/otcs-search/SKILL.md)
**Description:** Search API for OpenText Content Management — Livelink query syntax, OTSQL, faceted vs full-text vs metadata search, result slicing, and pagination patterns.

**Trigger conditions:**
- Full-text search across the repository
- Metadata-driven search (attribute filters)
- Faceted search with category constraints
- Paginating through large result sets

---

### [xecm-business-workspace](skills/xecm-business-workspace/SKILL.md)
**Description:** Extended ECM Business Workspace operations — template resolution, Business Workspace type mappings, and the generic external-object → workspace linking pattern.

**Trigger conditions:**
- Creating a Business Workspace from a template
- Linking an external business object to a workspace
- Resolving which BW template to use for a given object type
- Looking up an existing workspace by external key

---

## RAG / AI Skills

### [acl-aware-retrieval](skills/acl-aware-retrieval/SKILL.md)
**Description:** Permission-gated RAG retrieval — enforce OTCS ACL at query time (not just index time), vector-store metadata filtering patterns, and the gap between demo and production security postures.

**Trigger conditions:**
- Building a RAG pipeline over ECM content
- Ensuring users only retrieve documents they can read in OTCS
- Filtering vector search results by permission metadata
- Auditing RAG pipelines for permission leakage

---

### [document-parsing-ecm](skills/document-parsing-ecm/SKILL.md)
**Description:** Format-specific document parsing for ECM content — PDF subtypes (text-layer, scanned, mixed), Office formats, EML/MSG email, and images; tradeoffs between Docling, MinerU, Marker, and PyMuPDF4LLM.

**Trigger conditions:**
- Ingesting OTCS documents into a RAG or search pipeline
- Choosing a parsing library for a specific format
- Handling scanned PDFs or image-heavy documents
- Extracting structured text from email attachments

---

### [chunk-quality-metrics](skills/chunk-quality-metrics/SKILL.md)
**Description:** Generalized chunk quality scoring framework — tiered metrics (completeness, coherence, density, boundary quality), composite scoring, and how to wire scores into a chunking pipeline.

**Trigger conditions:**
- Evaluating chunking strategy for ECM documents
- Comparing chunkers or chunk sizes
- Building automated quality gates for an ingestion pipeline
- Diagnosing poor retrieval quality

---

### [proposition-extraction](skills/proposition-extraction/SKILL.md)
**Description:** RAPTOR-style proposition extraction — prompts for decomposing ECM documents into atomic, retrievable propositions, with templates for procedure docs, records, and change documents.

**Trigger conditions:**
- Building dense retrieval indexes over ECM content
- Improving recall on fine-grained factual questions
- Creating proposition-level embeddings
- Summarizing or restructuring ECM document content

---

## Admin & Ops Skills

### [otcs-index-health](skills/otcs-index-health/SKILL.md)
**Description:** OpenText Content Management search index health — iPool architecture, index rebuild triggers, OTSE error-code reference, and health-check queries.

**Trigger conditions:**
- Search returning stale, missing, or incorrect results
- Planning an index rebuild or re-crawl
- Diagnosing OTSE connectivity or corruption errors
- Monitoring search service health

---

### [otcs-sql-tuning](skills/otcs-sql-tuning/SKILL.md)
**Description:** SQL Server performance tuning for the OTCS schema — `LLAttrData` / `CatRegionMap` reporting patterns, `Attr_<CatID>_<AttrID>` column naming, index strategy, and statistics maintenance.

**Trigger conditions:**
- Slow attribute or category reports
- High-volume metadata queries
- Database maintenance windows
- Diagnosing query plan regressions after upgrades

---

### [otcs-certificate-deployment](skills/otcs-certificate-deployment/SKILL.md)
**Description:** SSL/TLS certificate rotation patterns for OpenText Content Management and xECM servers — chain validation, keystore updates, service restart order, and smoke tests.

**Trigger conditions:**
- Certificate expiry warnings
- Adding or replacing HTTPS certificates
- Configuring mutual TLS between OTCS components
- Post-upgrade HTTPS configuration

---

## Workflow Skills

### [smart-metadata-suggester](skills/smart-metadata-suggester/SKILL.md)
**Description:** AI-driven metadata suggestion — using Claude to propose category attribute values for uploaded documents, then writing them via the OTCS write contract and `{category_id}_{attribute_id}` key patterns.

**Trigger conditions:**
- Auto-classifying or tagging documents on upload
- Bulk backfill of missing metadata
- Suggesting metadata before a user commits a document
- Validating proposed metadata against allowed values

---

### [content-migration](skills/content-migration/SKILL.md)
**Description:** Large-scale content migration patterns — manifest-driven runs, checkpointing for resumable transfers, zero-loss verification (hash comparison + permission audit), and generic scale guidance.

**Trigger conditions:**
- Migrating content between OTCS repositories or versions
- Bulk imports from file shares or legacy systems
- Verifying migration completeness and integrity
- Designing a migration runbook
