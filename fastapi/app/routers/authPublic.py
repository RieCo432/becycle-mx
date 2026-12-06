# #514: third-party (social) sign-in for clients — the public OAuth endpoints.
#
# Flow (authorization-code + PKCE, O-2):
#   1. The frontend redirects the browser to /public/auth/{provider}/login.
#   2. We generate `state` + a PKCE pair and stash both in short-lived
#      HttpOnly cookies, then 302 the browser to the provider's authorize URL.
#   3. The provider redirects back to /public/auth/{provider}/callback with a
#      one-time `code` (or `error=...` if the client cancelled — O-7).
#   4. We verify `state` (CSRF), exchange the code with the PKCE verifier,
#      resolve the provider's verified user, map it to a client (registering
#      one on first login, O-5), issue the app's normal Bearer token (O-3),
#      and 302 the browser to the frontend's login callback with the token.
#
# Every failure path — unknown provider, cancellation, bad state, provider
# rejection, provider outage — lands back on the client login page with an
# `oauth_error` code and never leaves a broken or half-created login (O-7).

import os
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi import status
from sqlalchemy.orm import Session

import app.crud as crud
import app.dependencies as dep
import app.schemas as schemas
from app import auth
from app.services.oauth_providers import ProviderAuthError, enabled_providers, generate_pkce_pair, get_provider

public_auth = APIRouter(
    tags=["auth-public"],
    dependencies=[Depends(dep.get_db)],
    responses={404: {"description": "Not Found"}}
)

# One round trip to the provider and back, no more — after that a login is
# stale and should be started again.
OAUTH_COOKIE_MAX_AGE_SECONDS = 600

STATE_COOKIE = "oauth_state"
VERIFIER_COOKIE = "oauth_verifier"
NEXT_URL_COOKIE = "oauth_next_url"


def _is_safe_next_url(next_url: str | None) -> bool:
    # Only same-site relative paths ("/chat", "/appointments/...") — never
    # absolute or protocol-relative URLs (open-redirect risk).
    return bool(next_url) and next_url.startswith("/") and not next_url.startswith("//")


def _frontend_login_url() -> str:
    # Where the client lands after a provider round trip: this org's client
    # login page. An explicit env value wins (local dev, where the frontend
    # and the API live on different hosts); otherwise derive from the org's
    # DOMAIN (the API is served under it, e.g. https://becycle.uk/api/...).
    base = os.environ.get("AUTH_FRONTEND_LOGIN_URL", "").strip().rstrip("/")
    if base:
        return base + "/clients/login"
    return f"https://{os.environ.get('DOMAIN', '')}/clients/login"


def _cookie_kwargs() -> dict:
    return dict(
        httponly=True,
        samesite="lax",
        secure=os.environ.get("PRODUCTION") == "true",
        max_age=OAUTH_COOKIE_MAX_AGE_SECONDS,
        path="/",
    )


def _clear_oauth_cookies(response: RedirectResponse) -> None:
    # mirror the Secure flag used when the cookies were set, so the deletion
    # is honoured by strict browsers in production.
    for cookie in (STATE_COOKIE, VERIFIER_COOKIE, NEXT_URL_COOKIE):
        response.delete_cookie(cookie, path="/", secure=os.environ.get("PRODUCTION") == "true")


def _error_response(error: str, next_url: str | None = None) -> RedirectResponse:
    # O-7: back to the client login page with a code the frontend turns into
    # a clear message. `next_url` is carried through so the client can still
    # get where they were heading after they sign in another way.
    url = f"{_frontend_login_url()}?oauth_error={quote(error, safe='')}"
    if _is_safe_next_url(next_url):
        url += f"&next_url={quote(next_url, safe='')}"
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    _clear_oauth_cookies(response)
    return response


@public_auth.get("/public/auth/providers")
async def list_auth_providers() -> list[schemas.AuthProvider]:
    # O-6: only enabled providers are advertised — the frontend renders one
    # "Login with {provider}" button per entry.
    return enabled_providers()


@public_auth.get("/public/auth/{provider}/login")
async def start_provider_login(
        provider: str,
        next_url: str | None = None):

    spec = get_provider(provider)
    if spec is None:
        return _error_response("provider_unavailable", next_url)

    # O-2: fresh state (CSRF) + PKCE pair per login attempt. The verifier
    # stays server-side (HttpOnly cookie) — only the challenge goes to the
    # provider.
    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = generate_pkce_pair()

    response = RedirectResponse(
        spec.authorize_url(redirect_uri=spec.redirect_uri, state=state, code_challenge=code_challenge),
        status_code=status.HTTP_302_FOUND
    )
    response.set_cookie(STATE_COOKIE, state, **_cookie_kwargs())
    response.set_cookie(VERIFIER_COOKIE, code_verifier, **_cookie_kwargs())
    if _is_safe_next_url(next_url):
        response.set_cookie(NEXT_URL_COOKIE, next_url, **_cookie_kwargs())

    return response


@public_auth.get("/public/auth/{provider}/callback")
async def complete_provider_login(
        provider: str,
        request: Request,
        db: Session = Depends(dep.get_db)):

    spec = get_provider(provider)
    if spec is None:
        return _error_response("provider_unavailable")

    # The provider reports a cancellation (the client pressed back / "no
    # thanks") as ?error=access_denied — O-7: no account created, clean return.
    # Microsoft reports an organisation-level block (the tenant requires admin
    # consent, e.g. a locked-down university) as ?error=interaction_required —
    # surface a message that says what actually happened and what to do
    # instead, rather than the generic "cancelled".
    error = request.query_params.get("error")
    if error:
        if error == "interaction_required":
            return _error_response("org_restricted")
        return _error_response("cancelled")

    code = request.query_params.get("code")
    state = request.query_params.get("state")
    cookie_state = request.cookies.get(STATE_COOKIE)
    code_verifier = request.cookies.get(VERIFIER_COOKIE)

    # O-2: state must round-trip unchanged (CSRF) and we must hold the PKCE
    # verifier we issued for this flow.
    if not code or not state or not cookie_state or state != cookie_state or not code_verifier:
        return _error_response("invalid_state")

    next_url = request.cookies.get(NEXT_URL_COOKIE)
    if not _is_safe_next_url(next_url):
        next_url = None

    try:
        # the provider's verified user (in the app's vocabulary: the person
        # who will be a client) — NOT a models.User (staff)
        provider_user = spec.fetch_verified_user(code=code, redirect_uri=spec.redirect_uri, code_verifier=code_verifier)
    except ProviderAuthError:
        return _error_response("provider_rejected", next_url)
    except Exception:
        # O-7/best-effort: an unexpected provider outage must never strand
        # the client or leave the login in a broken state.
        return _error_response("provider_error", next_url)

    try:
        client = crud.get_or_create_client_for_identity(
            db=db,
            provider=provider,
            provider_user_id=provider_user["provider_user_id"],
            email_address=provider_user["email"],
            first_name=provider_user["first_name"],
            last_name=provider_user["last_name"]
        )
        # O-3: the exact same token shape as a normal login — downstream auth
        # (dependencies.get_current_client) is unaffected.
        access_token = auth.create_access_token(data={
            "sub": str(client.id),
            "participant_id": str(crud.get_or_create_participant(db=db, entity=client).id)
        })
    except Exception:
        return _error_response("server_error", next_url)

    url = f"{_frontend_login_url()}/callback?token={quote(access_token, safe='')}"
    if next_url:
        url += f"&next_url={quote(next_url, safe='')}"

    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    _clear_oauth_cookies(response)
    return response
