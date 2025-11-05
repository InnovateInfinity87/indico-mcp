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
    const bearerToken = process.env.BEARER_TOKEN || process.env.INDICO_BEARER_TOKEN;
    const apiKey = process.env.API_KEY || process.env.INDICO_API_KEY;
    const apiSecret = process.env.API_SECRET || process.env.INDICO_API_SECRET;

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
            description: 'Comprehensive search across all Indico content types by keyword/term - searches categories, events, contributions, subcontributions, attachments, and event notes',
            inputSchema: {
              type: 'object',
              properties: {
                search_term: {
                  type: 'string',
                  description: 'Search term to find content across all types (e.g., \'physics\', \'conference\', \'velotti test\')'
                },
                limit: {
                  type: 'number',
                  description: 'Maximum number of results per content type (default: 50)'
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
            description: 'Get all files for an event and optionally download them - retrieves event details, lists files, and can automatically download all attachments',
            inputSchema: {
              type: 'object',
              properties: {
                event_id: {
                  type: 'string',
                  description: 'Event ID to get all files from'
                },
                download_files: {
                  type: 'boolean',
                  description: 'Whether to automatically download all found files (default: false)'
                }
              },
              required: ['event_id']
            }
          },
          {
            name: 'search_rooms',
            description: 'Get information about specific rooms in Indico',
            inputSchema: {
              type: 'object',
              properties: {
                location: {
                  type: 'string',
                  description: 'Location (e.g., CERN)'
                },
                room_ids: {
                  type: 'array',
                  items: { type: 'string' },
                  description: 'List of room IDs to get information for (required due to API format /export/room/LOCATION/ID.TYPE)'
                },
                capacity: {
                  type: 'number',
                  description: 'Minimum room capacity (for filtering results)'
                },
                equipment: {
                  type: 'array',
                  items: { type: 'string' },
                  description: 'Required equipment (for filtering results)'
                }
              },
              required: ['location', 'room_ids']
            }
          },
          {
            name: 'create_event',
            description: 'Create a new event in Indico (requires write permissions)',
            inputSchema: {
              type: 'object',
              properties: {
                title: {
                  type: 'string',
                  description: 'Event title'
                },
                category_id: {
                  type: 'string',
                  description: 'Category ID where to create the event'
                },
                event_type: {
                  type: 'string',
                  enum: ['lecture', 'meeting', 'conference'],
                  description: 'Type of event'
                },
                start_date: {
                  type: 'string',
                  description: 'Start date and time (ISO format)'
                },
                end_date: {
                  type: 'string',
                  description: 'End date and time (ISO format)'
                },
                timezone: {
                  type: 'string',
                  description: 'Timezone (e.g., Europe/Zurich)'
                },
                description: {
                  type: 'string',
                  description: 'Event description'
                },
                location: {
                  type: 'string',
                  description: 'Event location'
                },
                room: {
                  type: 'string',
                  description: 'Room name or ID'
                }
              },
              required: ['title', 'category_id', 'event_type']
            }
          },
          {
            name: 'book_room',
            description: 'Book a room in Indico (requires write permissions)',
            inputSchema: {
              type: 'object',
              properties: {
                room_id: {
                  type: 'string',
                  description: 'Room ID to book'
                },
                location: {
                  type: 'string',
                  description: 'Location (e.g., CERN)'
                },
                start_datetime: {
                  type: 'string',
                  description: 'Start date and time (ISO format: 2024-12-25T14:30:00)'
                },
                end_datetime: {
                  type: 'string',
                  description: 'End date and time (ISO format: 2024-12-25T16:30:00)'
                },
                reason: {
                  type: 'string',
                  description: 'Reason for booking'
                },
                username: {
                  type: 'string',
                  description: 'Username for the booking (required by API)'
                }
              },
              required: ['room_id', 'location', 'start_datetime', 'end_datetime', 'reason', 'username']
            }
          },
          {
            name: 'get_reservations',
            description: 'Get room reservations',
            inputSchema: {
              type: 'object',
              properties: {
                location: {
                  type: 'string',
                  description: 'Location (e.g., CERN)'
                },
                from_date: {
                  type: 'string',
                  description: 'Start date (YYYY-MM-DD)'
                },
                to_date: {
                  type: 'string',
                  description: 'End date (YYYY-MM-DD)'
                },
                booked_for: {
                  type: 'string',
                  description: 'Username of person who made the booking'
                },
                room_id: {
                  type: 'string',
                  description: 'Specific room ID'
                }
              },
              required: ['location']
            }
          },
          {
            name: 'download_attachment',
            description: 'Download a file attachment from an event contribution using its download URL',
            inputSchema: {
              type: 'object',
              properties: {
                download_url: {
                  type: 'string',
                  description: 'The download URL of the attachment (e.g., from event contribution folders)'
                },
                filename: {
                  type: 'string',
                  description: 'Optional custom filename for the downloaded file'
                }
              },
              required: ['download_url']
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
          case 'download_attachment':
            return await this.handleDownloadAttachment(args);
          case 'search_rooms':
            return await this.handleSearchRooms(args);
          case 'create_event':
            return await this.handleCreateEvent(args);
          case 'book_room':
            return await this.handleBookRoom(args);
          case 'get_reservations':
            return await this.handleGetReservations(args);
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

    const { search_term, limit = 50 } = args;

    try {
      const searchResult = await this.api.searchEventsByTerm(search_term, limit);

      let text = `Comprehensive search results for '${search_term}':\n`;
      text += `Total items found across all content types: ${searchResult.total}\n\n`;

      if (searchResult.total === 0) {
        text += 'No results found. Try:\n';
        text += '- Using more general search terms\n';
        text += '- Checking spelling and trying synonyms\n';
        text += '- Searching in specific categories with search_events\n';
        text += '- Using broader keywords\n';

        return {
          content: [
            {
              type: 'text',
              text
            }
          ]
        };
      }

      // Display results by category
      for (const [searchType, data] of Object.entries(searchResult.results)) {
        const displayName = data.display_name;
        const results = data.results;
        const count = data.count;

        text += `📋 ${displayName} (${count} found):\n`;

        // Display first few results of each type
        const displayLimit = Math.min(5, results.length);
        for (let i = 0; i < displayLimit; i++) {
          // Use the formatSearchResult method from the API class
          const formatted = (this.api as any).formatSearchResult(results[i], searchType, i + 1);
          text += formatted;
        }

        if (count > displayLimit) {
          text += `   ... and ${count - displayLimit} more ${displayName.toLowerCase()}\n`;
        }
        text += '\n';
      }

      // Add helpful suggestions for next steps
      text += '💡 Next steps:\n';
      text += '- Use get_event_details(event_id) for detailed event information\n';
      text += '- Use get_event_contributions(event_id) to see event contributions\n';
      text += '- Use get_files(event_id) to download event materials\n';

      return {
        content: [
          {
            type: 'text',
            text
          }
        ]
      };
    } catch (error) {
      return {
        content: [
          {
            type: 'text',
            text: `❌ Error searching content: ${error}\n\n` +
                  'Possible issues:\n' +
                  '- Search API endpoint may not be available on this Indico instance\n' +
                  '- Insufficient permissions to search content\n' +
                  '- Search term may contain invalid characters\n' +
                  '- Network connectivity issues\n' +
                  '- Try searching within specific categories using search_events\n' +
                  '- Consider using get_event_details if you know the event ID'
          }
        ]
      };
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

    const { event_id, download_files = false } = args;

    try {
      const result = await this.api.getFiles(event_id, download_files);

      let text = `Files for event ${event_id}:\n\n📊 Total files found: ${result.files.length}\n\n`;

      if (result.files.length > 0) {
        text += 'File Details:\n';
        result.files.forEach((file, index) => {
          text += `${index + 1}. ${file.filename}\n`;
          text += `   Source: ${file.source}\n`;
          text += `   Size: ${file.size}\n`;
          text += `   Type: ${file.type}\n`;
          if (file.api_path) {
            text += `   API Path: ${file.api_path}\n`;
          }
          text += '\n';
        });

        if (download_files && result.downloads) {
          text += `\n🔽 Download Results:\n`;
          const successful = result.downloads.filter(d => d.success).length;
          const failed = result.downloads.filter(d => !d.success).length;
          
          text += `✅ Successful: ${successful}, ❌ Failed: ${failed}\n\n`;
          
          result.downloads.forEach(download => {
            if (download.success) {
              text += `✅ Downloaded: ${download.filename}\n`;
              text += `   Size: ${download.size} bytes\n`;
              text += `   Type: ${download.contentType}\n`;
              text += `   Saved to: ${download.filePath}\n`;
              if (download.content && download.content.length < 500) {
                text += `   Content preview:\n${download.content}\n`;
              }
            } else {
              text += `❌ Failed: ${download.filename}\n`;
              text += `   Error: ${download.error}\n`;
            }
            text += '\n';
          });
        } else if (!download_files) {
          text += '\n💡 Set download_files=true to download the files.\n';
        }
      } else {
        text += 'No files found for this event.\n';
        text += 'This could mean:\n';
        text += '- Event has no attached materials or contributions\n';
        text += '- Files are in a different structure not yet supported\n';
        text += '- You may not have permission to see the materials\n';
      }

      return {
        content: [
          {
            type: 'text',
            text
          }
        ]
      };
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to get files: ${error}`);
    }
  }

  private async handleDownloadAttachment(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    const { download_url, filename } = args;

    try {
      const result = await this.api.downloadSingleAttachment(download_url, filename);

      if (result.success) {
        let text = `✅ Downloaded single attachment:\n\n`;
        text += `Filename: ${result.filename}\n`;
        text += `Size: ${result.size} bytes\n`;
        text += `Type: ${result.contentType}\n`;
        text += `Downloaded from: ${download_url}\n`;
        text += `Saved to: ${result.filePath}\n\n`;
        
        if (result.content) {
          text += `Content preview:\n${result.content}\n`;
        }

        return {
          content: [
            {
              type: 'text',
              text
            }
          ]
        };
      } else {
        return {
          content: [
            {
              type: 'text',
              text: `❌ Error downloading attachment: ${result.error}\n\nPossible issues:\n- Invalid download URL\n- File is private and you don't have access\n- Network connectivity issues\n- Authentication problems`
            }
          ]
        };
      }
    } catch (error) {
      throw new McpError(ErrorCode.InternalError, `Failed to download attachment: ${error}`);
    }
  }

  private async handleSearchRooms(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    return {
      content: [
        {
          type: 'text',
          text: '❌ Room search not yet implemented in TypeScript version.\n\nUse Indico web interface to find room IDs, then use specific room API endpoints.\n\nThis feature requires additional API integration.'
        }
      ]
    };
  }

  private async handleCreateEvent(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    return {
      content: [
        {
          type: 'text',
          text: '❌ Event creation not yet implemented in TypeScript version.\n\nThis feature requires additional API integration and permissions.\n\nPlease use the Indico web interface to create events.'
        }
      ]
    };
  }

  private async handleBookRoom(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    return {
      content: [
        {
          type: 'text',
          text: '❌ Room booking not yet implemented in TypeScript version.\n\nThis feature requires additional API integration and proper authentication setup.\n\nPlease use the Indico web interface for room bookings.'
        }
      ]
    };
  }

  private async handleGetReservations(args: any) {
    if (!this.api) {
      throw new McpError(ErrorCode.InvalidRequest, 'Server not configured. Use configure tool first.');
    }

    return {
      content: [
        {
          type: 'text',
          text: '❌ Reservation listing not yet implemented in TypeScript version.\n\nThis feature requires additional API integration.\n\nPlease use the Indico web interface to view reservations.'
        }
      ]
    };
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
- **get_files**: Get event files and optionally download them
- **download_attachment**: Download a specific file using its URL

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