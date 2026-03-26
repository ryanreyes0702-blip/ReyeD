#!/usr/bin/env python3
"""Etsy Store AI Agent — entry point."""

import os
import sys

from dotenv import load_dotenv

load_dotenv()


def _require_env(key: str) -> str:
    val = os.getenv(key)
    if not val:
        print(f"ERROR: {key} is not set. Copy .env.example to .env and fill in your credentials.")
        sys.exit(1)
    return val


def _get_or_run_oauth(api_key: str, redirect_uri: str) -> dict:
    """Return cached tokens or run the OAuth flow."""
    access_token = os.getenv("ETSY_ACCESS_TOKEN")
    refresh_token = os.getenv("ETSY_REFRESH_TOKEN")

    if access_token:
        print("Using existing access token from environment.")
        return {"access_token": access_token, "refresh_token": refresh_token}

    print("No access token found — starting OAuth2 authorization flow...")
    from src.auth import run_oauth_flow

    scopes = [
        "listings_r",
        "listings_w",
        "listings_d",
        "shops_r",
        "shops_w",
        "profile_r",
    ]
    tokens = run_oauth_flow(api_key, redirect_uri, scopes)
    print("\n✓ Authorization successful!")
    print("\nAdd these to your .env file to skip this step next time:")
    print(f"  ETSY_ACCESS_TOKEN={tokens['access_token']}")
    if "refresh_token" in tokens:
        print(f"  ETSY_REFRESH_TOKEN={tokens['refresh_token']}")
    return tokens


def main():
    api_key = _require_env("ETSY_API_KEY")
    redirect_uri = os.getenv("ETSY_REDIRECT_URI", "http://localhost:3003/callback")
    _require_env("ANTHROPIC_API_KEY")

    tokens = _get_or_run_oauth(api_key, redirect_uri)

    from src.etsy_client import EtsyClient
    etsy = EtsyClient(
        api_key=api_key,
        access_token=tokens["access_token"],
        refresh_token=tokens.get("refresh_token"),
    )

    # Resolve shop ID
    shop_id_str = os.getenv("ETSY_SHOP_ID")
    shop_id: int | None = int(shop_id_str) if shop_id_str else None

    if not shop_id:
        try:
            me = etsy.get_me()
            shop_id = me.get("shop_id") or me.get("primary_email")
            if not shop_id:
                print(
                    "\nCould not auto-detect shop ID from your profile.\n"
                    "Set ETSY_SHOP_ID in your .env file and restart."
                )
                sys.exit(1)
        except Exception as exc:
            print(f"\nFailed to fetch user profile: {exc}")
            print("Set ETSY_SHOP_ID in your .env file and restart.")
            sys.exit(1)

    from src.agent import EtsyAgent
    agent = EtsyAgent(etsy, shop_id=shop_id)

    print("\n" + "=" * 60)
    print("  Etsy Store AI Agent")
    print("=" * 60)
    print(f"  Shop ID: {shop_id}")
    print("  Type 'quit' or 'exit' to stop.\n")
    print("  What would you like to do with your Etsy store?\n")
    print("  Examples:")
    print("  - Show me my active listings")
    print("  - Create a listing for a handmade ceramic mug, $45")
    print("  - Update my shop announcement")
    print("  - Help me write better tags for listing 12345")
    print("=" * 60 + "\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in {"quit", "exit", "bye"}:
            print("Goodbye!")
            break

        print("\nAgent: ", end="", flush=True)
        try:
            response = agent.chat(user_input)
            print(response)
        except Exception as exc:
            print(f"[Error] {exc}")
        print()


if __name__ == "__main__":
    main()
