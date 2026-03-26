"""Etsy OAuth2 authentication with PKCE."""

import base64
import hashlib
import json
import os
import secrets
import threading
import webbrowser
from urllib.parse import urlencode

import requests
from flask import Flask, request


ETSY_AUTH_URL = "https://www.etsy.com/oauth/connect"
ETSY_TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"


def _generate_pkce_pair() -> tuple[str, str]:
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return code_verifier, code_challenge


def get_authorization_url(api_key: str, redirect_uri: str, scopes: list[str]) -> tuple[str, str, str]:
    """Return (auth_url, state, code_verifier) for the OAuth2 PKCE flow."""
    state = secrets.token_urlsafe(16)
    code_verifier, code_challenge = _generate_pkce_pair()

    params = {
        "response_type": "code",
        "client_id": api_key,
        "redirect_uri": redirect_uri,
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{ETSY_AUTH_URL}?{urlencode(params)}", state, code_verifier


def exchange_code_for_token(
    api_key: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> dict:
    """Exchange authorization code for access/refresh tokens."""
    resp = requests.post(
        ETSY_TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "client_id": api_key,
            "redirect_uri": redirect_uri,
            "code": code,
            "code_verifier": code_verifier,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def refresh_access_token(api_key: str, refresh_token: str) -> dict:
    """Refresh an expired access token."""
    resp = requests.post(
        ETSY_TOKEN_URL,
        data={
            "grant_type": "refresh_token",
            "client_id": api_key,
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def run_oauth_flow(api_key: str, redirect_uri: str, scopes: list[str]) -> dict:
    """
    Run the full OAuth2 PKCE flow interactively.

    Opens the browser, starts a local callback server, and returns the token dict.
    """
    port = int(redirect_uri.split(":")[-1].split("/")[0])
    auth_url, expected_state, code_verifier = get_authorization_url(api_key, redirect_uri, scopes)

    result: dict = {}
    server_ready = threading.Event()
    auth_complete = threading.Event()

    app = Flask(__name__)
    log = app.logger

    @app.route("/callback")
    def callback():
        error = request.args.get("error")
        if error:
            result["error"] = error
            auth_complete.set()
            return f"Auth error: {error}", 400

        state = request.args.get("state")
        if state != expected_state:
            result["error"] = "State mismatch"
            auth_complete.set()
            return "State mismatch", 400

        code = request.args.get("code")
        tokens = exchange_code_for_token(api_key, redirect_uri, code, code_verifier)
        result.update(tokens)
        auth_complete.set()
        return "<h2>Authorization successful! You can close this tab.</h2>"

    def run_server():
        import logging
        log = logging.getLogger("werkzeug")
        log.setLevel(logging.ERROR)
        server_ready.set()
        app.run(port=port, debug=False, use_reloader=False)

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    server_ready.wait()

    print(f"\nOpening browser for Etsy authorization...")
    print(f"If browser does not open, visit:\n  {auth_url}\n")
    webbrowser.open(auth_url)

    auth_complete.wait(timeout=300)

    if "error" in result:
        raise RuntimeError(f"OAuth error: {result['error']}")
    if not result:
        raise RuntimeError("OAuth timed out — no response received within 5 minutes.")

    return result
