# Authentication Guide

This guide explains how users provide their Indico credentials to the MCP server in different environments.

## Overview

The Indico MCP Server supports **dual authentication methods** to work seamlessly with different MCP clients:

1. **Environment Variables** (VS Code, CLI usage)
2. **Runtime Configuration** (Claude Desktop, interactive usage)

## Method 1: Environment Variables

### For VS Code + GitHub Copilot

**Step 1**: Get your Indico API credentials from `https://your-indico-instance.com/user/preferences/api`

**Step 2**: Add to VS Code settings (`.vscode/settings.json`):

```json
{
  "mcp.servers": {
    "indico": {
      "command": "npx",
      "args": ["indico-mcp-server"],
      "env": {
        "INDICO_BASE_URL": "https://indico.cern.ch",
        "INDICO_BEARER_TOKEN": "indp_your_token_here"
      }
    }
  }
}
```

**Step 3**: The server auto-configures on startup and is ready to use immediately.

### For CLI/Terminal Usage

```bash
export INDICO_BASE_URL="https://indico.cern.ch"
export INDICO_BEARER_TOKEN="indp_your_token_here"
npx indico-mcp-server
```

### Environment Variables Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `INDICO_BASE_URL` | ✅ Yes | Your Indico instance URL |
| `INDICO_BEARER_TOKEN` | Recommended | Modern Bearer token (starts with `indp_`) |
| `INDICO_API_KEY` | Optional | Legacy API key for older operations |
| `INDICO_API_SECRET` | Optional | Secret paired with API key |

## Method 2: Runtime Configuration

### For Claude Desktop

**Step 1**: Add server to Claude Desktop config without credentials:

```json
{
  "mcpServers": {
    "indico": {
      "command": "npx",
      "args": ["indico-mcp-server"]
    }
  }
}
```

**Step 2**: In Claude, configure the server:

```
Configure Indico server with:
- Base URL: https://indico.cern.ch
- Bearer token: indp_your_token_here
```

**Step 3**: Claude calls the `configure` tool and the server is ready.

### Manual MCP Tool Call

```json
{
  "tool": "configure",
  "arguments": {
    "base_url": "https://indico.cern.ch",
    "bearer_token": "indp_your_bearer_token_here",
    "api_key": "your_api_key_here",
    "api_secret": "your_api_secret_here"
  }
}
```

## Getting Indico API Credentials

### Step-by-Step Instructions

1. **Login** to your Indico instance (e.g., `https://indico.cern.ch`)
2. **Navigate** to **User Menu** → **Preferences** → **API**
3. **Click** "Create token"
4. **Name** your token (e.g., "MCP Server")
5. **Select scopes**:
   - ✅ `read:legacy_api` (essential for basic operations)
   - ✅ `write:legacy_api` (optional, for creating events)
   - ✅ `read:user` (optional, for user info)
6. **Copy** the generated token (starts with `indp_`)

### Token Types Explained

| Type | Format | Usage | Security |
|------|--------|-------|----------|
| **Bearer Token** | `indp_abc123...` | Modern APIs, recommended | 🔒 Secure |
| **API Key** | `40-char string` | Legacy APIs, file downloads | 🔒 Secure |
| **API Secret** | `secret string` | Paired with API key | 🔒 Very Secure |

## Security Best Practices

### ✅ Recommended

- **Use Bearer tokens** when possible (modern, secure)
- **Store in environment variables** rather than config files
- **Use VS Code secrets** for sensitive tokens
- **Rotate tokens regularly** (every 6-12 months)
- **Use minimal scopes** (only what you need)

### ❌ Avoid

- **Hardcoding tokens** in configuration files
- **Sharing tokens** between users
- **Using overly broad scopes** unnecessarily
- **Storing tokens** in version control

## Troubleshooting Authentication

### Common Issues

1. **"Server not configured"**
   - **VS Code**: Check environment variables in MCP config
   - **Claude**: Run the configure tool first

2. **"Authentication failed"**
   - Verify token is correct and hasn't expired
   - Check token scopes include `read:legacy_api`
   - Ensure base URL is correct

3. **"Permission denied"**
   - Token may lack required scopes
   - Event/category might be private
   - User might not have access to the resource

### Debug Mode

Set debug environment variable for verbose logging:

```bash
DEBUG=indico-mcp-server npx indico-mcp-server
```

## Architecture Notes

### Security Features

- 🔒 **No persistent storage** - credentials stored in memory only
- 🔒 **Session-based** - credentials cleared on server restart
- 🔒 **No logging** - tokens never written to logs or files
- 🔒 **HTTPS enforced** - all API calls use secure connections
- 🔒 **Automatic cleanup** - credentials cleared on process exit

### Dual Configuration Support

The server checks for configuration in this order:

1. **Environment variables** (loaded at startup)
2. **Runtime configuration** (via `configure` tool)
3. **No configuration** (tools return "not configured" error)

This allows the same package to work seamlessly in both VS Code (env vars) and Claude Desktop (runtime config) environments.