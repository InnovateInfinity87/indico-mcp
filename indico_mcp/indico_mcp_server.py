#!/usr/bin/env python3
"""
Indico MCP Server

This server provides tools to interact with Indico (https://getindico.io/),
an event management system used at CERN and other organizations.

Features:
- Search for events, categories, and rooms
- Create new events
- Book rooms
- Export event data and reservations

Based on Indico HTTP API documentation:
https://docs.getindico.io/en/stable/http-api/

Uses modern Bearer token authentication (API tokens starting with 'indp_')
"""

import asyncio
import json
import os
from typing import Optional

from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.types import (
    Resource,
    Tool,
)
import mcp.server.stdio
import mcp.types as types

# Handle imports for both direct execution and module usage
try:
    from .indico_api import IndicoAPI, IndicoClient
except ImportError:
    from indico_api import IndicoAPI, IndicoClient

# Shared JSON schema for speaker objects (used across multiple tool definitions)
SPEAKER_SCHEMA = {
    "type": "object",
    "properties": {
        "first_name": {"type": "string"},
        "last_name": {"type": "string"},
        "email": {"type": "string"},
        "affiliation": {"type": "string"},
    },
    "required": ["first_name", "last_name"],
}

SPEAKERS_PROPERTY = {
    "type": "array",
    "items": SPEAKER_SCHEMA,
}

# Server configuration
app: Server = Server("indico-mcp-server")

# Global configuration - will be set via environment variables or configure tool
INDICO_BASE_URL = ""  # Will be set during initialization
BEARER_TOKEN = ""  # Will be set during initialization (Bearer token)

# Global API instance
api: Optional[IndicoAPI] = None
client: Optional[IndicoClient] = None


@app.list_resources()
async def handle_list_resources() -> list[Resource]:
    """List available Indico resources"""
    return [
        Resource(
            uri="indico://help",  # type: ignore
            name="Indico MCP Server Help",
            description="Documentation and usage examples for the Indico MCP server",
            mimeType="text/plain",
        ),
        Resource(
            uri="indico://config",  # type: ignore
            name="Server Configuration",
            description="Current server configuration and status",
            mimeType="application/json",
        ),
    ]


@app.read_resource()
async def handle_read_resource(uri) -> str:
    """Read resource content"""
    if uri == "indico://help":
        return """Indico MCP Server Help

This server provides tools to interact with Indico event management system using modern Bearer token authentication.

Available Tools:
- search_events: Search for events in categories
- search_events_by_term: Comprehensive search across all content types (categories, events, contributions, subcontributions, attachments, event notes)
- search_rooms: Search for available rooms
- get_event_details: Get detailed information about a specific event
- get_event_contributions: Get contributions for a specific event
- create_event: Create a new event in Indico (requires permissions)
- book_room: Book a room for a specific time period
- get_reservations: Get room reservations
- search_categories: Search for event categories
- get_user_info: Get current user information
- get_files: Get all files for an event and download them - retrieves event details, lists files, and downloads all attachments
- download_attachment: Download a single file attachment using its download URL (used internally by get_files)
- create_session: Create a session within an event (requires manage permissions)
- create_contribution: Create a contribution/talk with speakers (requires manage permissions)
- add_timetable_entry: Schedule items in the event timetable
- delete_timetable_entry: Remove timetable entries
- create_event_with_agenda: Create event with full agenda in one call

Configuration:
Set the following environment variables or use the configure tool:
- INDICO_BASE_URL: Your Indico instance URL (e.g., https://indico.cern.ch)
- INDICO_API_TOKEN: Your Indico API key or Bearer token

Authentication Options:
1. Bearer Token (recommended for most operations):
   - Go to "Preferences" → "API tokens"
   - Create token with required scopes (starts with 'indp_')
   - Required scopes: read:legacy_api, write:legacy_api, read:user

2. API Key (required for room booking):
   - Go to "Preferences" → "HTTP API"
   - Generate a persistent API key (40-character string)
   - Room booking specifically requires this format

Note: Room booking uses traditional API key authentication, while other operations
can use modern Bearer tokens. Use an API key if you need room booking functionality.

Examples:
- Search events: search_events({"category_id": "4648", "from_date": "2024-01-01"})
- Comprehensive search: search_events_by_term({"search_term": "velotti test"})
- Get event details: get_event_details({"event_id": "137346", "include_contributions": true})
- Get event contributions: get_event_contributions({"event_id": "137346", "limit": 10})
- Get contributions with subcontributions: get_event_contributions({"event_id": "137346", "include_subcontributions": true})
- Get and download all event files: get_files({"event_id": "137346"})
- Get event files without downloading: get_files({"event_id": "137346", "download_files": false})
"""
    elif uri == "indico://config":
        return json.dumps(
            {
                "base_url": INDICO_BASE_URL,
                "has_bearer_token": bool(BEARER_TOKEN),
                "bearer_token_prefix": BEARER_TOKEN[:8] + "..."
                if BEARER_TOKEN
                else "None",
                "authenticated": api is not None,
            },
            indent=2,
        )
    else:
        raise ValueError(f"Unknown resource: {uri}")


