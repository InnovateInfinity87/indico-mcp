#!/usr/bin/env python3
"""
Test script to compare search results between Python and TypeScript implementations
"""
import asyncio
import json
import subprocess
import sys
import os

async def test_python_search(search_term: str):
    """Test Python implementation"""
    print(f"\n{'='*60}")
    print("TESTING PYTHON IMPLEMENTATION")
    print(f"{'='*60}\n")

    # Import the Python implementation
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'indico_mcp'))
    from indico_api import IndicoAPI, IndicoClient

    # Get credentials from environment
    base_url = os.getenv('INDICO_BASE_URL', 'https://indico.cern.ch')
    bearer_token = os.getenv('BEARER_TOKEN', '')
    api_key = os.getenv('API_KEY', '')
    api_secret = os.getenv('API_SECRET', '')

    if not base_url:
        print("❌ INDICO_BASE_URL not set")
        return None

    # Create API client
    api = IndicoAPI(
        base_url,
        bearer_token=bearer_token if bearer_token else None,
        api_key=api_key if api_key else None,
        api_secret=api_secret if api_secret else None
    )
    client = IndicoClient(api)

    try:
        # Test search
        result = await client.search_events_by_term(search_term, limit=10)
        print(result[0].text)
        return result[0].text
    except Exception as e:
        print(f"❌ Python search failed: {e}")
        import traceback
        traceback.print_exc()
        return None


async def test_typescript_search(search_term: str):
    """Test TypeScript implementation"""
    print(f"\n{'='*60}")
    print("TESTING TYPESCRIPT IMPLEMENTATION")
    print(f"{'='*60}\n")

    # Get credentials from environment
    base_url = os.getenv('INDICO_BASE_URL', 'https://indico.cern.ch')
    bearer_token = os.getenv('BEARER_TOKEN', '')
    api_key = os.getenv('API_KEY', '')
    api_secret = os.getenv('API_SECRET', '')

    if not base_url:
        print("❌ INDICO_BASE_URL not set")
        return None

    # Create MCP request
    mcp_request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "search_events_by_term",
            "arguments": {
                "search_term": search_term,
                "limit": 10
            }
        }
    }

    # First configure the server
    config_request = {
        "jsonrpc": "2.0",
        "id": 0,
        "method": "tools/call",
        "params": {
            "name": "configure",
            "arguments": {
                "base_url": base_url,
                "bearer_token": bearer_token,
                "api_key": api_key,
                "api_secret": api_secret
            }
        }
    }

    try:
        # Set environment variables for the Node process
        env = os.environ.copy()
        env['INDICO_BASE_URL'] = base_url
        if bearer_token:
            env['BEARER_TOKEN'] = bearer_token
        if api_key:
            env['API_KEY'] = api_key
        if api_secret:
            env['API_SECRET'] = api_secret

        # Run the TypeScript MCP server
        process = await asyncio.create_subprocess_exec(
            'node',
            'build/index.js',
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env
        )

        # Send initialize request first
        init_request = {
            "jsonrpc": "2.0",
            "id": -1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "test-client",
                    "version": "1.0.0"
                }
            }
        }

        # Send requests
        requests = [init_request, mcp_request]
        input_data = '\n'.join(json.dumps(req) for req in requests) + '\n'

        stdout, stderr = await asyncio.wait_for(
            process.communicate(input_data.encode()),
            timeout=30.0
        )

        # Parse responses
        responses = []
        for line in stdout.decode().strip().split('\n'):
            if line.strip():
                try:
                    responses.append(json.loads(line))
                except json.JSONDecodeError:
                    continue

        # Find the search result response
        for response in responses:
            if response.get('id') == 1:  # Our search request
                result = response.get('result', {})
                content = result.get('content', [])
                if content:
                    text = content[0].get('text', '')
                    print(text)
                    return text

        print(f"❌ TypeScript search failed - no valid response found")
        if stderr:
            print(f"Stderr: {stderr.decode()}")
        return None

    except asyncio.TimeoutError:
        print("❌ TypeScript search timed out")
        if process:
            process.kill()
        return None
    except Exception as e:
        print(f"❌ TypeScript search failed: {e}")
        import traceback
        traceback.print_exc()
        return None


async def compare_results(python_result: str, ts_result: str):
    """Compare the results"""
    print(f"\n{'='*60}")
    print("COMPARISON")
    print(f"{'='*60}\n")

    if not python_result or not ts_result:
        print("❌ Cannot compare - one or both searches failed")
        return

    # Extract key metrics from both results
    def extract_metrics(text):
        metrics = {}
        lines = text.split('\n')
        for line in lines:
            if 'Total items found' in line:
                try:
                    metrics['total'] = int(line.split(':')[1].strip())
                except:
                    pass
            elif 'found):' in line:
                # Extract content type counts
                import re
                match = re.search(r'(\w+)\s+\((\d+)\s+found\)', line)
                if match:
                    content_type = match.group(1)
                    count = int(match.group(2))
                    metrics[content_type] = count
        return metrics

    python_metrics = extract_metrics(python_result)
    ts_metrics = extract_metrics(ts_result)

    print("Python metrics:", python_metrics)
    print("TypeScript metrics:", ts_metrics)

    # Compare totals
    if python_metrics.get('total') == ts_metrics.get('total'):
        print(f"✅ Total counts match: {python_metrics.get('total')}")
    else:
        print(f"❌ Total counts differ: Python={python_metrics.get('total')}, TS={ts_metrics.get('total')}")

    # Compare content type counts
    all_types = set(python_metrics.keys()) | set(ts_metrics.keys())
    all_types.discard('total')

    for content_type in all_types:
        py_count = python_metrics.get(content_type, 0)
        ts_count = ts_metrics.get(content_type, 0)
        if py_count == ts_count:
            print(f"✅ {content_type}: {py_count} (match)")
        else:
            print(f"❌ {content_type}: Python={py_count}, TS={ts_count}")


async def main():
    if len(sys.argv) < 2:
        print("Usage: python test_search_comparison.py <search_term>")
        print("Example: python test_search_comparison.py 'joint accelerator performance workshop 2024'")
        sys.exit(1)

    search_term = ' '.join(sys.argv[1:])
    print(f"Testing search for: '{search_term}'")

    # Run both tests
    python_result = await test_python_search(search_term)
    ts_result = await test_typescript_search(search_term)

    # Compare results
    await compare_results(python_result, ts_result)


if __name__ == '__main__':
    asyncio.run(main())
