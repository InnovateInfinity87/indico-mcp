# Indico CLI Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Create a standalone Python CLI (`indico-cli`) and Claude Code skill package that wraps Indico's HTTP API, extracted from the existing `indico-mcp` Python server.

**Architecture:** Python CLI using Click, with httpx for async HTTP. The API client is extracted from `indico-mcp/indico_mcp/indico_api.py`, stripped of MCP dependencies (returns dicts/strings instead of `mcp.types.TextContent`). A separate `skill/` directory contains the Claude Code plugin package.

**Tech Stack:** Python 3.12+, Click, httpx, uvx for distribution. npm package for skill distribution.

---

### Task 1: Scaffold project structure

**Files:**
- Create: `~/indico-cli/indico_cli/__init__.py`
- Create: `~/indico-cli/pyproject.toml`
- Create: `~/indico-cli/README.md`
- Create: `~/indico-cli/LICENSE`

**Step 1: Create directory structure**

```bash
mkdir -p ~/indico-cli/indico_cli
```

**Step 2: Write pyproject.toml**

```toml
[project]
name = "indico-cli"
version = "0.1.0"
description = "CLI tool for interacting with Indico event management systems"
readme = "README.md"
requires-python = ">=3.12"
license = {text = "MIT"}
dependencies = ["click>=8.0", "httpx>=0.25"]

[project.scripts]
indico-cli = "indico_cli.cli:cli"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

**Step 3: Write __init__.py**

```python
"""Indico CLI - Command line interface for Indico event management systems."""

__version__ = "0.1.0"
```

**Step 4: Write minimal README.md**

A brief README with installation (`uvx indico-cli`) and basic usage.

**Step 5: Init git repo**

```bash
cd ~/indico-cli && git init && git add -A && git commit -m "chore: scaffold project structure"
```

---

### Task 2: Extract utils.py

**Files:**
- Create: `~/indico-cli/indico_cli/utils.py`
- Source: `/home/fvelotti/indico-mcp/indico_mcp/utils.py`

**Step 1: Copy utils.py verbatim**

Copy the file from `indico-mcp/indico_mcp/utils.py` to `~/indico-cli/indico_cli/utils.py`. No changes needed — it has no MCP dependencies.

**Step 2: Commit**

```bash
git add indico_cli/utils.py && git commit -m "feat: add utility functions for Indico API data building"
```

---

### Task 3: Extract and adapt indico_api.py

**Files:**
- Create: `~/indico-cli/indico_cli/indico_api.py`
- Source: `/home/fvelotti/indico-mcp/indico_mcp/indico_api.py`

This is the largest task. The existing file returns `list[types.TextContent]` from every method. We need to:

1. Remove `import mcp.types as types` and all MCP dependencies
2. Change `IndicoClient` methods to return `dict` or `str` instead of `list[types.TextContent]`
3. Remove room booking methods (`book_room`, `get_reservations`)
4. Keep `IndicoAPI` class (HTTP client) mostly unchanged except removing MCP type references
5. Use absolute imports (`from indico_cli.utils import ...`)

**Step 1: Copy indico_api.py and strip MCP imports**

Remove:
- `import mcp.types as types`
- All `types.TextContent(type="text", text=...)` wrappers — just return the text string or dict directly
- The `book_room` and `get_reservations` methods
- The hmac/hashlib imports (only used for legacy auth in room booking)

**Step 2: Refactor IndicoClient return types**

Each method currently returns `list[types.TextContent]`. Change to return `str` (the formatted text). Example transformation:

Before:
```python
async def get_user_info(self) -> list:
    ...
    return [types.TextContent(type="text", text=formatted_text)]
```

After:
```python
async def get_user_info(self) -> str:
    ...
    return formatted_text
```

Apply this pattern to ALL IndicoClient methods:
- `get_user_info()` → `str`
- `search_events()` → `str`
- `search_events_by_term()` → `str`
- `get_event_details()` → `str`
- `search_categories()` → `str`
- `get_event_contributions()` → `str`
- `get_files()` → `str`
- `download_single_attachment()` → `str`
- `create_event()` → `str`
- `create_session()` → `str`
- `create_contribution()` → `str`
- `add_timetable_entry()` → `str`
- `delete_timetable_entry()` → `str`
- `create_event_with_agenda()` → `str`

Keep internal/raw methods (`_create_event_raw`, `_create_session_raw`, `_create_contribution_raw`) as-is — they return dicts already.

**Step 3: Fix imports**

Change:
```python
from .utils import ...
```
to:
```python
from indico_cli.utils import ...
```

Remove the try/except import fallback pattern.

**Step 4: Commit**

```bash
git add indico_cli/indico_api.py && git commit -m "feat: add Indico API client extracted from MCP server"
```

---

### Task 4: Create CLI entry point

**Files:**
- Create: `~/indico-cli/indico_cli/cli.py`

**Step 1: Write the Click CLI with all 15 subcommands**

The CLI should:
- Use `click.group()` as the main entry point
- Add global options `--base-url` and `--token` (with env var fallback)
- Add `--json` flag for JSON output (default) and `--pretty` for formatted text
- Each subcommand creates an `IndicoAPI` + `IndicoClient`, calls the async method, prints result

Structure:

```python
import asyncio
import json
import os
import sys

import click

from indico_cli.indico_api import IndicoAPI, IndicoClient


def get_client(base_url: str | None, token: str | None) -> IndicoClient:
    """Create an IndicoClient from CLI args or env vars."""
    url = base_url or os.getenv("INDICO_BASE_URL", "")
    tk = token or os.getenv("INDICO_API_TOKEN", "")
    if not url:
        click.echo("Error: --base-url or INDICO_BASE_URL required", err=True)
        sys.exit(1)
    api = IndicoAPI(url, bearer_token=tk if tk else None)
    return IndicoClient(api)


