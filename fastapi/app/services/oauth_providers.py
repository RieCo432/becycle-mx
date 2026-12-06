# #514: third-party (social) sign-in for clients.
#
# Standard OAuth 2.0 authorization-code flow (O-2): the browser is
# redirected to the provider's authorize URL, the provider redirects back to
# this API's callback with a short-lived `code`, and this module exchanges
# that code for the provider's verified user. Google and Microsoft bind the
# exchange with PKCE; Facebook's exchange is bound to the app secret instead
# (Meta's PKCE/OIDC variant is still marked "in testing" — not something to
# build production sign-in on). Only a provider-VERIFIED email is ever
# accepted (O-4); the provider's long-lived token is discarded after the
# provider's user is resolved (O-9).
#
# Google, Microsoft and Facebook ship in this pass (per the #514 decision);
# the registry is shaped so more providers can be added by subclassing
# Provider and appending to PROVIDERS — the flow around it (state, PKCE,
# identity mapping, token issuance) is provider-agnostic.
#
# Provider credentials come from the environment (AUTH_<PROVIDER>_*), never
# from code (O-6/O-9), and a provider is only live when it is BOTH enabled
# AND fully configured.

import base64
import hashlib
import json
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


def _decode_jwt_payload(jwt: str) -> dict:
    """Return the JSON payload of a JWT (header.payload.signature) without
    verifying its signature. The id_token this reads came straight from the
    provider's trusted token endpoint in response to our PKCE-bound code
    exchange, so decoding its claims is safe — the same trust model as reading
    Google's userinfo response (we never relay a client-supplied token)."""
    parts = jwt.split(".")
    if len(parts) != 3:
        raise ValueError("malformed id_token")
    # base64url-encoded with the padding stripped — restore it before decoding
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))


class MicrosoftProvider(Provider):
    key = "microsoft"
    name = "Microsoft"
    # The "common" tenant serves both personal Microsoft accounts
    # (Outlook/Hotmail/Live) and work/school (Entra) accounts — v2.0 endpoints.
    # Which of the two we accept is decided in fetch_verified_user (O-4).
    auth_url = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
    token_url = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
    # openid → an id_token; profile → the name claims; email → the email
    # claim. (Unlike Google there is no /userinfo call — the id_token is read
    # from the token response, which Microsoft recommends over UserInfo.)
    scopes = "openid profile email"

    # The fixed directory that holds every personal Microsoft account — its id
    # appears as the token's `tid` (and inside the `iss` URL). A token from
    # this directory is a personal account, whose email is verified by
    # Microsoft; anything else is a work/school account and must instead carry
    # the xms_edov attestation (see fetch_verified_user, O-4).
    consumer_tenant = "9188040d-6c67-4c5b-b112-36a304b66dad"

    # read at import, consistent with the rest of the codebase (auth.py, db.py)
    client_id = os.environ.get("AUTH_MICROSOFT_CLIENT_ID", "")
    client_secret = os.environ.get("AUTH_MICROSOFT_CLIENT_SECRET", "")
    redirect_uri = os.environ.get("AUTH_MICROSOFT_REDIRECT_URI", "")

    @property
    def enabled(self) -> bool:
        return _truthy(os.environ.get("AUTH_MICROSOFT_ENABLED")) and \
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
            id_token = token_response.json().get("id_token")
        except (requests.RequestException, ValueError) as e:
            raise ProviderAuthError("Could not complete the sign-in with Microsoft. Please try again.") from e

        if not id_token:
            raise ProviderAuthError("Could not complete the sign-in with Microsoft. Please try again.")

        try:
            # the provider's user record (the app's "User" is a staff
            # account — deliberately not called that here)
            provider_user = _decode_jwt_payload(id_token)
        except (ValueError, json.JSONDecodeError) as e:
            raise ProviderAuthError("Could not read your Microsoft profile. Please try again.") from e

        # O-4: the email must be a genuine, deliverable mailbox. Microsoft
        # guarantees that two ways:
        #   - a personal (consumer) account — the email IS the account, verified
        #     by Microsoft (these carry no separate email_verified claim);
        #   - a work/school account whose email domain is attested as owned by
        #     the org via the xms_edov claim (a real org mailbox, not a guest or
        #     arbitrary address).
        # A work/school email without that attestation is not accepted. Both
        # kinds reach us here because the "common" tenant serves both — a
        # personal account still reports the consumer tid/iss.
        iss = (provider_user.get("iss") or "").strip()
        tid = (provider_user.get("tid") or "").strip()
        is_consumer = (tid == self.consumer_tenant or self.consumer_tenant in iss)
        email_domain_owned = provider_user.get("xms_edov") in (True, "true", "True")
        if not (is_consumer or email_domain_owned):
            raise ProviderAuthError("That Microsoft account cannot be used to sign in.")

        email = (provider_user.get("email") or "").strip().lower()
        if not email:
            raise ProviderAuthError("Your Microsoft account has no email address, so it cannot be used to sign in.")

        # clients.firstName / clients.lastName are NOT NULL, so best-effort a
        # full name from the profile; fall back to the email's local part so a
        # first-time login can always create a client (O-5).
        name_parts = (provider_user.get("name") or "").strip().split()
        first_name = (provider_user.get("given_name") or "").strip() or \
            (name_parts[0] if name_parts else "") or email.split("@")[0]
        last_name = (provider_user.get("family_name") or "").strip() or \
            (name_parts[-1] if len(name_parts) > 1 else "") or email.split("@")[0]

        return {
            "provider_user_id": str(provider_user.get("sub") or email),
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
        }


