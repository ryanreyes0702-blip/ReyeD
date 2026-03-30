"""Daily inspection module for Etsy store health checks."""

import json
from datetime import datetime
from typing import Any

import anthropic

from .etsy_client import EtsyClient


INSPECTION_SYSTEM_PROMPT = """You are an Etsy store performance analyst. You receive daily inspection data about an Etsy shop and provide:
1. A concise summary of the shop's current health
2. Key issues that need immediate attention (prioritized by impact)
3. Actionable recommendations to improve performance

Be specific, practical, and concise. Focus on what matters most for Etsy success:
- Visibility (tags, SEO, listing completeness)
- Revenue (pricing, inventory levels, draft listings)
- Shop credibility (announcement, active listing count)

Format your response with clear sections. Keep the total response under 400 words.
"""


class InspectionResult:
    def __init__(self):
        self.timestamp = datetime.now()
        self.shop_info: dict = {}
        self.active_listings: list[dict] = []
        self.draft_listings: list[dict] = []
        self.inactive_listings: list[dict] = []
        self.orders_summary: dict = {}
        self.issues: list[dict] = []
        self.metrics: dict = {}

    def add_issue(self, severity: str, message: str, listing_id: int | None = None):
        """Add an issue found during inspection. severity: 'high', 'medium', or 'low'."""
        self.issues.append({
            "severity": severity,
            "message": message,
            "listing_id": listing_id,
        })


def _fetch_all_listings(client: EtsyClient, shop_id: int, state: str) -> list[dict]:
    """Fetch all listings for a given state, paginating through results."""
    all_listings: list[dict] = []
    offset = 0
    limit = 100

    while True:
        result = client.get_listings(shop_id, state=state, limit=limit, offset=offset)
        results = result.get("results", [])
        all_listings.extend(results)

        total = result.get("count", 0)
        if offset + limit >= total or not results:
            break
        offset += limit

    return all_listings


def _check_listing(listing: dict) -> list[dict]:
    """Return issues found for a single listing."""
    issues = []
    title = listing.get("title", "Untitled")[:60]
    listing_id = listing.get("listing_id")
    tags = listing.get("tags", [])
    quantity = listing.get("quantity", 0)

    if len(tags) == 0:
        issues.append({
            "severity": "high",
            "message": f"'{title}' has no tags — severely hurts search visibility.",
            "listing_id": listing_id,
        })
    elif len(tags) < 7:
        issues.append({
            "severity": "medium",
            "message": f"'{title}' has only {len(tags)} tag(s). Use all 13 for best reach.",
            "listing_id": listing_id,
        })

    if quantity == 0:
        issues.append({
            "severity": "high",
            "message": f"'{title}' is active but sold out (quantity=0). Restock or deactivate.",
            "listing_id": listing_id,
        })
    elif 1 <= quantity <= 2:
        issues.append({
            "severity": "medium",
            "message": f"'{title}' is low stock (quantity={quantity}). Consider restocking soon.",
            "listing_id": listing_id,
        })

    return issues


def run_inspection(client: EtsyClient, shop_id: int) -> InspectionResult:
    """Run a comprehensive daily inspection of the Etsy store."""
    result = InspectionResult()

    print("  [1/4] Fetching shop info...")
    result.shop_info = client.get_shop(shop_id)

    announcement = result.shop_info.get("announcement", "") or ""
    if len(announcement.strip()) < 20:
        result.add_issue(
            "medium",
            "Shop announcement is missing or very short. A welcoming announcement builds buyer trust.",
        )

    print("  [2/4] Fetching active listings...")
    result.active_listings = _fetch_all_listings(client, shop_id, "active")

    print("  [3/4] Fetching draft listings...")
    result.draft_listings = _fetch_all_listings(client, shop_id, "draft")

    print("  [4/5] Fetching inactive listings...")
    result.inactive_listings = _fetch_all_listings(client, shop_id, "inactive")

    print("  [5/5] Fetching recent orders...")
    try:
        receipts_data = client.get_shop_receipts(shop_id, limit=25, was_paid=True, was_shipped=False)
        unshipped = receipts_data.get("results", [])
        result.orders_summary = {
            "unshipped_paid_orders": len(unshipped),
            "receipt_ids": [r.get("receipt_id") for r in unshipped[:5]],
        }
        if unshipped:
            result.add_issue(
                "high",
                f"{len(unshipped)} paid order(s) have not been shipped yet. Ship them promptly to avoid disputes.",
            )
    except Exception:
        # transactions_r scope may not be granted — skip silently
        result.orders_summary = {"unshipped_paid_orders": "unavailable (requires transactions_r scope)"}

    # Analyze each active listing
    listings_no_tags = 0
    listings_few_tags = 0
    listings_sold_out = 0
    listings_low_stock = 0

    for listing in result.active_listings:
        for issue in _check_listing(listing):
            result.add_issue(issue["severity"], issue["message"], issue["listing_id"])

        tags = listing.get("tags", [])
        quantity = listing.get("quantity", 0)
        if len(tags) == 0:
            listings_no_tags += 1
        elif len(tags) < 7:
            listings_few_tags += 1
        if quantity == 0:
            listings_sold_out += 1
        elif 1 <= quantity <= 2:
            listings_low_stock += 1

    # Draft listings need publishing
    if result.draft_listings:
        result.add_issue(
            "low",
            f"{len(result.draft_listings)} draft listing(s) are unpublished. Publish them to generate sales.",
        )

    # Inactive listings are invisible
    if result.inactive_listings:
        result.add_issue(
            "low",
            f"{len(result.inactive_listings)} listing(s) are inactive. Reactivate or delete them.",
        )

    # No active listings at all
    if len(result.active_listings) == 0:
        result.add_issue("high", "Shop has no active listings — it cannot generate any sales.")

    result.metrics = {
        "active_listings": len(result.active_listings),
        "draft_listings": len(result.draft_listings),
        "inactive_listings": len(result.inactive_listings),
        "listings_no_tags": listings_no_tags,
        "listings_few_tags": listings_few_tags,
        "listings_sold_out": listings_sold_out,
        "listings_low_stock": listings_low_stock,
        "issues_high": sum(1 for i in result.issues if i["severity"] == "high"),
        "issues_medium": sum(1 for i in result.issues if i["severity"] == "medium"),
        "issues_low": sum(1 for i in result.issues if i["severity"] == "low"),
    }

    return result


