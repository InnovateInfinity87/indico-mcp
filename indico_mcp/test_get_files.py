#!/usr/bin/env python3
"""
Test script for the get_files function from indico_mcp_server.py
"""

import asyncio
import os
import sys
from indico_mcp.indico_mcp_server import IndicoAPI


async def test_get_files(event_id: str):
    """Test the get_files functionality with a given event ID"""

    # Get configuration from environment variables
    base_url = os.getenv("INDICO_BASE_URL")
    if not base_url:
        base_url = "https://indico.cern.ch"
    api_token = os.getenv("INDICO_API_TOKEN")
    if not api_token:
        api_token = input("Enter your Indico API token: ").strip()
    api_secret = os.getenv("INDICO_API_SECRET", "")

    if not base_url:
        print("❌ INDICO_BASE_URL environment variable is required")
        return

    if not api_token:
        print("❌ INDICO_API_TOKEN environment variable is required")
        return

    print(f"🔧 Testing get_files with event ID: {event_id}")
    print(f"🔧 Base URL: {base_url}")
    print(f"🔧 Token prefix: {api_token[:8]}...")
    if api_secret:
        print(f"🔧 Using token+secret authentication")
    else:
        print(f"🔧 Using Bearer token or API key authentication")

    # Initialize API client
    api = IndicoAPI(base_url, api_token, api_secret if api_secret else None)

    try:
        # Replicate the get_files logic from the main server
        print("\n📥 Getting event details with full detail level...")
        params = {"pretty": "yes", "detail": "subcontributions"}
        result = await api.get(f"/export/event/{event_id}.json", params)
        print(result)

        event = result.get("results", [{}])[0] if result.get("results") else {}

        if not event:
            print(f"❌ Event {event_id} not found or not accessible")
            return

        print(f"✅ Event found: {event.get('title', 'Unknown Event')}")
        print(f"📊 Event type: {event.get('type', 'N/A')}")

        # Count files
        file_count = 0
        all_files = []

        # Check event-level materials (legacy structure)
        print("\n🔍 Checking event-level materials...")
        if "material" in event and event["material"]:
            print(f"📁 Found {len(event['material'])} event materials")
            for material in event["material"]:
                material_title = material.get("title", "Unknown Material")
                material_id = material.get("id", "N/A")
                print(f"  📂 {material_title} (Material ID: {material_id})")

                for resource in material.get("resources", []):
                    file_count += 1
                    name = resource.get("name", "Unknown")
                    resource_id = resource.get("id", "N/A")
                    file_type = resource.get("type", "Unknown")
                    url = resource.get("download_url", "")

                    file_info = {
                        "name": name,
                        "id": resource_id,
                        "type": file_type,
                        "url": url,
                        "material_id": material_id,
                        "location": "event",
                    }
                    all_files.append(file_info)

                    print(f"    • {name} (File ID: {resource_id}, Type: {file_type})")
                    if url:
                        print(f"      URL: {url}")
        else:
            print("📁 No event-level materials found")

        # Check contributions for files - both new folder/attachment structure and legacy material structure
        print("\n🔍 Checking contribution files...")
        if "contributions" in event and event["contributions"]:
            print(f"📊 Found {len(event['contributions'])} contributions")
            contributions_with_files = 0

            for contrib in event["contributions"]:
                contrib_title = contrib.get("title", "Unknown Contribution")
                contrib_id = contrib.get("id", "N/A")

                # Check for new folder/attachment structure
                if "folders" in contrib and contrib["folders"]:
                    contributions_with_files += 1
                    print(
                        f"  📂 {contrib_title} (Contribution ID: {contrib_id}) - New Structure"
                    )

                    for folder in contrib["folders"]:
                        folder_title = folder.get("title") or "Default Folder"
                        folder_id = folder.get("id", "N/A")
                        is_protected = folder.get("is_protected", False)

                        if folder_title != "Default Folder":
                            print(f"    📁 Folder: {folder_title} (ID: {folder_id})")

                        attachments = folder.get("attachments", [])
                        if attachments:
                            for attachment in attachments:
                                file_count += 1
                                filename = attachment.get(
                                    "filename", attachment.get("title", "Unknown")
                                )
                                attachment_id = attachment.get("id", "N/A")
                                download_url = attachment.get("download_url", "")
                                content_type = attachment.get("content_type", "Unknown")
                                size = attachment.get("size", 0)
                                is_file_protected = attachment.get(
                                    "is_protected", False
                                )

                                file_info = {
                                    "name": filename,
                                    "id": attachment_id,
                                    "download_url": download_url,
                                    "content_type": content_type,
                                    "size": size,
                                    "contribution_id": contrib_id,
                                    "folder_id": folder_id,
                                    "location": "contribution",
                                    "is_protected": is_file_protected,
                                    "structure": "new",
                                }
                                all_files.append(file_info)

                                protection_status = " 🔒" if is_file_protected else ""
                                print(
                                    f"      📎 {filename} (ID: {attachment_id}){protection_status}"
                                )
                                print(
                                    f"         Size: {size} bytes, Type: {content_type}"
                                )
                                print(f"         Download URL: {download_url}")
                        else:
                            print(f"    📁 {folder_title}: No attachments found")

                # Check for legacy material structure for backward compatibility
                elif "material" in contrib and contrib["material"]:
                    contributions_with_files += 1
                    print(
                        f"  📂 {contrib_title} (Contribution ID: {contrib_id}) - Legacy Structure"
                    )

                    for material in contrib["material"]:
                        material_title = material.get("title", "Unknown Material")
                        material_id = material.get("id", "N/A")
                        print(f"    📁 {material_title} (Material ID: {material_id})")

                        for resource in material.get("resources", []):
                            file_count += 1
                            name = resource.get("name", "Unknown")
                            resource_id = resource.get("id", "N/A")
                            file_type = resource.get("type", "Unknown")
                            url = resource.get("download_url", "")

                            file_info = {
                                "name": name,
                                "id": resource_id,
                                "type": file_type,
                                "url": url,
                                "material_id": material_id,
                                "contribution_id": contrib_id,
                                "location": "contribution",
                                "structure": "legacy",
                            }
                            all_files.append(file_info)

                            print(
                                f"      • {name} (File ID: {resource_id}, Type: {file_type})"
                            )
                            if url:
                                print(f"        URL: {url}")

            print(
                f"📊 {contributions_with_files} out of {len(event['contributions'])} contributions have files"
            )
        else:
            print("📊 No contributions found")

        print(f"\n📊 SUMMARY:")
        print(f"📁 Total files found: {file_count}")
        print(
            f"📂 Event-level files: {len([f for f in all_files if f['location'] == 'event'])}"
        )
        print(
            f"📂 Contribution-level files: {len([f for f in all_files if f['location'] == 'contribution'])}"
        )

        if file_count == 0:
            print("ℹ️  This event has no attached files or materials")
        else:
            # Count by structure type
            new_structure_files = len(
                [f for f in all_files if f.get("structure") == "new"]
            )
            legacy_structure_files = len(
                [f for f in all_files if f.get("structure") == "legacy"]
            )

            if new_structure_files > 0:
                print(
                    f"📂 New folder/attachment structure: {new_structure_files} files"
                )
            if legacy_structure_files > 0:
                print(f"📂 Legacy material structure: {legacy_structure_files} files")

            print("\n📋 File breakdown by type:")
            file_types = {}
            for file_info in all_files:
                # Handle both new and legacy structures
                if "content_type" in file_info:
                    # New structure
                    file_type = file_info["content_type"]
                else:
                    # Legacy structure
                    file_type = file_info.get("type", "Unknown")
                file_types[file_type] = file_types.get(file_type, 0) + 1

            for file_type, count in file_types.items():
                print(f"  {file_type}: {count} files")

            # Show protection status for new structure files
            protected_files = len([f for f in all_files if f.get("is_protected")])
            if protected_files > 0:
                print(f"\n🔒 Protected files: {protected_files}")

            # Show total size for new structure files
            total_size = sum(f.get("size", 0) for f in all_files if "size" in f)
            if total_size > 0:
                if total_size > 1024 * 1024:
                    size_str = f"{total_size / (1024 * 1024):.1f} MB"
                elif total_size > 1024:
                    size_str = f"{total_size / 1024:.1f} KB"
                else:
                    size_str = f"{total_size} bytes"
                print(f"📏 Total size (for files with size info): {size_str}")

    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback

        print(f"🔍 Full traceback:\n{traceback.format_exc()}")

    finally:
        await api.client.aclose()


async def main():
    # if len(sys.argv) != 2:
    #     print("Usage: python3 test_get_files.py <event_id>")
    #     print("Example: python3 test_get_files.py 137346")
    #     sys.exit(1)
    #
    # event_id = sys.argv[1]
    event_id = "1511299"
    await test_get_files(event_id)


if __name__ == "__main__":
    asyncio.run(main())
