# xecm-agent-skills

> Runtime-agnostic Agent Skills for OpenText Content Management (OTCS) and Extended ECM (xECM).

Use these skills with Claude Code (via plugin marketplace) or any Anthropic Agent SDK workflow — no MCP dependency required.

---

## Skill Index

| Skill | What it does | Trigger conditions |
|---|---|---|
| [otcs-rest-api](skills/otcs-rest-api/SKILL.md) | REST API auth, node CRUD, write contract, pagination, error handling | Any OTCS API interaction |
| [otcs-acl-permissions](skills/otcs-acl-permissions/SKILL.md) | Read/set ACL rights; explicit vs inherited; group resolution | Permission checks or access control changes |
| [otcs-categories-attributes](skills/otcs-categories-attributes/SKILL.md) | Category/attribute key patterns; set/update/clear values | Metadata read or write on any node |
| [otcs-search](skills/otcs-search/SKILL.md) | Livelink query syntax, OTSQL, faceted search, pagination | Full-text or metadata search requests |
| [xecm-business-workspace](skills/xecm-business-workspace/SKILL.md) | BW template resolution; external-object → workspace linking | Business Workspace creation or lookup |
| [acl-aware-retrieval](skills/acl-aware-retrieval/SKILL.md) | Permission-gated RAG; vector-store metadata filtering | Any RAG pipeline over ECM content |
| [document-parsing-ecm](skills/document-parsing-ecm/SKILL.md) | PDF/Office/EML/MSG/image parsing; parser tradeoffs | Ingesting ECM documents into a RAG pipeline |
| [chunk-quality-metrics](skills/chunk-quality-metrics/SKILL.md) | Tiered chunk scoring framework; pipeline wiring | Evaluating or improving chunking quality |
| [proposition-extraction](skills/proposition-extraction/SKILL.md) | RAPTOR-style proposition prompts for ECM doc types | Building dense retrieval indexes |
| [otcs-index-health](skills/otcs-index-health/SKILL.md) | iPool architecture; rebuild triggers; OTSE error codes | Search returning stale or missing results |
| [otcs-sql-tuning](skills/otcs-sql-tuning/SKILL.md) | SQL Server tuning for OTCS schema; LLAttrData/CatRegionMap | Slow queries or attribute reporting |
| [otcs-certificate-deployment](skills/otcs-certificate-deployment/SKILL.md) | SSL/TLS rotation patterns for OTCS/xECM | Certificate expiry or HTTPS config changes |
| [smart-metadata-suggester](skills/smart-metadata-suggester/SKILL.md) | AI metadata suggestion via write contract + attribute keys | Classifying or tagging uploaded documents |
| [content-migration](skills/content-migration/SKILL.md) | Large-scale migration; checkpointing; zero-loss verification | Bulk content moves between repositories |

---

## Architecture

```mermaid
graph TD
    Agent["AI Agent / Claude Code"] --> Skills["Agent Skills Layer"]

    Skills --> CorePlatform["Core Platform Skills"]
    Skills --> RAGSAI["RAG / AI Skills"]
    Skills --> AdminOps["Admin & Ops Skills"]
    Skills --> Workflow["Workflow Skills"]

    CorePlatform --> RestAPI["otcs-rest-api"]
    CorePlatform --> ACL["otcs-acl-permissions"]
    CorePlatform --> CatAttr["otcs-categories-attributes"]
    CorePlatform --> Search["otcs-search"]
    CorePlatform --> BW["xecm-business-workspace"]

    RAGSAI --> Retrieval["acl-aware-retrieval"]
    RAGSAI --> Parsing["document-parsing-ecm"]
    RAGSAI --> Chunks["chunk-quality-metrics"]
    RAGSAI --> Props["proposition-extraction"]

    AdminOps --> Index["otcs-index-health"]
    AdminOps --> SQL["otcs-sql-tuning"]
    AdminOps --> Certs["otcs-certificate-deployment"]

    Workflow --> Meta["smart-metadata-suggester"]
    Workflow --> Migration["content-migration"]

    RestAPI --> OTCSClient["lib/otcs_client.py"]
    OTCSClient --> OTCS[("OpenText Content\nManagement (OTCS)")]
```

---

## Installation

### Option A — Claude Code Plugin (marketplace install)

```bash
# Add this repo as a Claude Code plugin source
claude plugin add https://github.com/kapiluthra/xecm-agent-skills

# Or install a specific skill
claude skill install otcs-rest-api
```

Claude Code will read `.claude-plugin/marketplace.json` to discover available skills.

### Option B — Generic Agent Skills (copy-in)

Copy the skills you need into your project's `.claude/skills/` directory (or equivalent for your agent framework):

```bash
# Copy a single skill
cp -r skills/otcs-rest-api .claude/skills/

# Copy all skills
cp -r skills/* .claude/skills/

# Copy the shared REST helper
cp lib/otcs_client.py lib/
```

Then reference the skill from your agent:
```python
from pathlib import Path

skill_text = Path(".claude/skills/otcs-rest-api/SKILL.md").read_text()
# Inject skill_text into your system prompt or tool definitions
```

---

## Configuration

Skills use environment variables — no hardcoded credentials:

```bash
export OTCS_BASE_URL="https://your-otcs-host/otcs/cs.exe"
export OTCS_USERNAME="your-username"
export OTCS_PASSWORD="your-password"
```

See [lib/otcs_client.py](lib/otcs_client.py) for the full client reference.

---

## Requirements

- Python 3.9+
- `requests` library (`pip install requests`)
- OpenText Content Management 22.x or later (REST API v1/v2)

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Use [skill-template/SKILL.md](skill-template/SKILL.md) as the canonical starting point for new skills.

---

## License

MIT — see [LICENSE](LICENSE).
