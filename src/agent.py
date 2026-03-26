"""Claude-powered Etsy store AI agent."""

import json
from typing import Any

import anthropic

from .etsy_client import EtsyClient

SYSTEM_PROMPT = """You are an expert Etsy store assistant. You help sellers:
- Set up and manage their Etsy shop
- Create compelling product listings with great titles, descriptions, and tags
- Optimize listings for Etsy SEO
- Manage their shop inventory and settings

When creating listings, always:
1. Write titles that are clear, keyword-rich, and under 140 characters
2. Write descriptions that are detailed, engaging, and include relevant keywords
3. Suggest relevant tags (up to 13) for discoverability
4. Recommend appropriate materials and who_made/when_made values
5. Suggest a reasonable price if the user doesn't specify one

You have access to the Etsy API via tools. Use them to take actions on the user's behalf.
Always confirm important actions (creating/deleting listings) before executing if the user hasn't explicitly asked.

Important notes:
- Etsy requires shops to be created via etsy.com, not the API
- Listings start as drafts; they must be published to go live
- taxonomy_id 1 = Accessories (default; ask user for the right category)
- who_made: "i_did", "someone_else", "collective"
- when_made: "made_to_order", "2020_2024", "2010_2019", "before_2010", etc.
"""

TOOLS = [
    {
        "name": "get_my_profile",
        "description": "Get the authenticated Etsy user's profile and shop information.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_shop_info",
        "description": "Get detailed information about the shop.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {
                    "type": "integer",
                    "description": "The Etsy shop ID. If unknown, use get_my_profile first.",
                }
            },
            "required": ["shop_id"],
        },
    },
    {
        "name": "get_listings",
        "description": "Get listings from the shop.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
                "state": {
                    "type": "string",
                    "enum": ["active", "draft", "inactive", "sold_out"],
                    "description": "Listing state filter. Defaults to 'active'.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Number of listings to return (max 100). Defaults to 25.",
                },
            },
            "required": ["shop_id"],
        },
    },
    {
        "name": "create_listing",
        "description": "Create a new product listing on Etsy (starts as draft).",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
                "title": {
                    "type": "string",
                    "description": "Listing title (max 140 chars). Be descriptive and keyword-rich.",
                },
                "description": {
                    "type": "string",
                    "description": "Full product description. Include materials, dimensions, care instructions, etc.",
                },
                "price": {
                    "type": "number",
                    "description": "Price in USD (or shop's default currency).",
                },
                "quantity": {
                    "type": "integer",
                    "description": "Available quantity. Use 999 for made-to-order.",
                },
                "taxonomy_id": {
                    "type": "integer",
                    "description": "Etsy category ID. Use get_seller_taxonomy to find the right ID. Default: 1.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Up to 13 searchable tags. Use relevant keywords.",
                },
                "materials": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Up to 13 materials used.",
                },
                "who_made": {
                    "type": "string",
                    "enum": ["i_did", "someone_else", "collective"],
                    "description": "Who made the item. Default: 'i_did'.",
                },
                "when_made": {
                    "type": "string",
                    "description": "When was it made. E.g. 'made_to_order', '2020_2024'. Default: 'made_to_order'.",
                },
                "type": {
                    "type": "string",
                    "enum": ["physical", "download", "both"],
                    "description": "Listing type. Default: 'physical'.",
                },
            },
            "required": ["shop_id", "title", "description", "price", "quantity"],
        },
    },
    {
        "name": "update_listing",
        "description": "Update fields on an existing listing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
                "listing_id": {"type": "integer", "description": "The listing ID to update."},
                "title": {"type": "string", "description": "New title."},
                "description": {"type": "string", "description": "New description."},
                "price": {"type": "number", "description": "New price."},
                "quantity": {"type": "integer", "description": "New quantity."},
                "tags": {"type": "array", "items": {"type": "string"}},
                "state": {
                    "type": "string",
                    "enum": ["active", "inactive", "draft"],
                    "description": "New listing state.",
                },
            },
            "required": ["shop_id", "listing_id"],
        },
    },
    {
        "name": "publish_listing",
        "description": "Publish a draft listing to make it active and visible on Etsy.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
                "listing_id": {"type": "integer", "description": "The draft listing ID to publish."},
            },
            "required": ["shop_id", "listing_id"],
        },
    },
    {
        "name": "get_shipping_profiles",
        "description": "Get available shipping profiles for the shop.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
            },
            "required": ["shop_id"],
        },
    },
    {
        "name": "get_seller_taxonomy",
        "description": "Get Etsy's category taxonomy to find the right taxonomy_id for a listing.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "update_shop",
        "description": "Update shop settings like title, announcement, or sale message.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shop_id": {"type": "integer", "description": "The Etsy shop ID."},
                "title": {"type": "string", "description": "Shop title."},
                "announcement": {"type": "string", "description": "Shop announcement message."},
                "sale_message": {"type": "string", "description": "Message sent to buyers after purchase."},
                "digital_sale_message": {"type": "string", "description": "Message for digital purchases."},
            },
            "required": ["shop_id"],
        },
    },
]


