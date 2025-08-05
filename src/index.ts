#!/usr/bin/env node

import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import {
  CallToolRequestSchema,
  ErrorCode,
  ListResourcesRequestSchema,
  ListToolsRequestSchema,
  McpError,
  ReadResourceRequestSchema
} from '@modelcontextprotocol/sdk/types.js';
import { IndicoAPI } from './indicoApi.js';

interface ServerConfig {
  baseUrl: string;
  bearerToken?: string;
  apiKey?: string;
  apiSecret?: string;
}

class IndicoMcpServer {
  private server: Server;
  private config: ServerConfig | null = null;
  private api: IndicoAPI | null = null;

  constructor() {
    this.server = new Server({
      name: 'indico-mcp-server',
      version: '0.1.0'
    });

    // Auto-configure from environment variables if available
    this.initializeFromEnvironment();
    this.setupHandlers();
  }

  private initializeFromEnvironment() {
    const baseUrl = process.env.INDICO_BASE_URL;
    const bearerToken = process.env.INDICO_BEARER_TOKEN;
    const apiKey = process.env.INDICO_API_KEY;
    const apiSecret = process.env.INDICO_API_SECRET;

    if (baseUrl) {
      this.config = {
        baseUrl,
        bearerToken,
        apiKey,
        apiSecret
      };
      
      this.api = new IndicoAPI(this.config);
      console.error(`✅ Auto-configured from environment: ${baseUrl}`);
    }
  }

  private setupHandlers() {
    this.server.setRequestHandler(ListResourcesRequestSchema, async () => {
      return {
        resources: [
          {
            uri: 'help://indico-mcp-server',
            mimeType: 'text/plain',
            name: 'Indico MCP Server Help',
            description: 'Documentation and usage examples for the Indico MCP server'
          },
          {
            uri: 'config://server-status',
            mimeType: 'application/json', 
            name: 'Server Configuration',
            description: 'Current server configuration and status'
          }
        ]
      };
    });

    this.server.setRequestHandler(ReadResourceRequestSchema, async (request) => {
      const { uri } = request.params;

      if (uri === 'help://indico-mcp-server') {
        return {
          contents: [
            {
              uri,
              mimeType: 'text/plain',
              text: this.getHelpText()
            }
          ]
        };
      } else if (uri === 'config://server-status') {
        return {
          contents: [
            {
              uri,
              mimeType: 'application/json',
              text: JSON.stringify({
                configured: this.config !== null,
                baseUrl: this.config?.baseUrl || null,
                hasBearerToken: !!this.config?.bearerToken,
                hasApiKey: !!this.config?.apiKey,
                hasApiSecret: !!this.config?.apiSecret
              }, null, 2)
            }
          ]
        };
      }

      throw new McpError(ErrorCode.InvalidRequest, `Resource not found: ${uri}`);
    });

    this.server.setRequestHandler(ListToolsRequestSchema, async () => {
      return {
        tools: [
          {
            name: 'configure',
            description: 'Configure Indico server connection with Bearer token, API key, and API secret',
            inputSchema: {
              type: 'object',
              properties: {
                base_url: {
                  type: 'string',
                  description: 'Indico server URL (e.g., https://indico.cern.ch)'
                },
                bearer_token: {
                  type: 'string',
                  description: 'Bearer token (starts with \'indp_\') for API authentication'
                },
                api_key: {
                  type: 'string',
                  description: 'API key for token+secret authentication and file downloads'
                },
                api_secret: {
                  type: 'string',
                  description: 'API secret paired with api_key'
                }
              },
              required: ['base_url']
            }
          },
          {
            name: 'get_user_info',
            description: 'Get current user information',
            inputSchema: {
              type: 'object',
              properties: {}
            }
          },
          {
            name: 'search_events',
            description: 'Search for events in Indico categories',
            inputSchema: {
              type: 'object',
              properties: {
                category_id: {
                  type: 'string',
                  description: 'Category ID to search in (default: 0 for all categories)'
                },
                from_date: {
                  type: 'string',
                  description: 'Start date (YYYY-MM-DD format)'
                },
                to_date: {
                  type: 'string',
                  description: 'End date (YYYY-MM-DD format)'
                },
                limit: {
                  type: 'number',
                  description: 'Maximum number of events to return'
                },
                offset: {
                  type: 'number',
                  description: 'Number of events to skip'
                }
              }
            }
          },
          {
            name: 'search_events_by_term',
            description: 'Search for events by keyword/term across all categories',
            inputSchema: {
              type: 'object',
              properties: {
                search_term: {
                  type: 'string',
                  description: 'Search term to look for in event titles and descriptions'
                },
                category_id: {
                  type: 'string',
                  description: 'Category ID to search in (default: 0 for all categories)'
                },
                limit: {
                  type: 'number',
                  description: 'Maximum number of events to return'
                }
              },
              required: ['search_term']
            }
          },
          {
            name: 'get_event_details',
            description: 'Get detailed information about a specific event',
            inputSchema: {
              type: 'object',
              properties: {
                event_id: {
                  type: 'string',
                  description: 'Event ID to get details for'
                }
              },
              required: ['event_id']
            }
          },
          {
            name: 'search_categories',
            description: 'Search for event categories',
            inputSchema: {
              type: 'object',
              properties: {
                search_term: {
                  type: 'string',
                  description: 'Search term to look for in category names and descriptions'
                }
              }
            }
          },
          {
            name: 'get_event_contributions',
            description: 'Get contributions for a specific event',
            inputSchema: {
              type: 'object',
              properties: {
                event_id: {
                  type: 'string',
                  description: 'Event ID to get contributions for'
                }
              },
              required: ['event_id']
            }
          },
          {
            name: 'get_files',
            description: 'Get all files for an event - retrieves event details, lists all available files',
            inputSchema: {
              type: 'object',
              properties: {
                event_id: {
                  type: 'string',
                  description: 'Event ID to get files for'
                }
              },
              required: ['event_id']
            }
          }
        ]
      };
    });

    this.server.setRequestHandler(CallToolRequestSchema, async (request) => {
      const { name, arguments: args } = request.params;

      try {
        switch (name) {
          case 'configure':
            return await this.handleConfigure(args);
          case 'get_user_info':
            return await this.handleGetUserInfo();
          case 'search_events':
            return await this.handleSearchEvents(args);
          case 'search_events_by_term':
            return await this.handleSearchEventsByTerm(args);
          case 'get_event_details':
            return await this.handleGetEventDetails(args);
          case 'search_categories':
            return await this.handleSearchCategories(args);
          case 'get_event_contributions':
            return await this.handleGetEventContributions(args);
          case 'get_files':
            return await this.handleGetFiles(args);
          default:
            throw new McpError(ErrorCode.MethodNotFound, `Unknown tool: ${name}`);
        }
      } catch (error) {
        if (error instanceof McpError) {
          throw error;
        }
        throw new McpError(ErrorCode.InternalError, `Tool execution failed: ${error}`);
      }
    });
  }

