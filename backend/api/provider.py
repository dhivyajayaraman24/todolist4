"""Server-side provider adapters for work-account sign-in."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import InvalidTokenError, PyJWKSet

from api.settings import Settings
from api.telemetry import provider_check

SAFE_ERROR_DENIED = "denied"
SAFE_ERROR_UNAVAILABLE = "verification_unavailable"


class ProviderSafeError(Exception):
    """Provider error whose public category is safe to disclose."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True)
class ProviderAuthorization:
    """Provider redirect information for browser federation."""

    redirect_url: str


@dataclass(frozen=True)
class ProviderAccount:
    """Authoritative provider account and membership evidence."""

    provider_name: str
    provider_subject: str
    tenant_id: str | None
    email: str | None
    membership_status: str
    verified_at: datetime


def build_authorization_redirect(
    *,
    settings: Settings,
    state: str,
    nonce: str,
    code_challenge: str,
) -> ProviderAuthorization:
    """Return the provider authorization URL for a pending login."""
    if settings.auth_provider_mode == "simulated":
        _ensure_simulated_allowed(settings)
        status = settings.simulated_provider_status
        code = "simulated-active" if status == "active" else status
        return ProviderAuthorization(
            redirect_url=(
                f"/api/auth/callback?{urlencode({'code': code, 'state': state})}"
            ),
        )
    if settings.auth_provider_mode == "oidc":
        required = (
            settings.auth_authorize_url,
            settings.auth_client_id,
            settings.auth_issuer,
            settings.auth_audience,
        )
        if any(value is None for value in required):
            raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
        query = urlencode(
            {
                "response_type": "code",
                "client_id": settings.auth_client_id,
                "redirect_uri": settings.safe_auth_redirect_uri,
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "audience": settings.auth_audience,
            }
        )
        return ProviderAuthorization(
            redirect_url=f"{settings.auth_authorize_url}?{query}",
        )
    raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)


async def verify_callback(
    *,
    settings: Settings,
    code: str,
    nonce: str,
    code_verifier: str,
) -> ProviderAccount:
    """Validate a provider callback and return membership evidence."""
    with provider_check("callback", settings.auth_provider_name):
        if settings.auth_provider_mode == "simulated":
            _ensure_simulated_allowed(settings)
            return _verify_simulated(settings, code)
        if settings.auth_provider_mode == "oidc":
            return await _verify_oidc(
                settings=settings,
                code=code,
                nonce=nonce,
                code_verifier=code_verifier,
            )
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)


async def verify_membership(
    *,
    settings: Settings,
    provider_name: str,
    provider_subject: str,
) -> ProviderAccount:
    """Recheck active membership for task authorization."""
    with provider_check("membership", provider_name):
        if settings.auth_provider_mode == "simulated":
            _ensure_simulated_allowed(settings)
            return _verify_simulated(settings, "simulated-active")
        if settings.auth_provider_mode == "oidc":
            return await _verify_oidc_membership(
                settings=settings,
                provider_subject=provider_subject,
            )
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)


def pkce_challenge(code_verifier: str) -> str:
    """Return a base64url SHA-256 PKCE challenge."""
    digest = hashlib.sha256(code_verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _verify_simulated(settings: Settings, code: str) -> ProviderAccount:
    if code in {"denied", "rejected", "inactive"}:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    if code != "simulated-active":
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    return ProviderAccount(
        provider_name=settings.auth_provider_name,
        provider_subject=settings.simulated_provider_subject,
        tenant_id=settings.auth_provider_tenant,
        email=settings.simulated_provider_email.strip().lower(),
        membership_status="active",
        verified_at=datetime.now(UTC),
    )


async def _verify_oidc(
    *,
    settings: Settings,
    code: str,
    nonce: str,
    code_verifier: str,
) -> ProviderAccount:
    if (
        settings.auth_token_url is None
        or settings.auth_userinfo_url is None
        or settings.auth_jwks_url is None
        or settings.auth_membership_url is None
    ):
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    timeout = httpx.Timeout(settings.auth_timeout_seconds)
    token_payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.safe_auth_redirect_uri,
        "client_id": settings.auth_client_id,
        "code_verifier": code_verifier,
    }
    if settings.auth_client_secret is not None:
        token_payload["client_secret"] = settings.auth_client_secret
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            token_response = await client.post(
                settings.auth_token_url,
                data=token_payload,
            )
            token_response.raise_for_status()
            token_json = token_response.json()
            access_token = token_json.get("access_token")
            id_token_claims = await _verified_id_token_claims(
                client=client,
                settings=settings,
                nonce=nonce,
                token=str(token_json.get("id_token", "")),
            )
            if not isinstance(access_token, str) or not access_token:
                raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
            user_info = await _request_json(
                client.get(
                    settings.auth_userinfo_url,
                    headers={"Authorization": f"Bearer {access_token}"},
                ),
            )
            subject = _subject_from_claims(id_token_claims, user_info)
            return await _verify_oidc_membership(
                settings=settings,
                provider_subject=subject,
                access_token=access_token,
                email=_email_from_claims(id_token_claims, user_info),
                client=client,
            )
    except ProviderSafeError:
        raise
    except (httpx.HTTPError, InvalidTokenError, ValueError, TypeError) as exc:
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE) from exc