def get_ai_insights(result: InspectionResult, claude: anthropic.Anthropic) -> str:
    """Use Claude to generate actionable insights from the inspection data."""
    shop_name = result.shop_info.get("shop_name", "Unknown")

    def _listing_summary(listing: dict) -> dict:
        price = listing.get("price", {})
        if isinstance(price, dict):
            price_val = price.get("amount", 0) / max(price.get("divisor", 100), 1)
        else:
            price_val = price
        return {
            "title": listing.get("title", "")[:80],
            "price": round(price_val, 2),
            "quantity": listing.get("quantity", 0),
            "tags": listing.get("tags", []),
            "views": listing.get("views", 0),
            "num_favorers": listing.get("num_favorers", 0),
        }

    inspection_data = {
        "shop_name": shop_name,
        "announcement_length": len((result.shop_info.get("announcement") or "").strip()),
        "metrics": result.metrics,
        "orders_summary": result.orders_summary,
        "issues": result.issues,
        "top_active_listings": [_listing_summary(l) for l in result.active_listings[:10]],
    }

    response = claude.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        system=INSPECTION_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Here is today's inspection data for Etsy shop '{shop_name}':\n\n"
                    f"{json.dumps(inspection_data, indent=2)}\n\n"
                    "Provide your analysis and top recommendations."
                ),
            }
        ],
    )

    return response.content[0].text if response.content else ""


def _severity_label(severity: str) -> str:
    return {"high": "[HIGH]  ", "medium": "[MEDIUM]", "low": "[LOW]   "}.get(severity, severity)


def print_report(result: InspectionResult, ai_insights: str = "") -> None:
    """Print a formatted inspection report to stdout."""
    sep = "=" * 65
    thin = "-" * 65
    shop_name = result.shop_info.get("shop_name", "Unknown Shop")
    ts = result.timestamp.strftime("%Y-%m-%d %H:%M")

    print(f"\n{sep}")
    print(f"  DAILY INSPECTION REPORT")
    print(f"  Shop : {shop_name}")
    print(f"  Date : {ts}")
    print(sep)

    m = result.metrics
    unshipped = result.orders_summary.get("unshipped_paid_orders", "n/a")
    print("\n  OVERVIEW")
    print(f"    Active listings         : {m['active_listings']}")
    print(f"    Draft listings          : {m['draft_listings']}")
    print(f"    Inactive listings       : {m['inactive_listings']}")
    print(f"    Unshipped paid orders   : {unshipped}")
    print(f"\n    Issues found            : {m['issues_high']} high | {m['issues_medium']} medium | {m['issues_low']} low")

    print(f"\n{thin}")
    print("  ISSUES")
    print()

    if not result.issues:
        print("    No issues found. Shop looks healthy!")
    else:
        for severity in ("high", "medium", "low"):
            group = [i for i in result.issues if i["severity"] == severity]
            if not group:
                continue
            for issue in group:
                label = _severity_label(severity)
                suffix = f" (listing {issue['listing_id']})" if issue.get("listing_id") else ""
                print(f"    {label}  {issue['message']}{suffix}")
        print()

    if ai_insights:
        print(f"{thin}")
        print("  AI INSIGHTS & RECOMMENDATIONS")
        print()
        for line in ai_insights.splitlines():
            print(f"    {line}")
        print()

    print(sep)
    print()
