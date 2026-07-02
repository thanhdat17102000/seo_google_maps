"""Debug API directly."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.api.traffic import list_campaigns

print("Testing API function...")

try:
    result = list_campaigns()
    print(f"Result: {result}")
    print("SUCCESS!")
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()