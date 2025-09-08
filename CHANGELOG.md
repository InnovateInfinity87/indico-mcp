# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.8] - 2025-09-03

### 🔥 **CRITICAL FIX: File Download Authentication**
- **Fixed HTTP Header Conflicts**: Resolved critical bug where TypeScript MCP couldn't download files that Python MCP could access
- **Removed Default Header Interference**: Eliminated axios default headers that conflicted with HMAC authentication
- **Proper User-Agent Matching**: Now uses exact same `User-Agent: Indico-MCP-Server/1.0` as Python version
- **Per-Request Header Management**: Headers now set individually per request to prevent authentication conflicts

### 🔒 **Security Improvements**
- **Added `mcp.json` to .gitignore**: Prevents accidental token commits
- **Header Isolation**: Bearer token headers no longer sent during HMAC authentication

### ✅ **Verification Results**
- **Functional Parity Achieved**: TypeScript MCP now successfully downloads PowerPoint presentations and other files
- **Authentication Working**: Both Bearer token and API key+secret authentication methods function correctly
- **Same Files, Same Results**: TypeScript and Python MCPs now have identical file download capabilities

### 🐛 **Bug Analysis**
- **Root Cause**: Axios default headers (`Authorization: Bearer ...`) were interfering with HMAC-signed requests
- **Symptom**: 403 Forbidden errors on files that should be downloadable with proper credentials  
- **Solution**: Removed global headers, set appropriate headers per request based on authentication method

## [0.1.7] - 2025-09-03

### 🔧 Authentication Improvements  
- **Fixed Authentication Method Selection**: Export API calls now correctly use API key+secret authentication when available, matching Python MCP behavior
- **Improved Header Management**: Bearer token headers are no longer sent when using API key+secret authentication, preventing auth conflicts
- **Enhanced Contribution Loading**: Fixed retrieval of contributions with `detail=contributions` parameter using proper authentication
- **Better Authentication Debugging**: Comprehensive testing of different authentication methods (Bearer token, API key+secret, mixed, public)

### 📊 Verification Results
- ✅ **Path extraction working correctly**: Uses real contribution IDs extracted from URLs
- ✅ **Authentication methods working**: Both Bearer token and API key+secret authentication function properly
- ✅ **Contribution data loading**: Successfully retrieves contributions with attachments using `detail=contributions`
- ✅ **Public file downloads**: Successfully downloads publicly accessible files (like meeting minutes)
- ❓ **Private file downloads**: Still require appropriate user permissions for specific contribution attachments

## [0.1.6] - 2025-09-03

### 🐛 Critical File Download Path Fixes
- **Fixed ID Mapping Issues**: Resolved critical bug where contribution IDs from export API didn't match actual download URLs
- **Enhanced Path Extraction**: Now correctly extracts real contribution and attachment IDs from download URLs
- **Improved API Path Construction**: Download paths now use correct IDs extracted from actual Indico URLs
- **Better URL Parsing**: Added regex-based extraction of contribution and attachment IDs from download URLs

### 🔧 Technical Improvements
- **Multiple Download Strategies**: Enhanced download method fallbacks with reconstructed paths
- **URL-based ID Resolution**: Fixed mismatch between export API IDs and actual file URL IDs
- **Improved Error Reporting**: Better debugging information for failed download attempts

### 🔍 Bug Analysis
- Root cause: Indico's export API returns internal IDs that don't match the public URL structure
- Solution: Extract actual IDs from download URLs to construct correct API paths
- Impact: Files that previously failed with 404 errors now use correct paths (authentication still required for private files)

## [0.1.5] - 2025-01-03

### 🐛 Critical File Download Fixes
- **Fixed File Download Authentication**: Resolved issue where TypeScript MCP couldn't download files that Python MCP could access
- **Enhanced Public Access**: Added proper public file download attempts before requiring authentication
- **Improved Error Handling**: Better error messages showing specific failure reasons (403 Forbidden, 404 Not Found, etc.)
- **Multiple Auth Strategies**: Added support for API key-only authentication and enhanced fallback logic
- **Removed Premature Auth Checks**: Files are now attempted for download even without authentication (for public files)

