# Contributing

Thank you for contributing to `xecm-agent-skills`.

## Ground rules

1. **No client data.** Zero real hostnames, credentials, engagement-specific details, or internal system names. All examples must be generic and sanitized.
2. **Self-contained REST only.** No MCP dependency. Helpers use `requests` only — no third-party SDKs.
3. **Naming convention.** Use "OpenText Content Management" in prose. Use "OTCS" in diagrams and code.
4. **No compliance/regulatory skills.** GxP, 21 CFR, Annex 11, and similar regulated-domain skills are out of scope for this public repo.

## Adding a new skill

1. Copy `skill-template/SKILL.md` into `skills/<your-skill-name>/SKILL.md`.
2. Fill in all required frontmatter fields (`name`, `description`, `version`).
3. Write a **Trigger** section first — this is the most important section. It must describe precisely when an agent should load this skill.
4. Add sanitized examples under `skills/<your-skill-name>/examples/`.
5. Register the skill in `.claude-plugin/marketplace.json` and `SKILLS_INDEX.md`.
6. Run the safety scan before opening a PR:
   ```bash
   python scripts/safety_scan.py
   ```

## Skill frontmatter schema

```yaml
---
name: skill-kebab-case-name
description: One-sentence description for the marketplace listing
version: "1.0.0"
author: Your Name
tags: [opentext, otcs, ...]
---
```

## Example conventions

- File names: `<operation>_request.json` / `<operation>_response.json`
- Hostnames: always `otcs.example.com` or `your-otcs-host`
- Node IDs: use placeholder integers like `12345`, `67890`
- Usernames: `alice`, `bob`, `svc-account`
- Passwords / tickets: `<OTCSTicket>` placeholder

## Pull request checklist

- [ ] Frontmatter is valid and complete
- [ ] Trigger section is clear and specific
- [ ] All examples use sanitized placeholder values
- [ ] `SKILLS_INDEX.md` entry added
- [ ] `marketplace.json` entry added
- [ ] Safety scan passes (`python scripts/safety_scan.py`)
- [ ] No new third-party dependencies introduced
