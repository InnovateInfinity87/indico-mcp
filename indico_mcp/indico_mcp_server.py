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
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode, quote
import httpx
from datetime import datetime, timezone

from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
    LoggingLevel,
)
import mcp.server.stdio
import mcp.types as types

# Server configuration
app = Server("indico-mcp-server")

# Global configuration - these should be set via environment variables or config
INDICO_BASE_URL = ""  # Will be set during initialization
API_TOKEN = ""  # Will be set during initialization (Bearer token or API key)
API_SECRET = ""  # Will be set during initialization (API secret, if required)


class IndicoAPI:
    """Helper class for making authenticated requests to Indico API using Bearer tokens or token+secret"""

    def __init__(self, base_url: str, api_token: str, api_secret: str = None):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.api_secret = api_secret
        self.client = httpx.AsyncClient(timeout=30.0)

        # Set up default headers with appropriate authentication
        if api_secret:
            # For token+secret authentication, we'll handle this in individual requests
            self.headers = {
                "Content-Type": "application/json",
                "User-Agent": "Indico-MCP-Server/1.0",
            }
        else:
            # For Bearer token authentication
            self.headers = {
                "Authorization": f"Bearer {api_token}",
                "Content-Type": "application/json",
                "User-Agent": "Indico-MCP-Server/1.0",
            }

    async def get(
        self, path: str, params: Dict[str, Any] = None, only_public: bool = False
    ) -> Dict[str, Any]:
        """Make GET request to Indico API"""
        url_params = params.copy() if params else {}

        # Add only public flag if requested
        if only_public:
            url_params["onlypublic"] = "yes"

        # Add authentication parameters if using token+secret
        if self.api_secret:
            url_params["ak"] = self.api_token
            url_params["sk"] = self.api_secret

        # Build URL with parameters
        url = f"{self.base_url}{path}"
        if url_params:
            url += f"?{urlencode(url_params)}"

        try:
            response = await self.client.get(url, headers=self.headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            raise Exception(f"Indico API request failed: {e}")
        except json.JSONDecodeError as e:
            raise Exception(f"Failed to parse Indico API response: {e}")

    async def get_binary(
        self, path: str, params: Dict[str, Any] = None, only_public: bool = False
    ) -> httpx.Response:
        """Make GET request to Indico API for binary content"""
        url_params = params.copy() if params else {}

        # Add only public flag if requested
        if only_public:
            url_params["onlypublic"] = "yes"

        # Add authentication parameters if using token+secret
        if self.api_secret:
            url_params["ak"] = self.api_token
            url_params["sk"] = self.api_secret

        # Build URL with parameters
        url = f"{self.base_url}{path}"
        if url_params:
            url += f"?{urlencode(url_params)}"

        try:
            # For binary downloads, use appropriate headers
            headers = self.headers.copy()
            response = await self.client.get(url, headers=headers)
            response.raise_for_status()
            return response
        except httpx.HTTPError as e:
            raise Exception(f"Indico API binary request failed: {e}")

    async def post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Make POST request to Indico API"""
        url = f"{self.base_url}{path}"

        try:
            # Prepare authentication data
            post_data = data.copy()
            post_headers = {"User-Agent": "Indico-MCP-Server/1.0"}
            
            if self.api_secret:
                # For token+secret authentication - always use form data
                post_data["ak"] = self.api_token
                post_data["sk"] = self.api_secret
                response = await self.client.post(url, data=post_data, headers=post_headers)
            elif "roomBooking" in path:
                # For room booking API, use traditional API key authentication with form data
                post_data["ak"] = self.api_token
                response = await self.client.post(url, data=post_data, headers=post_headers)
            elif path.startswith("/api/"):
                # For other API endpoints, use Bearer token with form data
                post_headers["Authorization"] = f"Bearer {self.api_token}"
                response = await self.client.post(url, data=post_data, headers=post_headers)
            else:
                # For JSON endpoints with Bearer token
                post_headers.update(self.headers)
                response = await self.client.post(url, json=post_data, headers=post_headers)

            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            raise Exception(f"Indico API POST request failed: {e}")
        except json.JSONDecodeError as e:
            raise Exception(f"Failed to parse Indico API response: {e}")


# Global API instance
api: Optional[IndicoAPI] = None


@app.list_resources()
async def handle_list_resources() -> list[Resource]:
    """List available Indico resources"""
    return [
        Resource(
            uri="indico://help",
            name="Indico MCP Server Help",
            description="Documentation and usage examples for the Indico MCP server",
            mimeType="text/plain",
        ),
        Resource(
            uri="indico://config",
            name="Server Configuration",
            description="Current server configuration and status",
            mimeType="application/json",
        ),
    ]


@app.read_resource()
async def handle_read_resource(uri: str) -> str:
    """Read resource content"""
    if uri == "indico://help":
        return """Indico MCP Server Help

This server provides tools to interact with Indico event management system using modern Bearer token authentication.

Available Tools:
- search_events: Search for events in categories
- search_events_by_term: Search for events by keyword/term across all categories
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
- Search events by term: search_events_by_term({"search_term": "physics"})
- Search rooms: search_rooms({"location": "CERN", "room_ids": ["123"], "capacity": 50})
- Get event details: get_event_details({"event_id": "137346", "include_contributions": true})
- Get event contributions: get_event_contributions({"event_id": "137346", "limit": 10})
- Get contributions with subcontributions: get_event_contributions({"event_id": "137346", "include_subcontributions": true})
- Create event: create_event({"title": "My Meeting", "category_id": "123"})
- Get and download all event files: get_files({"event_id": "137346"})
- Get event files without downloading: get_files({"event_id": "137346", "download_files": false})
- Download single attachment: download_attachment({"download_url": "https://indico.cern.ch/event/123/contributions/456/attachments/789/012/file.pdf"})
"""
    elif uri == "indico://config":
        return json.dumps(
            {
                "base_url": INDICO_BASE_URL,
                "has_api_token": bool(API_TOKEN),
                "token_prefix": API_TOKEN[:8] + "..." if API_TOKEN else "None",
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
            description="Configure Indico server connection with API key/Bearer token or token+secret pair",
            inputSchema={
                "type": "object",
                "properties": {
                    "base_url": {
                        "type": "string",
                        "description": "Indico server URL (e.g., https://indico.cern.ch)",
                    },
                    "api_token": {
                        "type": "string",
                        "description": "Indico API key (40 chars), Bearer token (starts with 'indp_'), or token for token+secret authentication",
                    },
                    "api_secret": {
                        "type": "string",
                        "description": "Optional API secret for token+secret authentication. Leave empty for Bearer token or single API key.",
                    },
                },
                "required": ["base_url", "api_token"],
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
            description="Search for events by keyword/term across all categories",
            inputSchema={
                "type": "object",
                "properties": {
                    "search_term": {
                        "type": "string",
                        "description": "Search term to find events (e.g., 'physics', 'conference')",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of results (default: 50)",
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
                    "location": {"type": "string", "description": "Event location"},
                    "room": {"type": "string", "description": "Room name or ID"},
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
                    "room_id": {"type": "string", "description": "Room ID to book"},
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
                    "reason": {"type": "string", "description": "Reason for booking"},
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
                    "room_id": {"type": "string", "description": "Specific room ID"},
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
    ]


@app.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    """Handle tool calls"""
    global INDICO_BASE_URL, API_TOKEN, API_SECRET, api

    if name == "configure":
        INDICO_BASE_URL = arguments["base_url"]
        API_TOKEN = arguments["api_token"]
        API_SECRET = arguments.get("api_secret", "")

        # Validate token format based on authentication type
        if API_SECRET:
            # Token+secret authentication - no specific format validation needed
            auth_type = "token+secret"
        elif API_TOKEN.startswith("indp_"):
            auth_type = "Bearer token"
        elif len(API_TOKEN) == 40:
            auth_type = "API key"
        else:
            return [
                types.TextContent(
                    type="text",
                    text="⚠️ Warning: API token should either start with 'indp_' (Bearer token), "
                    "be a 40-character API key, or be accompanied by an API secret.",
                )
            ]

        # Initialize API client
        api = IndicoAPI(INDICO_BASE_URL, API_TOKEN, API_SECRET if API_SECRET else None)

        # Test the connection
        try:
            user_info = await api.get("/api/user/")
            user_name = f"{user_info.get('first_name', '')} {user_info.get('last_name', '')}".strip()
            auth_info = f"Authentication: {auth_type}\n"
            if API_SECRET:
                auth_info += f"Token: {API_TOKEN[:8]}...\nSecret: {API_SECRET[:4]}..."
            else:
                auth_info += f"Token: {API_TOKEN[:8]}..."
                
            return [
                types.TextContent(
                    type="text",
                    text=f"✅ Successfully configured Indico connection to {INDICO_BASE_URL}\n"
                    f"Authenticated as: {user_name or user_info.get('email', 'Unknown user')}\n"
                    f"{auth_info}\n"
                    f"User ID: {user_info.get('id', 'Unknown')}",
                )
            ]
        except Exception as e:
            auth_info = f"Authentication: {auth_type}\n"
            if API_SECRET:
                auth_info += f"Token: {API_TOKEN[:8]}...\nSecret: {API_SECRET[:4]}..."
            else:
                auth_info += f"Token: {API_TOKEN[:8]}..."
                
            return [
                types.TextContent(
                    type="text",
                    text=f"⚠️ Configured Indico connection to {INDICO_BASE_URL}\n"
                    f"{auth_info}\n"
                    f"Note: Could not verify user info ({e}). This might be normal if read:user scope is not granted.",
                )
            ]

    # Check if API is configured
    if not api:
        return [
            types.TextContent(
                type="text",
                text="❌ Please configure the Indico connection first using the 'configure' tool",
            )
        ]

    try:
        if name == "get_user_info":
            result = await api.get("/api/user/")

            response = "Current User Information:\n\n"
            response += (
                f"Name: {result.get('first_name', '')} {result.get('last_name', '')}\n"
            )
            response += f"Email: {result.get('email', 'N/A')}\n"
            response += f"User ID: {result.get('id', 'N/A')}\n"
            response += f"Admin: {'Yes' if result.get('admin', False) else 'No'}\n"

            return [types.TextContent(type="text", text=response)]

        elif name == "search_events":
            category_id = arguments["category_id"]
            params = {"pretty": "yes"}

            if "from_date" in arguments:
                params["from"] = arguments["from_date"]
            if "to_date" in arguments:
                params["to"] = arguments["to_date"]
            if "limit" in arguments:
                params["limit"] = arguments["limit"]

            only_public = arguments.get("only_public", False)

            result = await api.get(
                f"/export/categ/{category_id}.json", params, only_public
            )

            events = result.get("results", [])
            count = result.get("count", 0)

            response = f"Found {count} events in category {category_id}:\n\n"
            for event in events[:10]:  # Limit display to first 10
                event_id = event.get("id", "N/A")
                title = event.get("title", "No title")
                start_date = event.get("startDate", {}).get("date", "N/A")
                location = event.get("location", "No location")
                url = event.get("url", "")
                response += f"• {title} (ID: {event_id})\n"
                response += f"  Date: {start_date}, Location: {location}\n"
                if url:
                    response += f"  URL: {url}\n"
                response += "\n"

            if count > 10:
                response += f"... and {count - 10} more events\n"

            return [types.TextContent(type="text", text=response)]

        elif name == "search_events_by_term":
            search_term = arguments["search_term"]
            limit = arguments.get("limit", 50)
            
            # Use the proper Indico event search API endpoint: /export/event/search/TERM.json
            params = {"pretty": "yes"}
            if limit:
                params["limit"] = limit
            
            try:
                # URL-encode the search term to handle special characters
                encoded_term = quote(search_term)
                result = await api.get(f"/export/event/search/{encoded_term}.json", params)
                
                events = result.get("results", [])
                count = result.get("count", len(events))
                
                response = f"Found {count} events matching '{search_term}':\n\n"
                
                if count == 0:
                    response += "No events found. Try:\n"
                    response += "- Using more general search terms\n"
                    response += "- Searching in specific categories with search_events\n"
                    response += "- Checking if the term exists in event titles or descriptions\n"
                    return [types.TextContent(type="text", text=response)]
                
                # Display events (limit to first 10 for readability)
                display_events = events[:10]
                for event in display_events:
                    event_id = event.get("id", "N/A")
                    title = event.get("title", "No title")
                    start_date = event.get("startDate", {})
                    location = event.get("location", "No location")
                    url = event.get("url", "")
                    
                    # Handle different date formats
                    if isinstance(start_date, dict):
                        date_str = f"{start_date.get('date', 'N/A')} {start_date.get('time', '')}".strip()
                    else:
                        date_str = str(start_date) if start_date else 'N/A'
                    
                    response += f"• {title} (ID: {event_id})\n"
                    response += f"  Date: {date_str}, Location: {location}\n"
                    if url:
                        response += f"  URL: {url}\n"
                    response += "\n"

                if count > 10:
                    response += f"... and {count - 10} more events\n"

                return [types.TextContent(type="text", text=response)]
                
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"❌ Error searching events: {str(e)}\n\n"
                    "Possible issues:\n"
                    "- Search API endpoint may not be available on this Indico instance\n"
                    "- Insufficient permissions to search events\n"
                    "- Search term may contain invalid characters\n"
                    "- Try searching within specific categories using search_events\n"
                    "- Consider using get_event_details if you know the event ID"
                )]

        elif name == "search_rooms":
            location = arguments["location"]
            room_ids = arguments["room_ids"]

            # Build room IDs string - API supports dash-separated list
            room_ids_str = "-".join(str(rid) for rid in room_ids)

            # Get room information using correct API format: /export/room/LOCATION/ID.TYPE
            result = await api.get(f"/export/room/{location}/{room_ids_str}.json", {"pretty": "yes"})

            rooms = result.get("results", [])

            # Filter rooms based on criteria
            filtered_rooms = []
            for room in rooms:
                # Filter by capacity if specified
                if "capacity" in arguments:
                    room_capacity = room.get("capacity", 0)
                    if (
                        isinstance(room_capacity, (int, float))
                        and room_capacity < arguments["capacity"]
                    ):
                        continue

                # Filter by equipment if specified
                if "equipment" in arguments:
                    room_equipment = [eq.lower() for eq in room.get("equipment", [])]
                    required_equipment = [eq.lower() for eq in arguments["equipment"]]
                    if not all(req in room_equipment for req in required_equipment):
                        continue

                filtered_rooms.append(room)

            response = f"Found {len(filtered_rooms)} rooms in {location} (from {len(room_ids)} requested):\n\n"
            for room in filtered_rooms[:10]:  # Limit display
                name = room.get("name", "Unknown")
                building = room.get("building", "N/A")
                floor = room.get("floor", "N/A")
                room_nr = room.get("roomNr", "N/A")
                capacity = room.get("capacity", "Unknown")
                equipment = ", ".join(room.get("equipment", []))
                room_id = room.get("id", "N/A")

                response += f"• {name} (ID: {room_id})\n"
                response += f"  Location: {building}-{floor}-{room_nr}\n"
                response += f"  Capacity: {capacity}\n"
                response += f"  Equipment: {equipment}\n\n"

            if len(filtered_rooms) > 10:
                response += f"... and {len(filtered_rooms) - 10} more rooms\n"

            return [types.TextContent(type="text", text=response)]

        elif name == "get_event_details":
            event_id = arguments["event_id"]
            params = {"pretty": "yes"}

            # Set detail level based on what user requested
            if arguments.get("include_contributions"):
                params["detail"] = "contributions"
            elif arguments.get("include_sessions"):
                params["detail"] = "sessions"
            # Default to basic event details if nothing specified

            result = await api.get(f"/export/event/{event_id}.json", params)

            event = result.get("results", [{}])[0] if result.get("results") else {}
            
            if not event:
                return [types.TextContent(
                    type="text",
                    text=f"❌ Event {event_id} not found or not accessible\n\n"
                    "Possible issues:\n"
                    "- Invalid event ID\n"
                    "- Event is private and you don't have access\n"
                    "- Event may be in a restricted category"
                )]

            response = f"Event Details for ID {event_id}:\n\n"
            response += f"Title: {event.get('title', 'N/A')}\n"
            response += f"Type: {event.get('type', 'N/A')}\n"
            response += f"Category: {event.get('category', 'N/A')}\n"
            
            # Handle both dict and string date formats
            start_date = event.get('startDate', {})
            if isinstance(start_date, dict):
                start_str = f"{start_date.get('date', 'N/A')} {start_date.get('time', '')}".strip()
            else:
                start_str = str(start_date) if start_date else 'N/A'
            
            end_date = event.get('endDate', {})
            if isinstance(end_date, dict):
                end_str = f"{end_date.get('date', 'N/A')} {end_date.get('time', '')}".strip()
            else:
                end_str = str(end_date) if end_date else 'N/A'
            
            response += f"Start: {start_str}\n"
            response += f"End: {end_str}\n"
            response += f"Location: {event.get('location', 'N/A')}\n"
            response += f"Room: {event.get('room', 'N/A')}\n"
            response += f"Timezone: {event.get('timezone', 'N/A')}\n"
            
            description = event.get('description', '')
            if description:
                # Truncate very long descriptions
                desc_preview = description[:300] + "..." if len(description) > 300 else description
                response += f"Description: {desc_preview}\n"
            else:
                response += "Description: N/A\n"
                
            response += f"URL: {event.get('url', 'N/A')}\n"
            
            # Add material information if available
            if "material" in event and event["material"]:
                response += f"\n📁 Materials ({len(event['material'])}):\n"
                for material in event["material"][:3]:  # Show first 3
                    mat_title = material.get('title', 'Unknown')
                    mat_id = material.get('id', 'N/A')
                    resource_count = len(material.get('resources', []))
                    response += f"• {mat_title} (ID: {mat_id}) - {resource_count} files\n"
                if len(event["material"]) > 3:
                    response += f"... and {len(event['material']) - 3} more materials\n"

            # Enhanced contributions display
            if "contributions" in event and event["contributions"]:
                contribs = event["contributions"]
                response += f"\n📊 Contributions ({len(contribs)}):\n"
                for i, contrib in enumerate(contribs[:5], 1):  # Show first 5
                    title = contrib.get('title', 'No title')
                    contrib_id = contrib.get('id', 'N/A')
                    speakers = contrib.get('speakers', [])
                    duration = contrib.get('duration', '')
                    
                    response += f"{i}. {title} (ID: {contrib_id})\n"
                    
                    if speakers:
                        speaker_names = []
                        for speaker in speakers[:2]:  # Limit to first 2 speakers
                            if isinstance(speaker, dict):
                                name_parts = []
                                if speaker.get('first_name'):
                                    name_parts.append(speaker['first_name'])
                                if speaker.get('last_name'):
                                    name_parts.append(speaker['last_name'])
                                if name_parts:
                                    speaker_names.append(' '.join(name_parts))
                        if speaker_names:
                            response += f"   Speakers: {', '.join(speaker_names)}"
                            if len(speakers) > 2:
                                response += f" (+{len(speakers) - 2} more)"
                            response += "\n"
                    
                    if duration:
                        response += f"   Duration: {duration}\n"
                    
                    response += "\n"
                    
                if len(contribs) > 5:
                    response += f"... and {len(contribs) - 5} more contributions\n"
                response += "\nUse get_event_contributions for detailed contribution information.\n"

            # Enhanced sessions display
            if "sessions" in event and event["sessions"]:
                sessions = event["sessions"]
                response += f"\n📋 Sessions ({len(sessions)}):\n"
                for i, session in enumerate(sessions[:5], 1):  # Show first 5
                    title = session.get('title', 'No title')
                    session_id = session.get('id', 'N/A')
                    session_contribs = session.get('contributions', [])
                    
                    response += f"{i}. {title} (ID: {session_id})\n"
                    if session_contribs:
                        response += f"   Contains {len(session_contribs)} contributions\n"
                    response += "\n"
                    
                if len(sessions) > 5:
                    response += f"... and {len(sessions) - 5} more sessions\n"

            return [types.TextContent(type="text", text=response)]

        elif name == "create_event":
            return [
                types.TextContent(
                    type="text",
                    text="⚠️ Event creation via API requires specific endpoints and permissions that may vary by Indico version.\n"
                    "This feature typically requires 'write:legacy_api' or 'full:everything' scope.\n"
                    "For reliable event creation, please use the Indico web interface.\n\n"
                    "If you need automated event creation, please:\n"
                    "1. Check your token has write permissions\n"
                    "2. Consult your Indico administrator\n"
                    "3. Use the web interface for complex events",
                )
            ]

        elif name == "book_room":
            room_id = arguments["room_id"]
            location = arguments["location"]
            start_dt = arguments["start_datetime"]
            end_dt = arguments["end_datetime"]
            reason = arguments["reason"]
            username = arguments.get("username", "")

            # Convert ISO datetime to the format expected by Indico API
            # The API expects format: YYYY-MM-DDTHH:MM (like 2012-12-30T21:30)
            try:
                start_parsed = datetime.fromisoformat(start_dt.replace("Z", "+00:00"))
                end_parsed = datetime.fromisoformat(end_dt.replace("Z", "+00:00"))

                # Format according to the API documentation example
                start_formatted = start_parsed.strftime("%Y-%m-%dT%H:%M")
                end_formatted = end_parsed.strftime("%Y-%m-%dT%H:%M")
            except ValueError as e:
                return [
                    types.TextContent(
                        type="text",
                        text=f"❌ Invalid datetime format: {e}\nPlease use ISO format like '2024-12-25T14:30:00'",
                    )
                ]

            # Prepare the form data according to the API documentation
            # Required parameters: location, roomid, from, to, reason, username
            data = {
                "location": location,
                "roomid": room_id,
                "from": start_formatted,
                "to": end_formatted,
                "reason": reason,
                "username": username
                if username
                else "api-user",  # username is required
            }

            try:
                # Make POST request to room booking endpoint
                result = await api.post("/api/roomBooking/bookRoom.json", data)

                # Check for successful booking
                if "results" in result and "reservationID" in result["results"]:
                    reservation_id = result["results"]["reservationID"]
                    return [
                        types.TextContent(
                            type="text",
                            text=f"✅ Room booked successfully!\n"
                            f"Reservation ID: {reservation_id}\n"
                            f"Room: {room_id} at {location}\n"
                            f"Time: {start_formatted} - {end_formatted}\n"
                            f"Reason: {reason}",
                        )
                    ]
                else:
                    # Handle API errors
                    error_msg = "Unknown error"
                    if isinstance(result, dict):
                        error_msg = result.get("message", str(result))

                    return [
                        types.TextContent(
                            type="text",
                            text=f"❌ Booking failed: {error_msg}\n\n"
                            "Common issues:\n"
                            "- Room is already booked for that time\n"
                            "- You don't have permission to book this room\n"
                            "- Invalid room ID or location\n"
                            "- Booking conflicts with blocked periods",
                        )
                    ]
            except Exception as e:
                error_message = str(e)

                # Provide more specific error messages based on common issues
                if "401" in error_message or "403" in error_message:
                    return [
                        types.TextContent(
                            type="text",
                            text=f"❌ Authentication/Permission error: {e}\n\n"
                            "Required:\n"
                            "- Traditional API key (40 characters) - Bearer tokens don't work for room booking\n"
                            "- Room booking permissions in Indico\n"
                            "- Valid username parameter\n"
                            "- Ensure you're using HTTP API key, not Bearer token",
                        )
                    ]
                elif "400" in error_message:
                    return [
                        types.TextContent(
                            type="text",
                            text=f"❌ Bad request: {e}\n\n"
                            "Check:\n"
                            "- Room ID and location are correct\n"
                            "- DateTime format is valid\n"
                            "- No booking conflicts exist\n"
                            "- All required parameters are provided",
                        )
                    ]
                else:
                    return [
                        types.TextContent(
                            type="text",
                            text=f"❌ Booking failed: {e}\n\n"
                            "Note: Room booking requires appropriate permissions and valid parameters.",
                        )
                    ]

        elif name == "get_reservations":
            location = arguments["location"]
            params = {"pretty": "yes", "detail": "reservations"}

            if "from_date" in arguments:
                params["from"] = arguments["from_date"]
            if "to_date" in arguments:
                params["to"] = arguments["to_date"]
            if "booked_for" in arguments:
                params["bookedfor"] = arguments["booked_for"]

            if "room_id" in arguments:
                # Get reservations for specific room
                room_id = arguments["room_id"]
                result = await api.get(
                    f"/export/room/{location}/{room_id}.json", params
                )
                reservations = []
                for room in result.get("results", []):
                    reservations.extend(room.get("reservations", []))
            else:
                # Get all reservations for location
                result = await api.get(f"/export/reservation/{location}.json", params)
                reservations = result.get("results", [])

            response = f"Found {len(reservations)} reservations in {location}:\n\n"
            for reservation in reservations[:10]:  # Limit display
                reason = reservation.get("reason", "No reason")
                booked_for = reservation.get("bookedForName", "Unknown")
                start_dt = reservation.get("startDT", {})
                end_dt = reservation.get("endDT", {})
                room_info = reservation.get("room", {})

                response += f"• {reason}\n"
                response += f"  Booked by: {booked_for}\n"
                response += f"  Room: {room_info.get('fullName', 'Unknown room')}\n"
                response += f"  Start: {start_dt.get('date', 'N/A')} {start_dt.get('time', '')}\n"
                response += (
                    f"  End: {end_dt.get('date', 'N/A')} {end_dt.get('time', '')}\n\n"
                )

            if len(reservations) > 10:
                response += f"... and {len(reservations) - 10} more reservations\n"

            return [types.TextContent(type="text", text=response)]

        elif name == "search_categories":
            category_id = arguments.get("category_id", "0")  # 0 is typically root
            params = {"pretty": "yes"}

            if "limit" in arguments:
                params["limit"] = arguments["limit"]

            result = await api.get(f"/export/categ/{category_id}.json", params)

            # This returns events in the category
            items = result.get("results", [])

            response = f"Category {category_id} contents:\n\n"
            response += f"Found {len(items)} items\n\n"

            for item in items[:10]:
                title = item.get("title", "No title")
                item_type = item.get("type", "event")
                item_id = item.get("id", "N/A")
                response += f"• {title} (ID: {item_id}, Type: {item_type})\n"

            if len(items) > 10:
                response += f"... and {len(items) - 10} more items\n"

            response += "\nNote: This endpoint returns events within the category. "
            response += "For subcategory browsing, use the web interface."

            return [types.TextContent(type="text", text=response)]

        elif name == "get_event_contributions":
            event_id = arguments["event_id"]
            include_subcontributions = arguments.get("include_subcontributions", False)
            limit = arguments.get("limit")
            
            params = {"pretty": "yes"}
            
            # Set detail level based on subcontributions preference
            # According to API docs: contributions, subcontributions, or sessions
            if include_subcontributions:
                params["detail"] = "subcontributions"
            else:
                params["detail"] = "contributions"
            
            try:
                result = await api.get(f"/export/event/{event_id}.json", params)
                
                event = result.get("results", [{}])[0] if result.get("results") else {}
                contributions = event.get("contributions", [])
                
                if not contributions:
                    return [types.TextContent(
                        type="text", 
                        text=f"No contributions found for event {event_id} ({event.get('title', 'Unknown Event')})"
                    )]
                
                # Apply limit if specified
                display_contributions = contributions[:limit] if limit else contributions
                
                response = f"Contributions for event {event_id} ({event.get('title', 'Unknown Event')}):\n"
                response += f"Found {len(contributions)} contributions total\n\n"
                
                for i, contrib in enumerate(display_contributions, 1):
                    contrib_id = contrib.get("id", "N/A")
                    title = contrib.get("title", "No title")
                    description = contrib.get("description", "")
                    speakers = contrib.get("speakers", [])
                    start_date = contrib.get("startDate", {})
                    duration = contrib.get("duration", "")
                    track = contrib.get("track", "")
                    session = contrib.get("session", "")
                    
                    response += f"{i}. {title} (ID: {contrib_id})\n"
                    
                    if speakers:
                        speaker_names = []
                        for speaker in speakers:
                            if isinstance(speaker, dict):
                                name_parts = []
                                if speaker.get("first_name"):
                                    name_parts.append(speaker["first_name"])
                                if speaker.get("last_name"):
                                    name_parts.append(speaker["last_name"])
                                if name_parts:
                                    speaker_names.append(" ".join(name_parts))
                                elif speaker.get("name"):
                                    speaker_names.append(speaker["name"])
                            elif isinstance(speaker, str):
                                speaker_names.append(speaker)
                        
                        if speaker_names:
                            response += f"   Speakers: {', '.join(speaker_names)}\n"
                    
                    if start_date and isinstance(start_date, dict):
                        date_str = start_date.get("date", "")
                        time_str = start_date.get("time", "")
                        if date_str:
                            response += f"   Start: {date_str}"
                            if time_str:
                                response += f" at {time_str}"
                            response += "\n"
                    
                    if duration:
                        response += f"   Duration: {duration}\n"
                    
                    if track:
                        response += f"   Track: {track}\n"
                    
                    if session:
                        response += f"   Session: {session}\n"
                    
                    if description:
                        # Truncate long descriptions
                        desc_preview = description[:200] + "..." if len(description) > 200 else description
                        response += f"   Description: {desc_preview}\n"
                    
                    # Include subcontributions if requested and available
                    if include_subcontributions and "subContributions" in contrib:
                        subcontribs = contrib["subContributions"]
                        if subcontribs:
                            response += f"   Subcontributions ({len(subcontribs)}):\n"
                            for j, subcontrib in enumerate(subcontribs[:3], 1):  # Limit to first 3
                                sub_title = subcontrib.get("title", "No title")
                                sub_speakers = subcontrib.get("speakers", [])
                                response += f"     {j}. {sub_title}\n"
                                if sub_speakers:
                                    sub_speaker_names = [
                                        f"{s.get('first_name', '')} {s.get('last_name', '')}".strip() 
                                        for s in sub_speakers if isinstance(s, dict)
                                    ]
                                    if sub_speaker_names:
                                        response += f"        Speakers: {', '.join(sub_speaker_names)}\n"
                            if len(subcontribs) > 3:
                                response += f"     ... and {len(subcontribs) - 3} more subcontributions\n"
                    
                    response += "\n"
                
                if limit and len(contributions) > limit:
                    response += f"... and {len(contributions) - limit} more contributions\n"
                    response += f"Use limit parameter to see more contributions.\n"
                
                return [types.TextContent(type="text", text=response)]
                
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"❌ Error retrieving contributions: {str(e)}\n\n"
                    "Possible issues:\n"
                    "- Invalid event ID\n"
                    "- No access to the event\n"
                    "- Event may be private or restricted\n"
                    "- Event may not have any contributions"
                )]

        elif name == "get_files":
            event_id = arguments["event_id"]
            download_files = arguments.get("download_files", True)  # Default to downloading files
            
            try:
                # Get event details with full detail level to ensure we get all materials
                # Using "subcontributions" as the detail level to get the most comprehensive data
                params = {"pretty": "yes", "detail": "subcontributions"}
                result = await api.get(f"/export/event/{event_id}.json", params)
                
                event = result.get("results", [{}])[0] if result.get("results") else {}
                
                if not event:
                    return [types.TextContent(
                        type="text",
                        text=f"❌ Event {event_id} not found or not accessible\n\n"
                        "API response: " + str(result)[:200] + "..."
                    )]
                
                response = f"📋 Event {event_id}: {event.get('title', 'Unknown Event')}\n"
                response += "=" * 60 + "\n\n"
                
                file_count = 0
                download_count = 0
                all_files = []
                download_results = []
                
                # Helper function to download a file
                async def download_file(download_url, filename, location_info):
                    try:
                        # Extract the path from the full URL
                        if not download_url.startswith(api.base_url):
                            return f"❌ {filename}: Invalid URL (not from same instance)"
                        
                        path = download_url.replace(api.base_url, "")
                        response_obj = await api.get_binary(path)
                        
                        # Get file info
                        content_type = response_obj.headers.get("content-type", "application/octet-stream")
                        content_length = response_obj.headers.get("content-length", "unknown")
                        
                        return f"✅ {filename}: Downloaded ({content_length} bytes, {content_type}) from {location_info}"
                    except Exception as e:
                        return f"❌ {filename}: Download failed - {str(e)}"

                # Check contributions for materials (using the folders/attachments structure from your JSON)
                if "contributions" in event and event["contributions"]:
                    response += "📁 Processing Contribution Files:\n\n"
                    
                    for contrib in event["contributions"]:
                        contrib_title = contrib.get("title", "Unknown Contribution")
                        contrib_id = contrib.get("id", "N/A")
                        
                        # Check for folders (new structure from your JSON example)
                        if "folders" in contrib and contrib["folders"]:
                            response += f"📂 {contrib_title} (Contribution ID: {contrib_id})\n"
                            
                            for folder in contrib["folders"]:
                                folder_title = folder.get("title") or "Default Folder"
                                folder_id = folder.get("id", "N/A")
                                is_protected = folder.get("is_protected", False)
                                
                                if folder_title != "Default Folder":
                                    response += f"  📁 Folder: {folder_title} (ID: {folder_id})\n"
                                
                                # Check for attachments within folder
                                attachments = folder.get("attachments", [])
                                if attachments:
                                    for attachment in attachments:
                                        file_count += 1
                                        filename = attachment.get("filename", attachment.get("title", "Unknown"))
                                        attachment_id = attachment.get("id", "N/A")
                                        download_url = attachment.get("download_url", "")
                                        content_type = attachment.get("content_type", "Unknown")
                                        size = attachment.get("size", 0)
                                        is_file_protected = attachment.get("is_protected", False)
                                        
                                        file_info = {
                                            "name": filename,
                                            "id": attachment_id,
                                            "download_url": download_url,
                                            "content_type": content_type,
                                            "size": size,
                                            "contribution_id": contrib_id,
                                            "folder_id": folder_id,
                                            "location": "contribution",
                                            "is_protected": is_file_protected
                                        }
                                        all_files.append(file_info)
                                        
                                        protection_status = " 🔒" if is_file_protected else ""
                                        response += f"    📎 {filename} (ID: {attachment_id}){protection_status}\n"
                                        response += f"       Size: {size} bytes, Type: {content_type}\n"
                                        response += f"       URL: {download_url}\n"
                                        
                                        # Download the file if requested
                                        if download_files and download_url:
                                            download_count += 1
                                            location_info = f"contribution '{contrib_title}'"
                                            download_result = await download_file(download_url, filename, location_info)
                                            download_results.append(download_result)
                                            response += f"       {download_result}\n"
                                        
                                        response += "\n"
                                else:
                                    response += f"  📁 {folder_title}: No attachments found\n\n"
                            response += "\n"
                        
                        # Also check for legacy "material" structure for backward compatibility
                        elif "material" in contrib and contrib["material"]:
                            response += f"📂 {contrib_title} (Contribution ID: {contrib_id}) - Legacy Materials\n"
                            
                            for material in contrib["material"]:
                                material_title = material.get("title", "Unknown Material")
                                material_id = material.get("id", "N/A")
                                
                                resources = material.get("resources", [])
                                if resources:
                                    for resource in resources:
                                        file_count += 1
                                        name = resource.get("name", "Unknown")
                                        resource_id = resource.get("id", "N/A")
                                        url = resource.get("download_url", resource.get("url", ""))
                                        
                                        file_info = {
                                            "name": name,
                                            "id": resource_id,
                                            "url": url,
                                            "material_id": material_id,
                                            "contribution_id": contrib_id,
                                            "location": "contribution"
                                        }
                                        all_files.append(file_info)
                                        
                                        response += f"    📎 {name} (ID: {resource_id})\n"
                                        response += f"       URL: {url}\n"
                                        
                                        # Download the file if requested
                                        if download_files and url:
                                            download_count += 1
                                            location_info = f"contribution '{contrib_title}'"
                                            download_result = await download_file(url, name, location_info)
                                            download_results.append(download_result)
                                            response += f"       {download_result}\n"
                                        
                                        response += "\n"
                            response += "\n"
                
                # Check event-level materials
                if "material" in event and event["material"]:
                    response += "📁 Event-Level Materials:\n\n"
                    for material in event["material"]:
                        material_title = material.get("title", "Unknown Material")
                        material_id = material.get("id", "N/A")
                        
                        resources = material.get("resources", [])
                        if resources:
                            for resource in resources:
                                file_count += 1
                                name = resource.get("name", "Unknown")
                                resource_id = resource.get("id", "N/A")
                                url = resource.get("download_url", resource.get("url", ""))
                                
                                file_info = {
                                    "name": name,
                                    "id": resource_id,
                                    "url": url,
                                    "material_id": material_id,
                                    "location": "event"
                                }
                                all_files.append(file_info)
                                
                                response += f"  📎 {name} (ID: {resource_id})\n"
                                response += f"     URL: {url}\n"
                                
                                # Download the file if requested
                                if download_files and url:
                                    download_count += 1
                                    location_info = "event materials"
                                    download_result = await download_file(url, name, location_info)
                                    download_results.append(download_result)
                                    response += f"     {download_result}\n"
                                
                                response += "\n"
                    response += "\n"
                
                # Final summary
                response += "=" * 60 + "\n"
                response += f"📊 SUMMARY\n\n"
                
                if file_count == 0:
                    response += "❌ No files found in this event.\n\n"
                    response += "ℹ️ This could mean:\n"
                    response += "- The event has no attached materials\n"
                    response += "- Materials may be private/restricted\n"
                    response += "- Files may be in a different location or format\n"
                else:
                    response += f"📁 Total files found: {file_count}\n"
                    
                    if download_files:
                        response += f"⬇️ Download attempts: {download_count}\n"
                        
                        # Count successful downloads
                        successful_downloads = len([r for r in download_results if r.startswith("✅")])
                        failed_downloads = len([r for r in download_results if r.startswith("❌")])
                        
                        response += f"✅ Successful downloads: {successful_downloads}\n"
                        response += f"❌ Failed downloads: {failed_downloads}\n\n"
                        
                        if failed_downloads > 0:
                            response += "❌ Failed Downloads:\n"
                            for result in download_results:
                                if result.startswith("❌"):
                                    response += f"   {result}\n"
                            response += "\n"
                    else:
                        response += "⏭️ File downloads skipped (download_files=false)\n\n"
                    
                    # Breakdown by location
                    event_files = len([f for f in all_files if f['location'] == 'event'])
                    contrib_files = len([f for f in all_files if f['location'] == 'contribution'])
                    
                    response += "📂 File distribution:\n"
                    response += f"  • Event-level: {event_files} files\n"
                    response += f"  • Contribution-level: {contrib_files} files\n"

                return [types.TextContent(type="text", text=response)]

            except Exception as e:
                return [
                    types.TextContent(
                        type="text",
                        text=f"❌ Error retrieving and downloading files: {str(e)}\n\n"
                        "Possible issues:\n"
                        "- Invalid event ID\n"
                        "- No access to the event or files\n"
                        "- Event may be private or restricted\n"
                        "- Network connectivity issues\n"
                        "- Authentication problems",
                    )
                ]

        elif name == "download_attachment":
            download_url = arguments["download_url"]
            filename = arguments.get("filename")
            
            try:
                # Parse the download URL to extract the path for the API call
                # The download_url looks like: https://indico.cern.ch/event/1511299/contributions/6360486/attachments/3011135/5309019/MLCF_KFA71.pdf
                # We need to extract the path after the base URL
                if not download_url.startswith(api.base_url):
                    return [types.TextContent(
                        type="text",
                        text=f"❌ Download URL must be from the same Indico instance: {api.base_url}\n"
                        f"Provided URL: {download_url}"
                    )]
                
                # Extract the path from the full URL
                path = download_url.replace(api.base_url, "")
                
                # Download the file using the binary request method
                response = await api.get_binary(path)
                
                # Get the filename from the Content-Disposition header or URL
                if not filename:
                    # Try to get filename from Content-Disposition header
                    content_disposition = response.headers.get("content-disposition", "")
                    if "filename=" in content_disposition:
                        filename = content_disposition.split("filename=")[-1].strip('"')
                    else:
                        # Extract filename from URL
                        filename = download_url.split("/")[-1]
                
                # Get file info
                content_type = response.headers.get("content-type", "application/octet-stream")
                content_length = response.headers.get("content-length", "unknown")
                
                # Return file metadata and first few bytes as preview
                file_preview = response.content[:100] if len(response.content) > 100 else response.content
                
                response_text = f"✅ Successfully downloaded attachment:\n\n"
                response_text += f"Filename: {filename}\n"
                response_text += f"Content Type: {content_type}\n"
                response_text += f"Size: {content_length} bytes\n"
                response_text += f"Download URL: {download_url}\n\n"
                response_text += f"File preview (first 100 bytes):\n{file_preview}\n\n"
                response_text += f"💾 File content available in response for further processing."
                
                return [types.TextContent(type="text", text=response_text)]
                
            except Exception as e:
                return [types.TextContent(
                    type="text",
                    text=f"❌ Error downloading attachment: {str(e)}\n\n"
                    "Possible issues:\n"
                    "- Invalid or inaccessible download URL\n"
                    "- Insufficient permissions to access the file\n"
                    "- File may be protected or restricted\n"
                    "- Network connectivity issues\n"
                    f"- URL: {download_url}"
                )]

        else:
            return [types.TextContent(type="text", text=f"❌ Unknown tool: {name}")]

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
    global INDICO_BASE_URL, API_TOKEN, API_SECRET, api

    INDICO_BASE_URL = os.getenv("INDICO_BASE_URL", "")
    API_TOKEN = os.getenv("INDICO_API_TOKEN", "")
    API_SECRET = os.getenv("INDICO_API_SECRET", "")

    if INDICO_BASE_URL and API_TOKEN:
        api = IndicoAPI(INDICO_BASE_URL, API_TOKEN, API_SECRET if API_SECRET else None)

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
