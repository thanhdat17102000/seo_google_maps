"""Test script for Traffic Bot."""

import asyncio
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.db.repository import Repository, get_session, init_db
from app.config import settings

print("=" * 50)
print("Traffic Bot - Test Script")
print("=" * 50)

# Test 1: Check config
print("\n[1] Testing Config...")
print(f"  VPSTTT enabled: {settings.vpsttt.enabled}")
print(f"  VPSTTT api_token: {settings.vpsttt.api_token[:10]}..." if settings.vpsttt.api_token else "  VPSTTT api_token: EMPTY")
print(f"  VPSTTT proxy_id: {settings.vpsttt.proxy_id}")
print(f"  Traffic bot enabled: {settings.traffic_bot.enabled}")
print(f"  Session duration: {settings.traffic_bot.session_duration_min}-{settings.traffic_bot.session_duration_max} min")

# Test 2: Initialize DB
print("\n[2] Testing Database...")
try:
    init_db()
    print("  Database initialized successfully")
except Exception as e:
    print(f"  Database init failed: {e}")

# Test 3: Create test campaign
print("\n[3] Creating test campaign...")
try:
    with get_session() as session:
        repo = Repository(session)
        campaign = repo.create_traffic_campaign(
            name="Test Campaign",
            keyword="test keyword",
            target_website="example.com",
            session_count=1,
        )
        print(f"  Created campaign ID: {campaign.id}")

        # Create session
        traffic_session = repo.create_traffic_session(campaign_id=campaign.id)
        print(f"  Created session ID: {traffic_session.id}")

        # Test get
        c = repo.get_traffic_campaign(campaign.id)
        print(f"  Retrieved campaign: {c.name}")

        # Test list
        campaigns = repo.list_traffic_campaigns()
        print(f"  Total campaigns: {len(campaigns)}")

        # Test stats
        stats = repo.get_traffic_stats()
        print(f"  Stats: {stats}")

except Exception as e:
    print(f"  Failed: {e}")
    import traceback
    traceback.print_exc()

# Test 4: Import CloakBrowser
print("\n[4] Testing CloakBrowser import...")
try:
    from cloakbrowser import launch
    print("  CloakBrowser imported successfully")
except ImportError as e:
    print(f"  CloakBrowser import failed: {e}")
    print("  Install with: pip install cloakbrowser")

# Test 5: Test VPSTTT proxy
print("\n[5] Testing VPSTTT proxy...")
try:
    from app.proxy.vpsttt_api import select_proxy, build_proxy_url, test_vpsttt_connection

    result = test_vpsttt_connection(
        api_token=settings.vpsttt.api_token,
        base_url=settings.vpsttt.api_url,
        api_port=settings.vpsttt.api_port,
    )
    print(f"  VPSTTT connection: {result}")

    if result.get("success"):
        proxy = select_proxy(
            api_token=settings.vpsttt.api_token,
            base_url=settings.vpsttt.api_url,
            api_port=settings.vpsttt.api_port,
            proxy_id=settings.vpsttt.proxy_id,
        )
        if proxy:
            print(f"  Selected proxy: {proxy.get('host')}:{proxy.get('port')}")
            proxy_url = build_proxy_url(proxy)
            print(f"  Proxy URL: {proxy_url}")
        else:
            print("  No proxy selected")
except Exception as e:
    print(f"  VPSTTT test failed: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 50)
print("Test completed!")
print("=" * 50)