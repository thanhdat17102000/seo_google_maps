"""Debug script - test traffic API directly."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.db.repository import Repository, get_session, init_db

print("Testing repository...")

try:
    init_db()
    print("DB initialized")

    with get_session() as session:
        repo = Repository(session)

        # Test list campaigns
        campaigns = repo.list_traffic_campaigns()
        print(f"Campaigns: {campaigns}")

        # Test create campaign
        c = repo.create_traffic_campaign(
            name="Debug Campaign",
            keyword="test",
            target_website="example.com",
            session_count=1
        )
        print(f"Created campaign: {c.id}")

        # Test list again
        campaigns = repo.list_traffic_campaigns()
        print(f"Campaigns after create: {len(campaigns)}")

        print("SUCCESS!")

except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()