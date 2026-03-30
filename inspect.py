#!/usr/bin/env python3
"""Daily Inspection — run a health check on your Etsy store and get AI-powered insights.

Usage:
    python inspect.py           # Run inspection and print report
    python inspect.py --save    # Also save report to a timestamped .txt file
    python inspect.py --no-ai   # Skip AI insights (faster, no Anthropic API call)
"""

import io
import os
import sys
import contextlib
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()


def _require_env(key: str) -> str:
    val = os.getenv(key)
    if not val:
        print(f"ERROR: {key} is not set. Copy .env.example to .env and fill in your credentials.")
        sys.exit(1)
    return val


def _get_tokens(api_key: str, redirect_uri: str) -> dict:
    access_token = os.getenv("ETSY_ACCESS_TOKEN")
    refresh_token = os.getenv("ETSY_REFRESH_TOKEN")

    if access_token:
        return {"access_token": access_token, "refresh_token": refresh_token}

    print("No access token found — starting OAuth2 authorization flow...")
    from src.auth import run_oauth_flow

    tokens = run_oauth_flow(api_key, redirect_uri, ["listings_r", "shops_r", "profile_r", "transactions_r"])
    print("Authorization successful!")
    print("\nAdd these to your .env file to skip this step next time:")
    print(f"  ETSY_ACCESS_TOKEN={tokens['access_token']}")
    if "refresh_token" in tokens:
        print(f"  ETSY_REFRESH_TOKEN={tokens['refresh_token']}")
    return tokens


def _resolve_shop_id(etsy) -> int:
    shop_id_str = os.getenv("ETSY_SHOP_ID")
    if shop_id_str:
        return int(shop_id_str)

    try:
        me = etsy.get_me()
        shop_id = me.get("shop_id")
        if shop_id:
            return int(shop_id)
    except Exception as exc:
        print(f"Failed to fetch user profile: {exc}")

    print("Could not auto-detect shop ID. Set ETSY_SHOP_ID in your .env file and restart.")
    sys.exit(1)


def main():
    args = sys.argv[1:]
    save_report = "--save" in args
    skip_ai = "--no-ai" in args

    api_key = _require_env("ETSY_API_KEY")
    if not skip_ai:
        _require_env("ANTHROPIC_API_KEY")
    redirect_uri = os.getenv("ETSY_REDIRECT_URI", "http://localhost:3003/callback")

    tokens = _get_tokens(api_key, redirect_uri)

    from src.etsy_client import EtsyClient

    etsy = EtsyClient(
        api_key=api_key,
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
    )
    shop_id = _resolve_shop_id(etsy)

    print("\n" + "=" * 65)
    print("  Etsy Daily Inspection")
    print("  Shop ID:", shop_id)
    print("=" * 65 + "\n")

    from src.daily_inspection import run_inspection, print_report, get_ai_insights

    try:
        result = run_inspection(etsy, shop_id)
    except Exception as exc:
        print(f"\n[Error during inspection] {exc}")
        sys.exit(1)

    ai_insights = ""
    if not skip_ai:
        print("\n  Generating AI insights...")
        try:
            import anthropic
            ai_insights = get_ai_insights(result, anthropic.Anthropic())
        except Exception as exc:
            print(f"  [Warning] Could not generate AI insights: {exc}")

    print_report(result, ai_insights=ai_insights)

    if save_report:
        filename = f"inspection_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_report(result, ai_insights=ai_insights)
        with open(filename, "w") as f:
            f.write(buf.getvalue())
        print(f"Report saved to {filename}\n")


if __name__ == "__main__":
    main()