### 🔧 Technical Improvements
- **Better Path Resolution**: Enhanced download URL extraction and API path building
- **Comprehensive Logging**: Detailed download attempt logging with method-specific error reporting
- **Authentication Flexibility**: Support for Bearer token, API key+secret, API key-only, and public access modes
- **Error Recovery**: Graceful fallback through multiple authentication and API endpoint strategies

### 🚀 Performance
- **Parallel Authentication Attempts**: Multiple authentication methods tried in sequence for maximum compatibility
- **Enhanced File Discovery**: Better parsing of contribution attachments and event-level materials
- **Optimized Download Logic**: Reduced unnecessary authentication requirements for public content

## [0.1.4] - 2025-01-03

### 🚀 Enhanced File Download System
- **Robust Multi-Method Downloads**: Revolutionary file download system with multiple authentication fallback strategies
- **Advanced File Discovery**: Enhanced parsing of contribution attachments and event-level materials
- **Multi-Authentication Support**: Seamless switching between Bearer tokens, API keys, and token+secret authentication
- **Intelligent Path Resolution**: Multiple API endpoint attempts (modern, legacy, and alternative paths)
- **Content-Aware Processing**: Automatic content type detection and preview extraction

### 🔧 New Tools & Features
- **Enhanced get_files Tool**: 
  - Optional automatic file downloading with `download_files` parameter
  - Comprehensive file listing with source attribution and metadata
  - Real-time download progress reporting
  - Content previews for successfully downloaded files
- **New download_attachment Tool**: 
  - Direct file download using URLs from event contributions
  - Custom filename support with duplicate handling
  - Individual file download with comprehensive error reporting

### 🛠️ Technical Improvements
- **Multi-Method File Access**: Downloads attempt multiple API endpoints automatically
  - `/event/{id}/contributions/{contrib_id}/attachments/{attachment_id}/{filename}`
  - `/export/event/{id}/contrib/{contrib_id}/material/{folder_id}/{attachment_id}.bin`
  - Alternative legacy and modern API paths
- **Enhanced Error Handling**: Graceful fallback between authentication methods
- **File Management**: Automatic directory creation, duplicate filename handling, binary file support
- **Type Safety**: New TypeScript interfaces (`FileInfo`, `DownloadResult`) for better development experience

### 🔐 Authentication Enhancements
- **Automatic Auth Detection**: Smart selection between Bearer token, API key, and HMAC signature authentication
- **Fallback Strategies**: If one authentication method fails, automatically tries others
- **Binary Download Support**: Proper handling of file downloads with different authentication requirements

## [0.1.3] - 2024-12-20

### 🚀 Major Search Enhancement
- **Enhanced Multi-Stage Search**: Dramatically improved search capabilities beyond basic title/description matching
- **Speaker Search**: Now searches through event contributors and speakers by name and affiliation  
- **Contribution Search**: Searches contribution titles within events
- **Smart Result Ranking**: Prioritizes title matches, then speaker matches, sorted by recency
- **Advanced Search Strategy**: Combines Indico's search API with detailed event analysis

### 🐛 Critical Fixes
- **search_events_by_term** now uses Indico's dedicated search API instead of client-side filtering
- **API Response Handling** improved for both array and single object responses
- **Event Date Processing** now correctly handles Indico's date object format
- **Categories Search** fixed invalid detail parameter
- **File Access** improved handling of event materials and attachments

### ⚡ Technical Improvements
- Multi-stage search architecture with result deduplication
- Enhanced TypeScript interfaces with match type tracking
- Better error handling and fallback mechanisms
- Performance optimization with configurable search scope

## [0.1.2] - 2024-12-20

### Fixed
- Fixed search_events_by_term to use proper Indico search API
- Improved API response handling for single events
- Enhanced event data processing for dates and locations

## [0.1.1] - 2024-12-20

### Fixed  
- Fixed API response handling for event details
- Improved environment variable configuration
- Added support for both Claude Desktop and VS Code workflows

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