def _execute_tool(client: EtsyClient, name: str, args: dict) -> Any:
    """Execute a tool call and return the result."""
    if name == "get_my_profile":
        return client.get_me()

    if name == "get_shop_info":
        return client.get_shop(args["shop_id"])

    if name == "get_listings":
        return client.get_listings(
            args["shop_id"],
            state=args.get("state", "active"),
            limit=args.get("limit", 25),
        )

    if name == "create_listing":
        return client.create_listing(
            args["shop_id"],
            title=args["title"],
            description=args["description"],
            price=args["price"],
            quantity=args["quantity"],
            taxonomy_id=args.get("taxonomy_id", 1),
            tags=args.get("tags"),
            materials=args.get("materials"),
            who_made=args.get("who_made", "i_did"),
            when_made=args.get("when_made", "made_to_order"),
            type=args.get("type", "physical"),
        )

    if name == "update_listing":
        listing_id = args.pop("listing_id")
        shop_id = args.pop("shop_id")
        fields = {k: v for k, v in args.items() if v is not None}
        return client.update_listing(shop_id, listing_id, **fields)

    if name == "publish_listing":
        return client.publish_listing(args["shop_id"], args["listing_id"])

    if name == "get_shipping_profiles":
        return client.get_shipping_profiles(args["shop_id"])

    if name == "get_seller_taxonomy":
        # Return top-level categories only (full list is huge)
        data = client.get_seller_taxonomy()
        results = data.get("results", [])
        top_level = [
            {"id": n["id"], "name": n["name"], "level": n["level"]}
            for n in results
            if n.get("level") == 1
        ]
        return {"top_level_categories": top_level, "total": len(results)}

    if name == "update_shop":
        shop_id = args.pop("shop_id")
        fields = {k: v for k, v in args.items() if v is not None}
        return client.update_shop(shop_id, **fields)

    raise ValueError(f"Unknown tool: {name}")


class EtsyAgent:
    """Conversational AI agent for managing an Etsy store."""

    def __init__(self, etsy_client: EtsyClient, shop_id: int | None = None):
        self.etsy = etsy_client
        self.shop_id = shop_id
        self.claude = anthropic.Anthropic()
        self.messages: list[dict] = []

        if shop_id:
            # Inject shop context into the first system turn
            self._shop_context = f"\n\nThe user's shop ID is {shop_id}."
        else:
            self._shop_context = ""

    def chat(self, user_message: str) -> str:
        """Send a message and get a response, executing any tool calls."""
        self.messages.append({"role": "user", "content": user_message})

        while True:
            response = self.claude.messages.create(
                model="claude-opus-4-6",
                max_tokens=4096,
                thinking={"type": "adaptive"},
                system=SYSTEM_PROMPT + self._shop_context,
                tools=TOOLS,
                messages=self.messages,
            )

            # Append full content block list to preserve tool_use blocks
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                # Extract the final text response
                for block in response.content:
                    if hasattr(block, "type") and block.type == "text":
                        return block.text
                return ""

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if not (hasattr(block, "type") and block.type == "tool_use"):
                        continue

                    print(f"  [tool] {block.name}({json.dumps(block.input, ensure_ascii=False)[:120]})")
                    try:
                        result = _execute_tool(self.etsy, block.name, dict(block.input))
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result, ensure_ascii=False),
                        })
                    except Exception as exc:
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": f"Error: {exc}",
                            "is_error": True,
                        })

                self.messages.append({"role": "user", "content": tool_results})
                continue

            # Unexpected stop reason — return whatever text we have
            for block in response.content:
                if hasattr(block, "type") and block.type == "text":
                    return block.text
            return ""