@app.list_tools()
async def handle_list_tools() -> list[Tool]:
    """List available tools"""
    return [
        Tool(
            name="configure",
            description="Configure Indico server connection with Bearer token authentication",
            inputSchema={
                "type": "object",
                "properties": {
                    "base_url": {
                        "type": "string",
                        "description": "Indico server URL (e.g., https://indico.cern.ch)",
                    },
                    "bearer_token": {
                        "type": "string",
                        "description": "Bearer token (starts with 'indp_') for API authentication",
                    },
                },
                "required": ["base_url"],
            },
        ),
        Tool(
            name="get_user_info",
            description="Get current user information",
            inputSchema={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        ),
        Tool(
            name="search_events",
            description="Search for events in Indico categories",
            inputSchema={
                "type": "object",
                "properties": {
                    "category_id": {
                        "type": "string",
                        "description": "Category ID to search in",
                    },
                    "from_date": {
                        "type": "string",
                        "description": "Start date (YYYY-MM-DD format)",
                    },
                    "to_date": {
                        "type": "string",
                        "description": "End date (YYYY-MM-DD format)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 50)",
                    },
                    "only_public": {
                        "type": "boolean",
                        "description": "Only return public events (default: false)",
                    },
                },
                "required": ["category_id"],
            },
        ),
        Tool(
            name="search_events_by_term",
            description="Comprehensive search across all Indico content types by keyword/term - searches categories, events, contributions, subcontributions, attachments, and event notes",
            inputSchema={
                "type": "object",
                "properties": {
                    "search_term": {
                        "type": "string",
                        "description": "Search term to find content across all types (e.g., 'physics', 'conference', 'velotti test')",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results per content type (default: 50)",
                    },
                },
                "required": ["search_term"],
            },
        ),
        Tool(
            name="search_rooms",
            description="Get information about specific rooms in Indico",
            inputSchema={
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "Location (e.g., CERN)",
                    },
                    "room_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of room IDs to get information for (required due to API format /export/room/LOCATION/ID.TYPE)",
                    },
                    "capacity": {
                        "type": "integer",
                        "description": "Minimum room capacity (for filtering results)",
                    },
                    "equipment": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Required equipment (for filtering results)",
                    },
                },
                "required": ["location", "room_ids"],
            },
        ),
        Tool(
            name="get_event_details",
            description="Get detailed information about a specific event",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event ID"},
                    "include_contributions": {
                        "type": "boolean",
                        "description": "Include contributions in the response",
                    },
                    "include_sessions": {
                        "type": "boolean",
                        "description": "Include sessions in the response",
                    },
                },
                "required": ["event_id"],
            },
        ),
        Tool(
            name="create_event",
            description="Create a new event in Indico (requires write permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Event title"},
                    "category_id": {
                        "type": "string",
                        "description": "Category ID where to create the event",
                    },
                    "event_type": {
                        "type": "string",
                        "enum": ["lecture", "meeting", "conference"],
                        "description": "Type of event",
                    },
                    "start_date": {
                        "type": "string",
                        "description": "Start date and time (ISO format)",
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End date and time (ISO format)",
                    },
                    "timezone": {
                        "type": "string",
                        "description": "Timezone (e.g., Europe/Zurich)",
                    },
                    "description": {
                        "type": "string",
                        "description": "Event description",
                    },
                    "location": {
                        "type": "string",
                        "description": "Event location",
                    },
                    "room": {
                        "type": "string",
                        "description": "Room name or ID",
                    },
                    "speakers": {
                        **SPEAKERS_PROPERTY,
                        "description": "List of event speakers/chairpersons",
                    },
                },
                "required": ["title", "category_id", "event_type"],
            },
        ),
        Tool(
            name="book_room",
            description="Book a room in Indico (requires write permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "room_id": {
                        "type": "string",
                        "description": "Room ID to book",
                    },
                    "location": {
                        "type": "string",
                        "description": "Location (e.g., CERN)",
                    },
                    "start_datetime": {
                        "type": "string",
                        "description": "Start date and time (ISO format: 2024-12-25T14:30:00)",
                    },
                    "end_datetime": {
                        "type": "string",
                        "description": "End date and time (ISO format: 2024-12-25T16:30:00)",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Reason for booking",
                    },
                    "username": {
                        "type": "string",
                        "description": "Username for the booking (required by API)",
                    },
                },
                "required": [
                    "room_id",
                    "location",
                    "start_datetime",
                    "end_datetime",
                    "reason",
                    "username",
                ],
            },
        ),
        Tool(
            name="get_reservations",
            description="Get room reservations",
            inputSchema={
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "Location (e.g., CERN)",
                    },
                    "from_date": {
                        "type": "string",
                        "description": "Start date (YYYY-MM-DD)",
                    },
                    "to_date": {
                        "type": "string",
                        "description": "End date (YYYY-MM-DD)",
                    },
                    "booked_for": {
                        "type": "string",
                        "description": "Username of person who made the booking",
                    },
                    "room_id": {
                        "type": "string",
                        "description": "Specific room ID",
                    },
                },
                "required": ["location"],
            },
        ),
        Tool(
            name="search_categories",
            description="Search for event categories",
            inputSchema={
                "type": "object",
                "properties": {
                    "category_id": {
                        "type": "string",
                        "description": "Parent category ID (default: 0 for root)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results",
                    },
                },
            },
        ),
        Tool(
            name="get_event_contributions",
            description="Get contributions for a specific event",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {
                        "type": "string",
                        "description": "Event ID to get contributions from",
                    },
                    "include_subcontributions": {
                        "type": "boolean",
                        "description": "Include subcontributions nested inside contributions (default: false)",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of contributions to display (default: no limit)",
                    },
                },
                "required": ["event_id"],
            },
        ),
        Tool(
            name="get_files",
            description="Get all files for an event and optionally download them - retrieves event details, lists all available files, and can automatically download all attachments",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {
                        "type": "string",
                        "description": "Event ID to get all files from",
                    },
                    "download_files": {
                        "type": "boolean",
                        "description": "Whether to automatically download all found files (default: true)",
                    },
                },
                "required": ["event_id"],
            },
        ),
        Tool(
            name="download_attachment",
            description="Download a file attachment from an event contribution using its download URL",
            inputSchema={
                "type": "object",
                "properties": {
                    "download_url": {
                        "type": "string",
                        "description": "The download URL of the attachment (e.g., from event contribution folders)",
                    },
                    "filename": {
                        "type": "string",
                        "description": "Optional custom filename for the downloaded file",
                    },
                },
                "required": ["download_url"],
            },
        ),
        Tool(
            name="create_session",
            description="Create a session within an existing event (requires manage permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event ID to add session to"},
                    "title": {"type": "string", "description": "Session title"},
                    "description": {"type": "string", "description": "Session description"},
                    "colors": {
                        "type": "object",
                        "properties": {
                            "background": {"type": "string", "description": "Background color hex (e.g., '#1a1a5c')"},
                            "text": {"type": "string", "description": "Text color hex (e.g., '#ffffff')"},
                        },
                        "description": "Session display colors",
                    },
                },
                "required": ["event_id", "title"],
            },
        ),
        Tool(
            name="create_contribution",
            description="Create a contribution/talk within an event, optionally in a session (requires manage permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event ID to add contribution to"},
                    "title": {"type": "string", "description": "Contribution title"},
                    "description": {"type": "string", "description": "Contribution description"},
                    "duration_minutes": {"type": "integer", "description": "Duration in minutes (default: 20)"},
                    "speakers": {
                        **SPEAKERS_PROPERTY,
                        "description": "List of speakers for this contribution",
                    },
                    "session_id": {"type": "string", "description": "Session ID to assign contribution to (optional)"},
                },
                "required": ["event_id", "title"],
            },
        ),
        Tool(
            name="add_timetable_entry",
            description="Schedule a session or contribution in the event timetable (requires manage permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event ID"},
                    "entry_type": {
                        "type": "string",
                        "enum": ["session_block", "contribution"],
                        "description": "Type of timetable entry",
                    },
                    "object_id": {"type": "string", "description": "ID of the session or contribution to schedule"},
                    "start_date": {"type": "string", "description": "Start date and time (ISO format)"},
                    "duration_minutes": {"type": "integer", "description": "Duration in minutes"},
                },
                "required": ["event_id", "entry_type", "object_id", "start_date"],
            },
        ),
        Tool(
            name="delete_timetable_entry",
            description="Remove a timetable entry from an event (requires manage permissions)",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event ID"},
                    "entry_id": {"type": "string", "description": "Timetable entry ID to remove"},
                },
                "required": ["event_id", "entry_id"],
            },
        ),
        Tool(
            name="create_event_with_agenda",
            description="Create a new event with a full agenda (sessions and contributions) in one call. Items with 'contributions' key become sessions with nested talks; items without become standalone contributions.",
            inputSchema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Event title"},
                    "category_id": {"type": "string", "description": "Category ID where to create the event"},
                    "event_type": {
                        "type": "string",
                        "enum": ["lecture", "meeting", "conference"],
                        "description": "Type of event",
                    },
                    "start_date": {"type": "string", "description": "Start date and time (ISO format)"},
                    "end_date": {"type": "string", "description": "End date and time (ISO format)"},
                    "timezone": {"type": "string", "description": "Timezone (e.g., Europe/Zurich)"},
                    "description": {"type": "string", "description": "Event description"},
                    "location": {"type": "string", "description": "Event location/venue"},
                    "room": {"type": "string", "description": "Room name"},
                    "speakers": {
                        **SPEAKERS_PROPERTY,
                        "description": "Event-level speakers/chairpersons",
                    },
                    "agenda": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string", "description": "Session or contribution title"},
                                "description": {"type": "string"},
                                "duration_minutes": {"type": "integer", "description": "Duration in minutes (for standalone contributions)"},
                                "speakers": SPEAKERS_PROPERTY,
                                "contributions": {
                                    "type": "array",
                                    "description": "If present, this item becomes a session with these contributions as talks",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "title": {"type": "string"},
                                            "description": {"type": "string"},
                                            "duration_minutes": {"type": "integer"},
                                            "speakers": SPEAKERS_PROPERTY,
                                        },
                                        "required": ["title"],
                                    },
                                },
                            },
                            "required": ["title"],
                        },
                        "description": "Agenda items. Items with 'contributions' become sessions; items without become standalone contributions.",
                    },
                },
                "required": ["title", "category_id", "event_type", "start_date", "end_date"],
            },
        ),
    ]