async def _verified_id_token_claims(
    *,
    client: httpx.AsyncClient,
    settings: Settings,
    nonce: str,
    token: str,
) -> dict[str, Any]:
    """Verify the OIDC ID token signature and required claims."""
    if settings.auth_jwks_url is None:
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    jwks_json = await _request_json(client.get(settings.auth_jwks_url))
    try:
        key = _signing_key_for_token(token, jwks_json)
        claims = jwt.decode(
            token,
            key=key,
            algorithms=["RS256", "ES256"],
            audience=settings.auth_client_id or settings.auth_audience,
            issuer=settings.auth_issuer,
            options={"require": ["exp", "iss", "sub"]},
        )
    except InvalidTokenError as exc:
        raise ProviderSafeError(SAFE_ERROR_DENIED) from exc
    if not isinstance(claims, dict):
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    _validate_id_claims(settings, claims, nonce)
    return claims


def _signing_key_for_token(token: str, jwks_json: dict[str, Any]) -> Any:
    header = jwt.get_unverified_header(token)
    token_kid = header.get("kid")
    token_algorithm = header.get("alg")
    if not isinstance(token_kid, str) or token_algorithm not in {
        "RS256",
        "ES256",
    }:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    jwk_set = PyJWKSet.from_dict(jwks_json)
    for key in jwk_set.keys:
        if key.key_id == token_kid:
            if key.algorithm_name != token_algorithm:
                raise ProviderSafeError(SAFE_ERROR_DENIED)
            return key.key
    raise ProviderSafeError(SAFE_ERROR_DENIED)


async def _verify_oidc_membership(
    *,
    settings: Settings,
    provider_subject: str,
    access_token: str | None = None,
    email: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> ProviderAccount:
    """Call the configured authoritative membership status endpoint."""
    if settings.auth_membership_url is None:
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    own_client = client is None
    active_client = client or httpx.AsyncClient(
        timeout=httpx.Timeout(settings.auth_timeout_seconds),
    )
    headers = {"Accept": "application/json"}
    auth = None
    if access_token is not None:
        headers["Authorization"] = f"Bearer {access_token}"
    elif settings.auth_client_id and settings.auth_client_secret:
        auth = (settings.auth_client_id, settings.auth_client_secret)
    else:
        if own_client:
            await active_client.aclose()
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    try:
        response = await active_client.get(
            settings.auth_membership_url,
            params={
                "subject": provider_subject,
                "tenant": settings.auth_provider_tenant,
            },
            headers=headers,
            auth=auth,
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE) from exc
    finally:
        if own_client:
            await active_client.aclose()
    if not isinstance(data, dict):
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    status_value = data.get("status")
    active_value = data.get("active")
    if active_value is False or status_value == "inactive":
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    if active_value is not True and status_value != "active":
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    subject = data.get("sub") or data.get("subject") or provider_subject
    if subject != provider_subject:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    tenant_value = data.get("tenant") or settings.auth_provider_tenant
    member_email = data.get("email") or email
    return ProviderAccount(
        provider_name=settings.auth_provider_name,
        provider_subject=provider_subject,
        tenant_id=str(tenant_value) if tenant_value is not None else None,
        email=member_email if isinstance(member_email, str) else None,
        membership_status="active",
        verified_at=datetime.now(UTC),
    )


async def _request_json(response_request: Any) -> dict[str, Any]:
    response = await response_request
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
    return data


def _subject_from_claims(
    id_claims: dict[str, Any],
    user_info: dict[str, Any],
) -> str:
    subject = user_info.get("sub") or id_claims.get("sub")
    if not isinstance(subject, str) or not subject:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    if (
        user_info.get("sub") is not None
        and user_info.get("sub") != id_claims.get("sub")
    ):
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    return subject


def _email_from_claims(
    id_claims: dict[str, Any],
    user_info: dict[str, Any],
) -> str | None:
    email = user_info.get("email") or id_claims.get("email")
    return email if isinstance(email, str) else None

def _validate_id_claims(
    settings: Settings,
    claims: dict[str, Any],
    nonce: str,
) -> None:
    now = datetime.now(UTC).timestamp()
    if claims.get("iss") != settings.auth_issuer:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    audience = claims.get("aud")
    expected_audience = settings.auth_client_id or settings.auth_audience
    if isinstance(audience, list):
        valid_audience = expected_audience in audience
    else:
        valid_audience = audience == expected_audience
    if not valid_audience:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    if claims.get("nonce") != nonce:
        raise ProviderSafeError(SAFE_ERROR_DENIED)
    expiry = claims.get("exp")
    if not isinstance(expiry, int | float) or expiry <= now:
        raise ProviderSafeError(SAFE_ERROR_DENIED)

def _ensure_simulated_allowed(settings: Settings) -> None:
    if not settings.simulated_provider_allowed:
        raise ProviderSafeError(SAFE_ERROR_UNAVAILABLE)
