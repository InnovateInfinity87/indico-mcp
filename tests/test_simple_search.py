#!/usr/bin/env python3
"""
Simple test to verify Python search implementation
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from indico_mcp.indico_api import IndicoAPI, IndicoClient

async def test_search():
    # Use public Indico instance
    base_url = "https://indico.cern.ch"

    # Create API and client (no auth needed for public searches)
    api = IndicoAPI(base_url)
    client = IndicoClient(api)

    # Test search
    search_term = "joint accelerator performance workshop 2024"
    print(f"Searching for: '{search_term}'\n")

    try:
        result = await client.search_events_by_term(search_term, limit=10)
        print(f"Found {len(result)} items")
        if result:
            print(f"\nFirst result: {result[0]}")
        print("\n✅ Python search completed successfully")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    asyncio.run(test_search())
