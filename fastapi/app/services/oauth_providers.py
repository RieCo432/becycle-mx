# #514: third-party (social) sign-in for clients.
#
# Standard OAuth 2.0 authorization-code flow with PKCE (O-2): the browser is
# redirected to the provider's authorize URL, the provider redirects back to
# this API's callback with a short-lived `code`, and this module exchanges
# that code (plus the PKCE code verifier) for the provider's verified user.
# Only a provider-VERIFIED email is ever accepted (O-4); the provider's
# long-lived token is discarded after the provider's user is resolved (O-9).
#
# Google ships in this pass (per the #514 decision); the registry is shaped
# so Apple (and other providers) can be added by subclassing Provider and
# appending to PROVIDERS — the flow around it (state, PKCE, identity mapping,
# token issuance) is provider-agnostic.
#
# Provider credentials come from the environment (AUTH_<PROVIDER>_*), never
# from code (O-6/O-9), and a provider is only live when it is BOTH enabled
# AND fully configured.

import base64
import hashlib
import os
import secrets
from urllib.parse import urlencode

import requests


class ProviderAuthError(Exception):
    """A provider-side failure. The message is safe to surface to the client
    (no secrets, no internals) and is what the login page shows."""


def generate_pkce_pair() -> tuple[str, str]:
    """Return a (code_verifier, code_challenge) PKCE pair (S256 method)."""
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return code_verifier, code_challenge


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


class Provider:
    """Base class for a third-party sign-in provider."""

    key: str = ""       # url slug, e.g. "google"
    name: str = ""      # display name, e.g. "Google"
    auth_url: str = ""  # the provider's authorize endpoint
    scopes: str = "openid email profile"

    @property
    def enabled(self) -> bool:
        """A provider is live only when explicitly enabled AND fully configured (O-6)."""
        return False

    def authorize_url(self, redirect_uri: str, state: str, code_challenge: str) -> str:
        raise NotImplementedError

    def fetch_verified_user(self, code: str, redirect_uri: str, code_verifier: str) -> dict:
        """Exchange the authorization code and resolve the provider's user.

        Returns a dict with keys: provider_user_id, email, first_name,
        last_name. Raises ProviderAuthError when the provider's user has no verified
        email (O-4) or the exchange fails.
        """
        raise NotImplementedError


class GoogleProvider(Provider):
    key = "google"
    name = "Google"
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url = "https://oauth2.googleapis.com/token"
    userinfo_url = "https://www.googleapis.com/oauth2/v2/userinfo"
    # classic scope names — the Google authorize endpoint rejects the
    # new-style /auth/userinfo.* URIs (invalid_scope); the console just
    # labels those same entries differently
    scopes = "openid email profile"

    # read at import, consistent with the rest of the codebase (auth.py, db.py)
    client_id = os.environ.get("AUTH_GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("AUTH_GOOGLE_CLIENT_SECRET", "")
    redirect_uri = os.environ.get("AUTH_GOOGLE_REDIRECT_URI", "")

    @property
    def enabled(self) -> bool:
        return _truthy(os.environ.get("AUTH_GOOGLE_ENABLED")) and \
            bool(self.client_id and self.client_secret and self.redirect_uri)

    def authorize_url(self, redirect_uri: str, state: str, code_challenge: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": self.scopes,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "include_grant_scopes": "true",
        }
        return f"{self.auth_url}?{urlencode(params)}"

    def fetch_verified_user(self, code: str, redirect_uri: str, code_verifier: str) -> dict:
        try:
            token_response = requests.post(
                self.token_url,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
                timeout=15
            )
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
        except (requests.RequestException, ValueError) as e:
            raise ProviderAuthError("Could not complete the sign-in with Google. Please try again.") from e

        try:
            userinfo_response = requests.get(
                self.userinfo_url,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15
            )
            userinfo_response.raise_for_status()
            # the provider's user record (the app's "User" is a staff
            # account — deliberately not called that here)
            provider_user = userinfo_response.json()
        except (requests.RequestException, ValueError) as e:
            raise ProviderAuthError("Could not read your Google profile. Please try again.") from e

        email = (provider_user.get("email") or "").strip().lower()
        # the legacy userinfo endpoint names this "verified_email"; the OIDC
        # id_token uses "email_verified" — accept whichever is present
        email_verified = provider_user.get("email_verified", provider_user.get("verified_email"))
        if not email or not email_verified:
            raise ProviderAuthError("Your Google account has no verified email address, so it cannot be used to sign in.")

        # clients.firstName / clients.lastName are NOT NULL, so best-effort a
        # full name from the profile; fall back to the email's local part so a
        # first-time login can always create a client (O-5).
        name_parts = (provider_user.get("name") or "").strip().split()
        first_name = (provider_user.get("given_name") or "").strip() or \
            (name_parts[0] if name_parts else "") or email.split("@")[0]
        last_name = (provider_user.get("family_name") or "").strip() or \
            (name_parts[-1] if len(name_parts) > 1 else "") or email.split("@")[0]

        return {
            "provider_user_id": str(provider_user.get("id") or provider_user.get("sub") or email),
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
        }


# The registry — add Apple (and others) here as they are implemented.
PROVIDERS: list[Provider] = [GoogleProvider()]


def enabled_providers() -> list[dict]:
    """The providers currently enabled for this org (O-6): only these are
    advertised to the frontend, which renders one button per entry."""
    return [{"provider": provider.key, "name": provider.name} for provider in PROVIDERS if provider.enabled]


def get_provider(key: str) -> Provider | None:
    """Look up an enabled provider by url key; None if unknown or disabled."""
    return next((provider for provider in PROVIDERS if provider.key == key and provider.enabled), None)
