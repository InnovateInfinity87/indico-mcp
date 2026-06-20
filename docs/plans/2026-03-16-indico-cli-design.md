# Indico CLI — Design Document

**Date**: 2026-03-16
**Status**: Approved

## Goal

Create a standalone Python CLI tool (`indico-cli`) and a Claude Code skill package that wraps it. The CLI exposes Indico's HTTP API as shell commands, runnable via `uvx indico-cli`. The skill package is installable via `npx @anthropic-ai/claude-code skills add` and teaches Claude how to invoke the CLI.

## Project Location

`~/indico-cli/` — a new standalone project, independent from the existing `indico-mcp` repo.

## Architecture

### CLI (Python + Click)

- **Package name**: `indico-cli`
- **Entry point**: `uvx indico-cli <subcommand>`
- **Framework**: Click
- **HTTP client**: httpx (async)
- **Auth**: Bearer token (`indp_` prefix) via env vars or config file

### Skill (Claude Code Plugin)

- **Format**: npm package with `.claude-plugin/plugin.json` + `skills/` directory
- **One SKILL.md per command**: structured tool mappings, not just docs
- **Each skill tells Claude**: exact CLI invocation, parameters, output format

## CLI Subcommands (15 total)

| Command | Args | Description |
|---------|------|-------------|
| `configure` | `--base-url`, `--token` | Set up connection, test auth |
| `user-info` | | Get authenticated user info |
| `search-events` | `--category-id`, `--from`, `--to`, `--limit`, `--only-public` | Search events in category |
| `search-by-term` | `--term`, `--limit` | Full-text search across all types |
| `search-categories` | `--category-id`, `--limit` | List category contents |
| `event-details` | `--event-id`, `--contributions`, `--sessions` | Get full event info |
| `contributions` | `--event-id`, `--subcontributions`, `--limit` | List contributions |
| `files` | `--event-id`, `--download`, `--download-dir` | List/download event files |
| `download` | `--url`, `--filename` | Download single attachment |
| `create-event` | `--title`, `--category-id`, `--type`, `--start`, `--end`, etc. | Create event |
| `create-session` | `--event-id`, `--title`, `--description` | Create session |
| `create-contribution` | `--event-id`, `--title`, `--duration`, `--speakers`, `--session-id` | Create contribution |
| `add-timetable-entry` | `--event-id`, `--type`, `--object-id`, `--start`, `--duration` | Schedule item |
| `delete-timetable-entry` | `--event-id`, `--entry-id` | Remove timetable entry |
| `create-event-with-agenda` | `--title`, `--category-id`, `--type`, `--start`, `--end`, `--agenda-file` | Create event + agenda |

## Output Format

- JSON by default (for Claude parsing)
- `--pretty` flag for human-readable text output

## Configuration

Priority order:
1. CLI flags (`--base-url`, `--token`)
2. Environment variables (`INDICO_BASE_URL`, `INDICO_API_TOKEN`)
3. Config file (`~/.config/indico-cli/config.json`)

## File Structure

```
~/indico-cli/
├── indico_cli/
│   ├── __init__.py
│   ├── cli.py              # Click CLI entry point
│   ├── indico_api.py       # API client (from indico-mcp)
│   └── utils.py            # Utility functions (from indico-mcp)
├── skill/
│   ├── .claude-plugin/
│   │   └── plugin.json
│   ├── skills/
│   │   ├── configure/SKILL.md
│   │   ├── search-events/SKILL.md
│   │   ├── search-by-term/SKILL.md
│   │   ├── search-categories/SKILL.md
│   │   ├── get-event-details/SKILL.md
│   │   ├── get-contributions/SKILL.md
│   │   ├── get-files/SKILL.md
│   │   ├── download-attachment/SKILL.md
│   │   ├── create-event/SKILL.md
│   │   ├── create-session/SKILL.md
│   │   ├── create-contribution/SKILL.md
│   │   ├── add-timetable-entry/SKILL.md
│   │   ├── delete-timetable-entry/SKILL.md
│   │   └── create-event-with-agenda/SKILL.md
│   └── package.json
├── pyproject.toml
├── README.md
└── LICENSE
```

## Source Material

The CLI extracts its API client from `indico-mcp/indico_mcp/indico_api.py` (the Python MCP server), which is the most complete and up-to-date implementation. Room booking is excluded (needs fixing first).

## Out of Scope

- Room booking (`book_room`, `get_reservations`, `search_rooms`)
- TypeScript implementation
- MCP server protocol
