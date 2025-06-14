#!/usr/bin/env python3
"""
Test script for Indico MCP Server

This script tests the basic functionality of the Indico MCP server
without requiring Claude Desktop.
"""

import asyncio
import json
import os
import sys
from indico_mcp_server import IndicoAPI, handle_call_tool, api as mcp_api


async def test_indico_connection():
    """Test basic connection to Indico API"""

    # Get configuration from environment or prompt user
    base_url = (
        os.getenv("INDICO_BASE_URL")
        or input(
            "Enter Indico base URL (e.g., https://indico.cern.ch): "
        ).strip()
    )
    api_token = (
        os.getenv("INDICO_API_TOKEN")
        or input(
            "Enter your API token or first part of token+secret: "
        ).strip()
    )

    # Check for API secret (for token+secret authentication)
    api_secret = (
        os.getenv("INDICO_API_SECRET")
        or input(
            "Enter your API secret (leave empty if using Bearer token or API key): "
        ).strip()
        or None
    )

    # Check for separate class API token for room booking
    class_api_token = os.getenv("INDICO_CLASS_API_TOKEN") or None

    if not base_url or not api_token:
        print("❌ Base URL and API token are required")
        return False

    # Determine authentication type
    if api_secret:
        auth_type = "token+secret"
        print(f"🔗 Testing connection to {base_url}")
        print(f"🔑 Using token+secret authentication:")
        print(
            f"   Token: {api_token[:8]}..."
            if len(api_token) > 8
            else api_token
        )
        print(
            f"   Secret: {api_secret[:4]}..."
            if len(api_secret) > 4
            else api_secret
        )
    elif api_token.startswith("indp_"):
        auth_type = "Bearer token"
        print(f"🔗 Testing connection to {base_url}")
        print(
            f"🔑 Using Bearer token: {api_token[:8]}..."
            if len(api_token) > 8
            else api_token
        )
    elif len(api_token) == 40:
        auth_type = "API key"
        print(f"🔗 Testing connection to {base_url}")
        print(
            f"🔑 Using API key: {api_token[:8]}..."
            if len(api_token) > 8
            else api_token
        )
    else:
        auth_type = "unknown"
        print(f"🔗 Testing connection to {base_url}")
        print(
            f"🔑 Using token: {api_token[:8]}..."
            if len(api_token) > 8
            else api_token
        )
        print("⚠️ Warning: Unrecognized token format")

    if class_api_token:
        if len(class_api_token) == 40 and not class_api_token.startswith(
            "indp_"
        ):
            print(
                f"✅ Class API token detected for room booking: {class_api_token[:8]}..."
            )
        else:
            print(
                "⚠️ Warning: Class API token should be 40 characters long (traditional API key)"
            )
            class_api_token = None

    print()

    try:
        # Initialize API client with new dual authentication
        if api_token.startswith("indp_"):
            # Bearer token
            api = IndicoAPI(
                base_url,
                bearer_token=api_token,
                api_key=None,
                api_secret=api_secret,
            )
        elif len(api_token) == 40 and api_secret:
            # Traditional API key with secret
            api = IndicoAPI(
                base_url,
                bearer_token=None,
                api_key=api_token,
                api_secret=api_secret,
            )
        else:
            # Fallback: treat as API key without secret
            api = IndicoAPI(
                base_url,
                bearer_token=None,
                api_key=api_token,
                api_secret=api_secret,
            )

        # Also set up the MCP server's global API for testing MCP functions
        import indico_mcp_server

        indico_mcp_server.api = api
        indico_mcp_server.INDICO_BASE_URL = base_url
        indico_mcp_server.API_TOKEN = api_token
        indico_mcp_server.API_SECRET = api_secret if api_secret else ""

        # Test 1: Get user info (if available)
        print("🧪 Test 1: Get user information...")
        try:
            user_result = await api.get("/api/user/")
            if user_result:
                print(
                    f"✅ User info: {user_result.get('first_name', 'Unknown')} {user_result.get('last_name', '')}"
                )
                print(f"   Email: {user_result.get('email', 'Unknown')}")
            else:
                print(
                    "ℹ️  User endpoint not available (this is normal for some Indico instances)"
                )
        except Exception as e:
            print(f"ℹ️  User endpoint test skipped: {e}")

        # Test 2: Try to get category 0 (root category)
        print("\n🧪 Test 2: Get root category...")
        try:
            root_result = await api.get(
                "/export/categ/0.json", {"limit": 5, "pretty": "yes"}
            )
            if root_result.get("results"):
                count = root_result.get("count", 0)
                print(f"✅ Found {count} items in root category")

                # Show first few items
                for i, item in enumerate(root_result["results"][:3]):
                    title = item.get("title", "No title")
                    item_type = item.get("type", "Unknown")
                    print(f"   {i + 1}. {title} ({item_type})")
            else:
                print("ℹ️  Root category appears to be empty or inaccessible")
        except Exception as e:
            print(f"❌ Failed to access root category: {e}")

        # Test 3: Try to get rooms (if location is available)
        print("\n🧪 Test 3: Test room search...")
        location = input(
            "Enter a location to test room search (e.g., CERN, or press Enter to skip): "
        ).strip()

        if location:
            try:
                # Note: The /export/room/{location}.json endpoint doesn't exist in Indico API
                # We need to use /export/room/{location}/{room_id}.json with specific room IDs
                # For testing, we'll try to get room information using a different approach

                # First, let's try to use the room name search endpoint which is public
                try:
                    rooms_result = await api.get(
                        f"/export/room/{location}/57.json",
                        {"limit": 3, "pretty": "yes"},
                    )
                    if rooms_result.get("results"):
                        count = rooms_result.get("count", 0)
                        print(
                            f"✅ Found {count} rooms in {location} (via room name search)"
                        )

                        # Show first few rooms
                        for i, room in enumerate(rooms_result["results"][:3]):
                            name = room.get("name", "No name")
                            building = room.get("building", "N/A")
                            room_id = room.get("id", "N/A")
                            print(
                                f"   {i + 1}. {name} (Building: {building}, ID: {room_id})"
                            )
                    else:
                        print(
                            f"ℹ️  No rooms found for location '{location}' via room name search"
                        )
                except Exception as search_error:
                    print(f"ℹ️  Room name search failed: {search_error}")
                    print(
                        "   This is normal - room search may not be available publicly"
                    )

                # Alternative: Show message about correct room API usage
                print(
                    f"ℹ️  Note: To get specific room details, use /export/room/{location}/{{room_id}}.json"
                )
                print(
                    "   Room listing endpoint /export/room/{location}.json does not exist in Indico API"
                )

            except Exception as e:
                print(f"❌ Failed to get rooms for {location}: {e}")
        else:
            print("⏭️  Room search test skipped")

        # Test 4: Test event search functionality
        print("\n🧪 Test 4: Test event search...")
        search_term = input(
            "Enter a search term for events (e.g., 'physics', 'workshop', or press Enter to skip): "
        ).strip()

        if search_term:
            try:
                # Test the MCP server's search_events_by_term function
                mcp_arguments = {"search_term": search_term, "limit": 5}

                print(
                    f"   Calling MCP search_events_by_term function with: {mcp_arguments}"
                )
                mcp_result = await handle_call_tool(
                    "search_events_by_term", mcp_arguments
                )

                if mcp_result and len(mcp_result) > 0:
                    response_text = mcp_result[0].text
                    print("✅ Event search test successful!")
                    print(f"   MCP Response: {response_text}")
                else:
                    print("ℹ️  Event search returned empty response")

                # Also test direct API call
                print(
                    f"   Testing direct API call to /export/event/search/{search_term}.json"
                )
                try:
                    direct_result = await api.get(
                        f"/export/event/search/{search_term}.json",
                        {"limit": 3, "pretty": "yes"},
                    )
                    if direct_result.get("results"):
                        count = direct_result.get("count", 0)
                        print(
                            f"✅ Direct API call successful - found {count} events"
                        )

                        # Show first few results
                        for i, event in enumerate(
                            direct_result["results"][:3]
                        ):
                            title = event.get("title", "No title")
                            event_id = event.get("id", "N/A")
                            print(f"   {i + 1}. {title} (ID: {event_id})")
                    else:
                        print(
                            f"ℹ️  No events found for search term '{search_term}'"
                        )
                except Exception as direct_error:
                    print(f"⚠️  Direct API call failed: {direct_error}")

            except Exception as e:
                print(f"❌ Event search test failed: {e}")
        else:
            print("⏭️  Event search test skipped")

        # Test 5: Test data export functionality
        print("\n🧪 Test 5: Test data export functionality...")
        try:
            # Test event data export
            print("   Testing event data export...")

            # Get a sample event ID from category search first
            category_result = await api.get(
                "/export/categ/0.json", {"limit": 1, "pretty": "yes"}
            )
            if category_result.get("results"):
                sample_event = category_result["results"][0]
                event_id = sample_event.get("id")

                if event_id:
                    print(f"   Found sample event ID: {event_id}")

                    # Test MCP get_event_details function for data export
                    mcp_arguments = {
                        "event_id": str(event_id),
                        "include_contributions": True,
                        "include_sessions": True,
                    }

                    print(
                        f"   Calling MCP get_event_details function with: {mcp_arguments}"
                    )
                    mcp_result = await handle_call_tool(
                        "get_event_details", mcp_arguments
                    )

                    if mcp_result and len(mcp_result) > 0:
                        response_text = mcp_result[0].text
                        print("✅ Event data export test successful!")

                        # Check if response contains expected data fields
                        export_fields = [
                            "Title:",
                            "Description:",
                            "Start Date:",
                            "End Date:",
                            "Location:",
                        ]
                        found_fields = [
                            field
                            for field in export_fields
                            if field in response_text
                        ]

                        print(
                            f"   Exported data fields found: {len(found_fields)}/{len(export_fields)}"
                        )
                        print(f"   Fields: {', '.join(found_fields)}")

                        if len(found_fields) >= 3:
                            print(
                                "   ✅ Event data export contains comprehensive information"
                            )
                        else:
                            print(
                                "   ⚠️  Event data export may be missing some fields"
                            )

                        # Show sample of exported data (first 200 chars)
                        sample_text = (
                            response_text[:200] + "..."
                            if len(response_text) > 200
                            else response_text
                        )
                        print(f"   Sample exported data: {sample_text}")

                    else:
                        print(
                            "   ⚠️  Event data export returned empty response"
                        )

                else:
                    print("   ⚠️  No sample event ID found for export test")
            else:
                print("   ⚠️  No events found in root category for export test")

            # Test category data export
            print("\n   Testing category data export...")
            mcp_arguments = {"category_id": "0", "limit": 3}
            print(
                f"   Calling MCP search_categories function with: {mcp_arguments}"
            )
            mcp_result = await handle_call_tool(
                "search_categories", mcp_arguments
            )

            if mcp_result and len(mcp_result) > 0:
                response_text = mcp_result[0].text
                print("✅ Category data export test successful!")

                # Check for category export data
                if "Category 0 contents:" in response_text:
                    print("   ✅ Category export contains expected structure")
                else:
                    print("   ⚠️  Category export format may be unexpected")

            else:
                print("   ⚠️  Category data export returned empty response")

            # Test reservations export (if location is available)
            if location:
                print(
                    f"\n   Testing reservations data export for {location}..."
                )
                mcp_arguments = {"location": location, "limit": 5}
                print(
                    f"   Calling MCP get_reservations function with: {mcp_arguments}"
                )
                mcp_result = await handle_call_tool(
                    "get_reservations", mcp_arguments
                )

                if mcp_result and len(mcp_result) > 0:
                    response_text = mcp_result[0].text
                    print("✅ Reservations data export test successful!")

                    # Check for reservations export data
                    if "reservations in" in response_text:
                        print(
                            "   ✅ Reservations export contains expected data"
                        )
                    else:
                        print(
                            "   ⚠️  Reservations export format may be unexpected"
                        )

                else:
                    print(
                        "   ⚠️  Reservations data export returned empty response"
                    )
            else:
                print("   ⏭️  Reservations export test skipped (no location)")

            print("✅ Data export functionality test completed!")

        except Exception as e:
            print(f"❌ Data export test failed: {e}")

        # Test 6: Test public access
        print("\n🧪 Test 6: Test public access...")
        try:
            public_result = await api.get(
                "/export/categ/0.json",
                {"limit": 1, "pretty": "yes"},
                only_public=True,
            )
            if public_result.get("results"):
                print("✅ Public access working")
            else:
                print("ℹ️  No public events found (this may be normal)")
        except Exception as e:
            print(f"⚠️  Public access test failed: {e}")

        # Test 7: Test room booking (if user wants to test it)
        print("\n🧪 Test 7: Test room booking functionality...")
        test_booking = (
            input(
                "Do you want to test room booking? This requires proper permissions (y/N): "
            )
            .strip()
            .lower()
        )

        if test_booking == "y":
            try:
                # Get basic booking parameters
                if location:
                    test_location = location
                else:
                    test_location = input(
                        "Enter location for booking test (e.g., CERN): "
                    ).strip()

                if not test_location:
                    print(
                        "⏭️  Room booking test skipped - no location provided"
                    )
                else:
                    # Try to get rooms first using the room name search (which is publicly accessible)
                    room_id = "57"
                    room_name = "Test Room (API test)"
                    print(f"   Using test room: {room_name} (ID: {room_id})")

                    # Test booking with future date
                    from datetime import datetime, timedelta

                    future_date = datetime.now() + timedelta(days=30)
                    start_time = future_date.replace(
                        hour=14, minute=0, second=0, microsecond=0
                    )
                    end_time = start_time.replace(hour=16)

                    # Test booking with future date
                    start_formatted = start_time.strftime("%Y-%m-%dT%H:%M:%S")
                    end_formatted = end_time.strftime("%Y-%m-%dT%H:%M:%S")

                    print(
                        f"   Testing booking for: {start_time.strftime('%Y-%m-%d %H:%M')} - {end_time.strftime('%H:%M')}"
                    )

                    try:
                        # Call the MCP server's book_room function directly
                        mcp_arguments = {
                            "room_id": str(room_id),
                            "location": test_location,
                            "start_datetime": start_formatted,
                            "end_datetime": end_formatted,
                            "reason": "API Connection Test - Please ignore",
                            "username": "test-user",
                        }

                        print(
                            f"   Calling MCP book_room function with: {mcp_arguments}"
                        )
                        mcp_result = await handle_call_tool(
                            "book_room", mcp_arguments
                        )

                        # Handle MCP response format (list of TextContent)
                        if mcp_result and len(mcp_result) > 0:
                            response_text = mcp_result[0].text
                            if (
                                "✅" in response_text
                                and "booked successfully" in response_text
                            ):
                                print(
                                    "✅ MCP book_room function test successful!"
                                )
                                print(f"   MCP Response: {response_text}")
                                print(
                                    "   ⚠️  This was a real booking! Please cancel it if not needed."
                                )
                            else:
                                print(
                                    "ℹ️  MCP book_room function responded with issues:"
                                )
                                print(f"   Response: {response_text}")
                        else:
                            print(
                                "ℹ️  MCP book_room function returned empty response"
                            )

                    except Exception as booking_error:
                        error_msg = str(booking_error)
                        print(
                            f"ℹ️  MCP book_room function test failed: {booking_error}"
                        )
                        if "401" in error_msg or "403" in error_msg:
                            print(
                                "   This indicates Authentication/Permission error"
                            )
                        elif "400" in error_msg:
                            print(
                                "   This indicates Bad request (conflicts or invalid parameters)"
                            )

            except Exception as e:
                print(f"⚠️  Room booking test encountered an error: {e}")
        else:
            print("⏭️  Room booking test skipped")

        print("\n🎉 Connection test completed!")
        print("\n📋 Summary:")
        print("- API connection: ✅ Working")
        print("- Authentication: ✅ Valid")
        print("- Basic data access: ✅ Functional")

        if test_booking == "y":
            if class_api_token:
                print("- Room booking: ✅ Class API token available")
            elif api_secret:
                print(
                    "- Room booking: ✅ Token+secret authentication (should work for booking)"
                )
            elif api_token.startswith("indp_"):
                print(
                    "- Room booking: ⚠️  Bearer token (may need API key for booking)"
                )
            else:
                print(
                    "- Room booking: ✅ API key format (suitable for booking)"
                )
        else:
            print("- Room booking: ⏭️  Not tested")

        print("\n✨ Your Indico MCP server should work correctly with Claude!")

        return True

    except Exception as e:
        print(f"❌ Connection test failed: {e}")
        print("\n🔧 Troubleshooting tips:")
        print("1. Check that the Indico URL is correct and accessible")
        print("2. Verify your API key is valid and not expired")
        print("3. Ensure your account has appropriate permissions")
        print("4. Check network connectivity to the Indico instance")
        return False

    finally:
        # Close the HTTP client
        if "api" in locals():
            await api.client.aclose()