@app.call_tool()
async def handle_call_tool(
    name: str, arguments: dict
) -> list[types.TextContent]:
    """Handle tool calls"""
    global INDICO_BASE_URL, BEARER_TOKEN, api, client

    if name == "configure":
        INDICO_BASE_URL = arguments["base_url"]
        BEARER_TOKEN = arguments.get("bearer_token", "")

        # Initialize API client with Bearer token
        api = IndicoAPI(
            INDICO_BASE_URL,
            bearer_token=BEARER_TOKEN if BEARER_TOKEN else None,
        )
        client = IndicoClient(api)

        # Test the connection
        try:
            user_info = await api.get("/api/user/")
            user_name = f"{user_info.get('first_name', '')} {user_info.get('last_name', '')}".strip()

            auth_info = ""
            if BEARER_TOKEN:
                auth_info = f"Bearer Token: {BEARER_TOKEN[:8]}...\n"
            else:
                auth_info = "No authentication (public access only)\n"

            return [
                types.TextContent(
                    type="text",
                    text=f"✅ Successfully configured Indico connection to {INDICO_BASE_URL}\n"
                    f"Authenticated as: {user_name or user_info.get('email', 'Unknown user')}\n"
                    f"{auth_info}"
                    f"User ID: {user_info.get('id', 'Unknown')}",
                )
            ]
        except Exception as e:
            auth_info = ""
            if BEARER_TOKEN:
                auth_info = f"Bearer Token: {BEARER_TOKEN[:8]}...\n"
            else:
                auth_info = "No authentication (public access only)\n"

            return [
                types.TextContent(
                    type="text",
                    text=f"⚠️ Configured Indico connection to {INDICO_BASE_URL}\n"
                    f"{auth_info}"
                    f"Note: Could not verify user info ({e}). This might be normal if read:user scope is not granted or no authentication is provided.",
                )
            ]

    # Check if API is configured
    if not client:
        return [
            types.TextContent(
                type="text",
                text="❌ Please configure the Indico connection first using the 'configure' tool",
            )
        ]

    try:
        # Delegate all tool calls to the client
        if name == "get_user_info":
            return await client.get_user_info()
        elif name == "search_events":
            return await client.search_events(
                arguments["category_id"],
                arguments.get("from_date"),
                arguments.get("to_date"),
                arguments.get("limit"),
                arguments.get("only_public", False),
            )
        elif name == "search_events_by_term":
            return await client.search_events_by_term(
                arguments["search_term"], arguments.get("limit", 50)
            )
        elif name == "search_rooms":
            return [
                types.TextContent(
                    type="text",
                    text="❌ Room search not yet implemented. "
                    "Use Indico web interface to find room IDs, "
                    "then use specific room API endpoints.",
                )
            ]
        elif name == "get_event_details":
            return await client.get_event_details(
                arguments["event_id"],
                arguments.get("include_contributions", False),
                arguments.get("include_sessions", False),
            )
        elif name == "create_event":
            return await client.create_event(
                title=arguments["title"],
                category_id=arguments["category_id"],
                event_type=arguments["event_type"],
                start_date=arguments.get("start_date"),
                end_date=arguments.get("end_date"),
                timezone=arguments.get("timezone"),
                description=arguments.get("description"),
                location=arguments.get("location"),
                room=arguments.get("room"),
                speakers=arguments.get("speakers"),
            )
        elif name == "book_room":
            return await client.book_room(
                room_id=arguments["room_id"],
                location=arguments["location"],
                start_datetime=arguments["start_datetime"],
                end_datetime=arguments["end_datetime"],
                reason=arguments["reason"],
                username=arguments["username"],
            )
        elif name == "get_reservations":
            return await client.get_reservations(
                location=arguments["location"],
                from_date=arguments.get("from_date"),
                to_date=arguments.get("to_date"),
                booked_for=arguments.get("booked_for"),
                room_id=arguments.get("room_id"),
            )
        elif name == "search_categories":
            return await client.search_categories(
                arguments.get("category_id", "0"), arguments.get("limit")
            )
        elif name == "get_event_contributions":
            return await client.get_event_contributions(
                arguments["event_id"],
                arguments.get("include_subcontributions", False),
                arguments.get("limit"),
            )
        elif name == "get_files":
            return await client.get_files(
                arguments["event_id"], arguments.get("download_files", True)
            )
        elif name == "download_attachment":
            return await client.download_single_attachment(
                arguments["download_url"], arguments.get("filename")
            )
        elif name == "create_session":
            return await client.create_session(
                event_id=arguments["event_id"],
                title=arguments["title"],
                description=arguments.get("description"),
                colors=arguments.get("colors"),
            )
        elif name == "create_contribution":
            return await client.create_contribution(
                event_id=arguments["event_id"],
                title=arguments["title"],
                description=arguments.get("description"),
                duration_minutes=arguments.get("duration_minutes"),
                speakers=arguments.get("speakers"),
                session_id=arguments.get("session_id"),
            )
        elif name == "add_timetable_entry":
            return await client.add_timetable_entry(
                event_id=arguments["event_id"],
                entry_type=arguments["entry_type"],
                object_id=arguments["object_id"],
                start_date=arguments["start_date"],
                duration_minutes=arguments.get("duration_minutes"),
            )
        elif name == "delete_timetable_entry":
            return await client.delete_timetable_entry(
                event_id=arguments["event_id"],
                entry_id=arguments["entry_id"],
            )
        elif name == "create_event_with_agenda":
            return await client.create_event_with_agenda(
                title=arguments["title"],
                category_id=arguments["category_id"],
                event_type=arguments["event_type"],
                start_date=arguments["start_date"],
                end_date=arguments["end_date"],
                timezone=arguments.get("timezone"),
                description=arguments.get("description"),
                location=arguments.get("location"),
                room=arguments.get("room"),
                speakers=arguments.get("speakers"),
                agenda=arguments.get("agenda"),
            )
        else:
            return [
                types.TextContent(type="text", text=f"❌ Unknown tool: {name}")
            ]

    except Exception as e:
        return [
            types.TextContent(
                type="text",
                text=f"❌ Error calling {name}: {str(e)}\n\n"
                "Common issues:\n"
                "- Check your API token has the required scopes\n"
                "- Verify you have permissions for the requested operation\n"
                "- Ensure the Indico instance is accessible",
            )
        ]


async def main():
    """Main entry point"""
    # Initialize from environment variables if available
    global INDICO_BASE_URL, BEARER_TOKEN, api, client

    INDICO_BASE_URL = os.getenv("INDICO_BASE_URL", "")
    BEARER_TOKEN = os.getenv("BEARER_TOKEN", "")

    if INDICO_BASE_URL:
        # Initialize API client with Bearer token (if provided)
        api = IndicoAPI(
            INDICO_BASE_URL,
            bearer_token=BEARER_TOKEN if BEARER_TOKEN else None,
        )
        client = IndicoClient(api)

    # Run the server using stdin/stdout streams
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="indico-mcp-server",
                server_version="1.0.0",
                capabilities=app.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


if __name__ == "__main__":
    asyncio.run(main())
