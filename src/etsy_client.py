"""Etsy Open API v3 client."""

import os
from typing import Any

import requests

from .auth import refresh_access_token

ETSY_API_BASE = "https://openapi.etsy.com/v3/application"


class EtsyClient:
    def __init__(
        self,
        api_key: str,
        access_token: str,
        refresh_token: str | None = None,
    ):
        self.api_key = api_key
        self.access_token = access_token
        self.refresh_token = refresh_token
        self._session = requests.Session()

    def _headers(self) -> dict:
        return {
            "x-api-key": self.api_key,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{ETSY_API_BASE}{path}"
        headers = self._headers()
        # Remove Content-Type for multipart uploads
        if "files" in kwargs:
            headers.pop("Content-Type", None)

        resp = self._session.request(method, url, headers=headers, timeout=30, **kwargs)

        if resp.status_code == 401 and self.refresh_token:
            tokens = refresh_access_token(self.api_key, self.refresh_token)
            self.access_token = tokens["access_token"]
            if "refresh_token" in tokens:
                self.refresh_token = tokens["refresh_token"]
            resp = self._session.request(method, url, headers=self._headers(), timeout=30, **kwargs)

        resp.raise_for_status()
        if resp.status_code == 204 or not resp.content:
            return {}
        return resp.json()

    # ── User ──────────────────────────────────────────────────────────────────

    def get_me(self) -> dict:
        """Return the authenticated user's profile."""
        return self._request("GET", "/users/me")

    # ── Shop ──────────────────────────────────────────────────────────────────

    def get_shop(self, shop_id: int) -> dict:
        """Return shop details by shop_id."""
        return self._request("GET", f"/shops/{shop_id}")

    def get_shop_by_name(self, shop_name: str) -> dict:
        """Find a shop by name."""
        result = self._request("GET", "/shops", params={"shop_name": shop_name})
        results = result.get("results", [])
        if not results:
            raise ValueError(f"No shop found with name '{shop_name}'")
        return results[0]

    def update_shop(self, shop_id: int, **fields) -> dict:
        """Update shop fields (title, announcement, sale_message, etc.)."""
        return self._request("PUT", f"/shops/{shop_id}", json=fields)

    # ── Listings ──────────────────────────────────────────────────────────────

    def create_listing(
        self,
        shop_id: int,
        *,
        title: str,
        description: str,
        price: float,
        quantity: int,
        who_made: str = "i_did",
        when_made: str = "made_to_order",
        taxonomy_id: int = 1,
        tags: list[str] | None = None,
        materials: list[str] | None = None,
        shipping_profile_id: int | None = None,
        type: str = "physical",
    ) -> dict:
        """Create a new draft listing."""
        body: dict = {
            "title": title,
            "description": description,
            "price": price,
            "quantity": quantity,
            "who_made": who_made,
            "when_made": when_made,
            "taxonomy_id": taxonomy_id,
            "type": type,
        }
        if tags:
            body["tags"] = tags[:13]  # Etsy max 13 tags
        if materials:
            body["materials"] = materials[:13]
        if shipping_profile_id:
            body["shipping_profile_id"] = shipping_profile_id

        return self._request("POST", f"/shops/{shop_id}/listings", json=body)

    def get_listings(
        self,
        shop_id: int,
        state: str = "active",
        limit: int = 25,
        offset: int = 0,
    ) -> dict:
        """Return listings for a shop."""
        return self._request(
            "GET",
            f"/shops/{shop_id}/listings",
            params={"state": state, "limit": limit, "offset": offset},
        )

    def get_listing(self, listing_id: int) -> dict:
        """Return a single listing."""
        return self._request("GET", f"/listings/{listing_id}")

    def update_listing(self, shop_id: int, listing_id: int, **fields) -> dict:
        """Update an existing listing."""
        return self._request(
            "PATCH",
            f"/shops/{shop_id}/listings/{listing_id}",
            json=fields,
        )

    def delete_listing(self, shop_id: int, listing_id: int) -> dict:
        """Delete a listing."""
        return self._request("DELETE", f"/shops/{shop_id}/listings/{listing_id}")

    def publish_listing(self, shop_id: int, listing_id: int) -> dict:
        """Change a draft listing state to active."""
        return self.update_listing(shop_id, listing_id, state="active")

    # ── Listing Images ────────────────────────────────────────────────────────

    def get_listing_images(self, shop_id: int, listing_id: int) -> dict:
        """Return images attached to a listing."""
        return self._request(
            "GET", f"/shops/{shop_id}/listings/{listing_id}/images"
        )

    def upload_listing_image(
        self,
        shop_id: int,
        listing_id: int,
        image_path: str,
        rank: int = 1,
    ) -> dict:
        """Upload a local image file to a listing."""
        with open(image_path, "rb") as f:
            files = {"image": (os.path.basename(image_path), f)}
            data = {"rank": rank}
            return self._request(
                "POST",
                f"/shops/{shop_id}/listings/{listing_id}/images",
                files=files,
                data=data,
            )

    # ── Shipping ──────────────────────────────────────────────────────────────

    def get_shipping_profiles(self, shop_id: int) -> dict:
        """Return shipping profiles for a shop."""
        return self._request("GET", f"/shops/{shop_id}/shipping-profiles")

    # ── Receipts (Orders) ─────────────────────────────────────────────────────

    def get_shop_receipts(
        self,
        shop_id: int,
        limit: int = 25,
        offset: int = 0,
        was_paid: bool | None = None,
        was_shipped: bool | None = None,
    ) -> dict:
        """Return orders (receipts) for a shop. Requires transactions_r scope."""
        params: dict = {"limit": limit, "offset": offset}
        if was_paid is not None:
            params["was_paid"] = was_paid
        if was_shipped is not None:
            params["was_shipped"] = was_shipped
        return self._request("GET", f"/shops/{shop_id}/receipts", params=params)

    # ── Taxonomy ──────────────────────────────────────────────────────────────

    def get_seller_taxonomy(self) -> dict:
        """Return Etsy's seller taxonomy (categories)."""
        return self._request("GET", "/seller-taxonomy/nodes")
