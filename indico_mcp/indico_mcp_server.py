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
- create_event: Create a new event in Indico (requires permissions)
- book_room: Book a room for a specific time period
- get_reservations: Get room reservations
- search_categories: Search for event categories
- get_user_info: Get current user information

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
- Search rooms: search_rooms({"location": "CERN", "capacity": 50})
- Create event: create_event({"title": "My Meeting", "category_id": "123"})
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
            params = {"pretty": "yes"}
            
            if "limit" in arguments:
                params["limit"] = arguments["limit"]

            # Use the event search API endpoint
            result = await api.get(f"/export/event/search/{search_term}.json", params)

            events = result.get("results", [])
            count = result.get("count", 0)

            response = f"Found {count} events matching '{search_term}':\n\n"
            for event in events[:10]:  # Limit display to first 10
                event_id = event.get("id", "N/A")
                title = event.get("title", "No title")
                start_date = event.get("startDate", {}).get("date", "N/A") if isinstance(event.get("startDate"), dict) else event.get("startDate", "N/A")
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

            if arguments.get("include_contributions"):
                params["detail"] = "contributions"
            elif arguments.get("include_sessions"):
                params["detail"] = "sessions"

            result = await api.get(f"/export/event/{event_id}.json", params)

            event = result.get("results", [{}])[0] if result.get("results") else {}

            response = f"Event Details for ID {event_id}:\n\n"
            response += f"Title: {event.get('title', 'N/A')}\n"
            response += f"Type: {event.get('type', 'N/A')}\n"
            response += f"Category: {event.get('category', 'N/A')}\n"
            response += f"Start: {event.get('startDate', {}).get('date', 'N/A')} {event.get('startDate', {}).get('time', '')}\n"
            response += f"End: {event.get('endDate', {}).get('date', 'N/A')} {event.get('endDate', {}).get('time', '')}\n"
            response += f"Location: {event.get('location', 'N/A')}\n"
            response += f"Room: {event.get('room', 'N/A')}\n"
            response += f"Description: {event.get('description', 'N/A')}\n"
            response += f"URL: {event.get('url', 'N/A')}\n"

            if "contributions" in event:
                response += f"\nContributions ({len(event['contributions'])}):\n"
                for contrib in event["contributions"][:5]:
                    response += f"• {contrib.get('title', 'No title')}\n"

            if "sessions" in event:
                response += f"\nSessions ({len(event['sessions'])}):\n"
                for session in event["sessions"][:5]:
                    response += f"• {session.get('title', 'No title')}\n"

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