  private async handleConfigure(args: any) {
    const { base_url, bearer_token, api_key, api_secret } = args;

    if (!base_url) {
      throw new McpError(ErrorCode.InvalidParams, 'base_url is required');
    }

    this.config = {
      baseUrl: base_url,
      bearerToken: bearer_token,
      apiKey: api_key,
      apiSecret: api_secret
    };

    this.api = new IndicoAPI(this.config);

    return {
      content: [
        {
          type: 'text',
          text: `✅ Indico MCP server configured successfully!\n\nBase URL: ${base_url}\nBearer Token: ${bearer_token ? '✅ Provided' : '❌ Not provided'}\nAPI Key: ${api_key ? '✅ Provided' : '❌ Not provided'}\nAPI Secret: ${api_secret ? '✅ Provided' : '❌ Not provided'}`
        }
      ]
    };
  }

  private async handleGetUserInfo() {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    try {
      const userInfo = await this.api.getUserInfo();
      return {
        content: [
          {
            type: 'text',
            text: `User Information:\n${JSON.stringify(userInfo, null, 2)}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to get user info: ${error}`);
    }
  }

  private async handleSearchEvents(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { category_id, from_date, to_date, limit, offset } = args;

    try {
      const result = await this.api.searchEvents({
        categoryId: category_id,
        from: from_date,
        to: to_date,
        limit: limit,
        offset: offset
      });

      return {
        content: [
          {
            type: 'text',
            text: `Found ${result.total} events:\n\n${result.events.map(event => 
              `• ${event.title} (ID: ${event.id})\n  Date: ${event.startDate}${event.endDate !== event.startDate ? ` - ${event.endDate}` : ''}\n  ${event.description ? `Description: ${event.description.substring(0, 100)}${event.description.length > 100 ? '...' : ''}\n` : ''}  URL: ${event.url || 'N/A'}`
            ).join('\n\n')}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to search events: ${error}`);
    }
  }

  private async handleSearchEventsByTerm(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { search_term, category_id, limit } = args;

    try {
      const result = await this.api.searchEventsByTerm(search_term, category_id, limit);

      return {
        content: [
          {
            type: 'text',
            text: `Found ${result.events.length} events matching "${search_term}":\n\n${result.events.map(event => 
              `• ${event.title} (ID: ${event.id})\n  Date: ${event.startDate}${event.endDate !== event.startDate ? ` - ${event.endDate}` : ''}\n  ${event.description ? `Description: ${event.description.substring(0, 100)}${event.description.length > 100 ? '...' : ''}\n` : ''}  URL: ${event.url || 'N/A'}`
            ).join('\n\n')}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to search events by term: ${error}`);
    }
  }

  private async handleGetEventDetails(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { event_id } = args;

    try {
      const event = await this.api.getEventDetails(event_id);

      if (!event) {
        return {
          content: [
            {
              type: 'text',
              text: `Event ${event_id} not found or not accessible.`
            }
          ]
        };
      }

      return {
        content: [
          {
            type: 'text',
            text: `Event Details:\n\nTitle: ${event.title}\nID: ${event.id}\nStart Date: ${event.startDate}\nEnd Date: ${event.endDate}\nLocation: ${event.location || 'N/A'}\nURL: ${event.url || 'N/A'}\n\nDescription:\n${event.description || 'No description available'}\n\n${event.contributions ? `Contributions: ${event.contributions.length}` : 'No contributions'}\n${event.materials ? `Materials: ${event.materials.length}` : 'No materials'}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to get event details: ${error}`);
    }
  }

  private async handleSearchCategories(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { search_term } = args;

    try {
      const categories = await this.api.searchCategories(search_term);

      return {
        content: [
          {
            type: 'text',
            text: `Found ${categories.length} categories:\n\n${categories.map((cat: any) => 
              `• ${cat.title || cat.name} (ID: ${cat.id})\n  ${cat.description ? `Description: ${cat.description.substring(0, 100)}${cat.description.length > 100 ? '...' : ''}` : 'No description'}`
            ).join('\n\n')}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to search categories: ${error}`);
    }
  }

  private async handleGetEventContributions(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { event_id } = args;

    try {
      const contributions = await this.api.getEventContributions(event_id);

      return {
        content: [
          {
            type: 'text',
            text: `Found ${contributions.length} contributions for event ${event_id}:\n\n${contributions.map((contrib: any, index: number) => 
              `${index + 1}. ${contrib.title || 'Untitled'}\n   Speaker: ${contrib.speakers?.map((s: any) => s.name || s.fullName).join(', ') || 'N/A'}\n   Duration: ${contrib.duration || 'N/A'}\n   ${contrib.description ? `Description: ${contrib.description.substring(0, 100)}${contrib.description.length > 100 ? '...' : ''}` : ''}`
            ).join('\n\n')}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to get event contributions: ${error}`);
    }
  }

  private async handleGetFiles(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { event_id } = args;

    try {
      const files = await this.api.getFiles(event_id);

      return {
        content: [
          {
            type: 'text',
            text: `Found ${files.length} files for event ${event_id}:\n\n${files.map((file: any, index: number) => 
              `${index + 1}. ${file.name || file.filename || 'Unnamed file'}\n   Type: ${file.type || 'Unknown'}\n   Size: ${file.size || 'Unknown'}\n   URL: ${file.url || file.download_url || 'N/A'}`
            ).join('\n\n')}`
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to get files: ${error}`);
    }
  }

  private getHelpText(): string {
    return `
# Indico MCP Server

This server provides tools to interact with Indico event management systems.

## Configuration

First, configure the server with your Indico instance details:

\`\`\`
configure {
  "base_url": "https://indico.cern.ch",
  "bearer_token": "your_bearer_token_here",
  "api_key": "your_api_key_here",
  "api_secret": "your_api_secret_here"
}
\`\`\`

## Available Tools

- **get_user_info**: Get current user information
- **search_events**: Search for events in categories
- **search_events_by_term**: Search events by keyword
- **get_event_details**: Get detailed event information
- **search_categories**: Search event categories
- **get_event_contributions**: Get event contributions
- **get_files**: Get event files and attachments

## Authentication

The server supports three authentication methods:
1. Bearer tokens (indp_ prefixed) for most operations
2. API keys for legacy operations
3. Token+secret pairs for file downloads

Get your tokens from: [Your Indico URL]/user/preferences/api

Required scopes:
- read:legacy_api (for basic operations)
- write:legacy_api (for creating events)
- read:user (for user information)
    `.trim();
  }

  async run() {
    const transport = new StdioServerTransport();
    await this.server.connect(transport);
    console.error('Indico MCP Server running on stdio');
  }
}

const server = new IndicoMcpServer();
server.run().catch(console.error);