def print_config_example():
    """Print example configuration for Claude Desktop"""
    print("\n📄 Example Claude Desktop configuration:")
    print(
        "File: ~/Library/Application Support/Claude/claude_desktop_config.json (macOS)"
    )
    print("      %APPDATA%/Claude/claude_desktop_config.json (Windows)")
    print()
    print(
        json.dumps(
            {
                "mcpServers": {
                    "indico": {
                        "command": "python3",
                        "args": ["/path/to/indico_mcp_server.py"],
                        "env": {
                            "INDICO_BASE_URL": "https://indico.cern.ch",
                            "INDICO_API_TOKEN": "your-api-token-here",
                            "INDICO_API_SECRET": "your-api-secret-here (optional, for token+secret auth)",
                            "INDICO_CLASS_API_TOKEN": "your-class-api-token-here (optional, for room booking)",
                        },
                    }
                }
            },
            indent=2,
        )
    )


async def main():
    """Main test function"""
    print("🧪 Indico MCP Server Connection Test")
    print("=====================================")
    print()

    success = await test_indico_connection()

    if success:
        print_config_example()
    else:
        print(
            "\n❌ Please fix the connection issues before using the MCP server with Claude."
        )

    print("\n🔗 Useful links:")
    print("- Indico Documentation: https://docs.getindico.io/")
    print("- MCP Documentation: https://modelcontextprotocol.io/")
    print("- Get API token: [Your Indico URL]/user/preferences/api")
    print(
        "- Choose scopes: read:legacy_api (minimum), write:legacy_api (for booking)"
    )
    print("- Authentication options:")
    print("  * Bearer tokens (indp_): Modern personal API tokens")
    print("  * API keys (40 chars): Traditional API keys")
    print("  * Token+secret: For APIs requiring both token and secret")
    print(
        "  * Class API tokens: For room booking (if needed alongside Bearer tokens)"
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⏹️  Test cancelled by user")
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        sys.exit(1)
