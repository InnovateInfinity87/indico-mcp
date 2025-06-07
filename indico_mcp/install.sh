#!/bin/bash

# Indico MCP Server Installation Script for Arch Linux + Claude Code

set -e

echo "🐧 Installing Indico MCP Server for Claude Code on Arch Linux..."

# Create directory for MCP servers
MCP_DIR="$HOME/.mcp-servers"
echo "📁 Creating MCP servers directory: $MCP_DIR"
mkdir -p "$MCP_DIR"

# Copy the server file (assuming it's in the current directory)
if [ -f "indico_mcp_server.py" ]; then
  echo "📄 Installing Indico MCP server..."
  cp indico_mcp_server.py "$MCP_DIR/"
  chmod +x "$MCP_DIR/indico_mcp_server.py"
else
  echo "❌ indico_mcp_server.py not found in current directory"
  echo "Please make sure you have the server file in the current directory"
  exit 1
fi

# Claude Code configuration directory
CLAUDE_CODE_CONFIG_DIR="$HOME/.config/claude-code"
CLAUDE_CODE_CONFIG_FILE="$CLAUDE_CODE_CONFIG_DIR/mcp.json"

echo "⚙️  Setting up Claude Code MCP configuration..."

# Create Claude Code config directory if it doesn't exist
mkdir -p "$CLAUDE_CODE_CONFIG_DIR"

# Check if config file exists
if [ -f "$CLAUDE_CODE_CONFIG_FILE" ]; then
  echo "📄 Existing Claude Code MCP config found. Creating backup..."
  cp "$CLAUDE_CODE_CONFIG_FILE" "$CLAUDE_CODE_CONFIG_FILE.backup.$(date +%s)"

  # Check if the config already has the indico server
  if grep -q '"indico"' "$CLAUDE_CODE_CONFIG_FILE"; then
    echo "⚠️  Indico server already configured. Please manually update if needed."
  else
    # Add indico server to existing config
    echo "🔧 Adding Indico server to existing MCP configuration..."
    python3 -c "
import json
import os

config_file = '$CLAUDE_CODE_CONFIG_FILE'
mcp_dir = '$MCP_DIR'

try:
    with open(config_file, 'r') as f:
        config = json.load(f)
except:
    config = {}

if 'mcpServers' not in config:
    config['mcpServers'] = {}

config['mcpServers']['indico'] = {
    'command': 'python3',
    'args': [os.path.join(mcp_dir, 'indico_mcp_server.py')],
    'env': {
        'INDICO_BASE_URL': 'https://indico.cern.ch',
        'INDICO_API_TOKEN': 'your-api-token-here'
    }
}

with open(config_file, 'w') as f:
    json.dump(config, f, indent=2)

print('✅ Configuration updated successfully!')
"
  fi
else
  # Create new config file
  echo "📝 Creating new Claude Code MCP configuration..."
  cat >"$CLAUDE_CODE_CONFIG_FILE" <<EOF
{
  "mcpServers": {
    "indico": {
      "command": "python3",
      "args": ["$MCP_DIR/indico_mcp_server.py"],
      "env": {
        "INDICO_BASE_URL": "https://indico.cern.ch",
        "INDICO_API_TOKEN": "your-api-token-here"
      }
    }
  }
}
EOF
fi

# Check if claude-code is installed
if ! command -v claude-code &>/dev/null; then
  echo "⚠️  Claude Code not found in PATH."
  echo "Make sure you have Claude Code installed and available."
  echo "You can install it via AUR: yay -S claude-code"
  echo "Or download from: https://claude.ai/code"
fi

echo ""
echo "✅ Installation complete!"
echo ""
echo "📋 Next steps:"
echo ""
echo "1. Get your Indico API credentials:"
echo "   - Go to https://indico.cern.ch (or your Indico instance)"
echo "   - Navigate to 'My Profile' → 'HTTP API'"
echo "   - Click 'Create API key'"
echo "   - Copy the API key and Secret key"
echo ""
echo "2. Update the configuration file:"
echo "   File: $CLAUDE_CODE_CONFIG_FILE"
echo "   Replace 'your-api-key-here' and 'your-secret-key-here' with your actual credentials"
echo ""
echo "3. Test the installation:"
echo "   python3 $MCP_DIR/test_indico.py"
echo ""
echo "4. Use with Claude Code:"
echo "   claude-code --mcp-config $CLAUDE_CODE_CONFIG_FILE"
echo ""
echo "🎉 You can now use Indico tools with Claude Code!"
echo ""
echo "Example Claude Code usage:"
echo "  claude-code 'Search for events in Indico category 4648'"
echo "  claude-code 'Find available rooms at CERN with projectors'"
echo "  claude-code 'Show me today\\'s room reservations'"
echo ""
echo "📁 Files installed:"
echo "  MCP Server: $MCP_DIR/indico_mcp_server.py"
echo "  Config: $CLAUDE_CODE_CONFIG_FILE"
echo "  Test script: $MCP_DIR/test_indico.py (if available)"
