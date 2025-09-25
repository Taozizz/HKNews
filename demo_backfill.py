#!/usr/bin/env python3
"""Demo script showing the simplified two-stage content filtering."""

import logging

# Configure logging to see the backfill process in action
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from agent.config import load_settings
from agent.workflow import Workflow
from pathlib import Path

def demo_backfill():
    """Demonstrate the simplified two-stage content filtering."""
    print("🔄 HKNews Simplified Two-Stage Demo")
    print("=" * 50)

    # Load settings
    settings = load_settings()

    print(f"📊 Configuration:")
    print(f"  Target stories: {settings.agent.max_items}")
    print(f"  Min score: {settings.agent.min_score}")
    print(f"  Content filtering: {settings.content_filter.enabled}")
    print(f"  Confidence threshold: {settings.content_filter.min_confidence_threshold}")
    print()

    if not settings.content_filter.enabled:
        print("⚠️  Content filtering is disabled. Enable it to see the two-stage process in action.")
        return

    if not settings.credentials.deepseek_api_key:
        print("⚠️  DeepSeek API key not configured. Set DEEPSEEK_API_KEY environment variable.")
        return

    # Create workflow
    workflow = Workflow(settings)

    print("🚀 Starting simplified two-stage story collection...")
    print("   Stage 1: Fetch candidate stories (metadata only)")
    print("   Stage 2: Loop through candidates, filter tech content")
    print("   Watch the logs to see the process in action!")
    print()

    # Collect stories (this will show the two-stage process in logs)
    digests = workflow._collect_story_digests()

    print(f"✅ Successfully collected {len(digests)} tech stories")
    print()

    # Show summary of collected stories
    for i, digest in enumerate(digests, 1):
        print(f"📰 Story {i}: {digest.metadata.title}")
        print(f"   Score: {digest.metadata.score}, Author: {digest.metadata.author}")
        if digest.summary:
            print(f"   Summary: {digest.summary[:100]}...")
        print()

if __name__ == "__main__":
    try:
        demo_backfill()
    except KeyboardInterrupt:
        print("\n🛑 Demo interrupted by user")
    except Exception as e:
        print(f"❌ Demo failed: {e}")
        raise