def run_async(coro):
    """Run an async coroutine and return result."""
    return asyncio.run(coro)


@click.group()
@click.option("--base-url", envvar="INDICO_BASE_URL", help="Indico instance URL")
@click.option("--token", envvar="INDICO_API_TOKEN", help="API bearer token")
@click.pass_context
def cli(ctx, base_url, token):
    """CLI for interacting with Indico event management systems."""
    ctx.ensure_object(dict)
    ctx.obj["base_url"] = base_url
    ctx.obj["token"] = token
```

Then one `@cli.command()` per subcommand. Each command:
1. Gets the client via `get_client(ctx.obj["base_url"], ctx.obj["token"])`
2. Calls the async method via `run_async(client.method(...))`
3. Prints the result

**Subcommands to implement:**

1. `configure` — test connection, save config to `~/.config/indico-cli/config.json`
2. `user-info` — print user info
3. `search-events` — `--category-id` (required), `--from`, `--to`, `--limit`, `--only-public`
4. `search-by-term` — `--term` (required), `--limit`
5. `search-categories` — `--category-id`, `--limit`
6. `event-details` — `--event-id` (required), `--contributions`, `--sessions`
7. `contributions` — `--event-id` (required), `--subcontributions`, `--limit`
8. `files` — `--event-id` (required), `--download/--no-download`, `--download-dir`
9. `download` — `--url` (required), `--filename`
10. `create-event` — `--title`, `--category-id`, `--type`, `--start`, `--end`, `--timezone`, `--description`, `--location`, `--room`, `--speakers` (JSON string)
11. `create-session` — `--event-id`, `--title`, `--description`
12. `create-contribution` — `--event-id`, `--title`, `--description`, `--duration`, `--speakers` (JSON), `--session-id`
13. `add-timetable-entry` — `--event-id`, `--type`, `--object-id`, `--start`, `--duration`
14. `delete-timetable-entry` — `--event-id`, `--entry-id`
15. `create-event-with-agenda` — `--title`, `--category-id`, `--type`, `--start`, `--end`, `--timezone`, `--description`, `--location`, `--room`, `--speakers` (JSON), `--agenda-file` (path to JSON file)

**Step 2: Commit**

```bash
git add indico_cli/cli.py && git commit -m "feat: add Click CLI with all subcommands"
```

---

### Task 5: Test CLI end-to-end

**Step 1: Install in dev mode**

```bash
cd ~/indico-cli && pip install -e .
```

**Step 2: Test help output**

```bash
indico-cli --help
indico-cli search-events --help
```

**Step 3: Test a read-only command against live Indico (if env vars set)**

```bash
export INDICO_BASE_URL=https://indico.cern.ch
indico-cli search-by-term --term "test" --limit 3
```

**Step 4: Fix any issues found, commit**

```bash
git add -A && git commit -m "fix: resolve CLI integration issues"
```

---

### Task 6: Create Claude Code skill package

**Files:**
- Create: `~/indico-cli/skill/.claude-plugin/plugin.json`
- Create: `~/indico-cli/skill/package.json`
- Create: `~/indico-cli/skill/skills/` — one directory per command with `SKILL.md`

**IMPORTANT: Use the `/skill-creator` skill to create each SKILL.md file.**

The skill package should contain 14 skills (one per CLI command, excluding `configure` which is a setup step):

1. `search-events` — Search events in an Indico category
2. `search-by-term` — Full-text search across all Indico content
3. `search-categories` — List contents of an Indico category
4. `get-event-details` — Get detailed event information
5. `get-contributions` — Get event contributions/talks
6. `get-files` — List and download event files
7. `download-attachment` — Download a single file from Indico
8. `create-event` — Create a new Indico event
9. `create-session` — Create a session within an event
10. `create-contribution` — Create a contribution/talk
11. `add-timetable-entry` — Schedule an item in the timetable
12. `delete-timetable-entry` — Remove a timetable entry
13. `create-event-with-agenda` — Create event with full agenda
14. `get-user-info` — Get authenticated user information

Each SKILL.md should:
- Have proper frontmatter (name, description, allowed-tools: Bash)
- Tell Claude the exact `uvx indico-cli <subcommand> <flags>` invocation
- Document all parameters with types and defaults
- Include example invocations

**Step 1: Create plugin.json**

```json
{
  "name": "indico-cli",
  "version": "0.1.0",
  "description": "Claude Code skills for interacting with Indico event management systems via the indico-cli tool",
  "author": {
    "name": "InnovateInfinity87"
  },
  "keywords": ["indico", "events", "cern", "conferences"]
}
```

**Step 2: Create package.json**

```json
{
  "name": "indico-cli-skills",
  "version": "0.1.0",
  "description": "Claude Code skill package for Indico CLI",
  "files": [".claude-plugin", "skills"]
}
```

**Step 3: Use /skill-creator to create each SKILL.md**

Create all 14 skills using the skill-creator workflow.

**Step 4: Commit**

```bash
git add skill/ && git commit -m "feat: add Claude Code skill package for indico-cli"
```

---

### Task 7: Final polish

**Step 1: Write CLAUDE.md for the new project**

```bash
# ~/indico-cli/CLAUDE.md
```

Document: project overview, how to run, how to test, architecture.

**Step 2: Final commit**

```bash
git add -A && git commit -m "docs: add CLAUDE.md and finalize project"
```
