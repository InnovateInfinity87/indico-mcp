# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2024-12-20

### Added
- Initial release of Indico MCP Server for Node.js
- Complete port from Python to TypeScript/Node.js
- Support for all major Indico API operations:
  - Event search by category and keyword
  - Event details retrieval
  - Category browsing
  - Event contributions and materials access
  - File listing and access
- Triple authentication support (Bearer tokens, API keys, token+secret)
- Full MCP protocol implementation
- Claude Desktop integration support
- Comprehensive documentation and examples
- Automated testing suite
- NPX installation support

### Features
- **Event Management**: Search, browse, and retrieve detailed event information
- **Category Support**: Browse and search event categories
- **File Access**: List and access event attachments and materials
- **Multi-Auth**: Support for Bearer tokens, API keys, and token+secret authentication
- **Cross-Platform**: Works on Windows, macOS, and Linux
- **Zero Config**: Works out of the box with npx
- **Secure**: No persistent credential storage, memory-only configuration

### Technical Details
- Built with TypeScript for type safety
- Uses official MCP SDK (@modelcontextprotocol/sdk)
- Axios for HTTP client with proper timeout handling
- Comprehensive error handling and validation
- Follows MCP protocol specification v2024-11-05