class FacebookProvider(Provider):
    key = "facebook"
    name = "Facebook"
    # Meta's stable web login flow: authorization code + app secret. The
    # OIDC/PKCE variant exists but is still marked "in testing" by Meta, so
    # the exchange below is bound to the app secret (the code_verifier the
    # base flow hands us is deliberately unused here).
    # Pinned API version (the current Meta docs); Graph 307s stale pins to
    # the latest, so a missed bump degrades gracefully rather than breaking.
    api_version = "v27.0"
    auth_url = "https://www.facebook.com/" + api_version + "/dialog/oauth"
    token_url = "https://graph.facebook.com/" + api_version + "/oauth/access_token"
    me_url = "https://graph.facebook.com/" + api_version + "/me"
    # public_profile (id, name, first/last name) is granted automatically;
    # email is the only extra permission, and it is in Meta's
    # "no review required" category.
    scopes = "email"

    # read at import, consistent with the rest of the codebase (auth.py, db.py)
    client_id = os.environ.get("AUTH_FACEBOOK_CLIENT_ID", "")
    client_secret = os.environ.get("AUTH_FACEBOOK_CLIENT_SECRET", "")
    redirect_uri = os.environ.get("AUTH_FACEBOOK_REDIRECT_URI", "")

    @property
    def enabled(self) -> bool:
        return _truthy(os.environ.get("AUTH_FACEBOOK_ENABLED")) and \
            bool(self.client_id and self.client_secret and self.redirect_uri)

    def authorize_url(self, redirect_uri: str, state: str, code_challenge: str) -> str:
        # code_challenge deliberately omitted: Meta only honours it in the
        # OIDC/PKCE variant, which this provider does not use.
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": self.scopes,
            "state": state,
        }
        return f"{self.auth_url}?{urlencode(params)}"

    def fetch_verified_user(self, code: str, redirect_uri: str, code_verifier: str) -> dict:
        # code_verifier unused — this flow's exchange is bound to the app secret.
        # Meta's token endpoint is a GET (its documented shape), not a POST.
        try:
            token_response = requests.get(
                self.token_url,
                params={
                    "client_id": self.client_id,
                    "redirect_uri": redirect_uri,
                    "client_secret": self.client_secret,
                    "code": code,
                },
                timeout=15
            )
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
        except (requests.RequestException, ValueError) as e:
            raise ProviderAuthError("Could not complete the sign-in with Facebook. Please try again.") from e

        if not access_token:
            raise ProviderAuthError("Could not complete the sign-in with Facebook. Please try again.")

        try:
            me_response = requests.get(
                self.me_url,
                params={
                    "fields": "id,name,email,first_name,last_name",
                    "access_token": access_token,
                },
                timeout=15
            )
            me_response.raise_for_status()
            # the provider's user record (the app's "User" is a staff
            # account — deliberately not called that here)
            provider_user = me_response.json()
        except (requests.RequestException, ValueError) as e:
            raise ProviderAuthError("Could not read your Facebook profile. Please try again.") from e

        email = (provider_user.get("email") or "").strip().lower()
        # O-4: there is no email_verified flag here — Meta never returns the
        # `email` field unless the address is valid/verified on the account
        # ("this field will not be returned if no valid email address is
        # available"), so the field's presence IS the verification.
        if not email:
            raise ProviderAuthError("Your Facebook account has no email address, so it cannot be used to sign in.")

        # clients.firstName / clients.lastName are NOT NULL, so best-effort a
        # full name from the profile; fall back to the email's local part so a
        # first-time login can always create a client (O-5).
        name_parts = (provider_user.get("name") or "").strip().split()
        first_name = (provider_user.get("first_name") or "").strip() or \
            (name_parts[0] if name_parts else "") or email.split("@")[0]
        last_name = (provider_user.get("last_name") or "").strip() or \
            (name_parts[-1] if len(name_parts) > 1 else "") or email.split("@")[0]

        return {
            # the app-scoped user id — stable per (app, person) and the right
            # identity key, since a profile email can change
            "provider_user_id": str(provider_user.get("id") or email),
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
        }


# The registry — add more providers here as they are implemented.
PROVIDERS: list[Provider] = [GoogleProvider(), MicrosoftProvider(), FacebookProvider()]


def enabled_providers() -> list[dict]:
    """The providers currently enabled for this org (O-6): only these are
    advertised to the frontend, which renders one button per entry."""
    return [{"provider": provider.key, "name": provider.name} for provider in PROVIDERS if provider.enabled]


def get_provider(key: str) -> Provider | None:
    """Look up an enabled provider by url key; None if unknown or disabled."""
    return next((provider for provider in PROVIDERS if provider.key == key and provider.enabled), None)
