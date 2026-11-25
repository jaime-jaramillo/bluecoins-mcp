from __future__ import annotations

import hmac
import logging

from fastmcp.server.auth import AccessToken, AuthProvider, TokenVerifier
from fastmcp.server.auth.oauth_proxy import OAuthProxy
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.auth.providers.google import GoogleProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier

from bluecoins_mcp.config import Settings

logger = logging.getLogger(__name__)

MIN_BEARER_TOKEN_LENGTH = 32


class AuthConfigError(ValueError):
    """Raised when authentication configuration is missing, weak, or inconsistent."""


class ConstantTimeBearerVerifier(TokenVerifier):
    """Constant-time static Bearer token verifier supporting multiple rotation tokens."""

    def __init__(self, tokens: list[str], min_length: int = MIN_BEARER_TOKEN_LENGTH) -> None:
        super().__init__()
        if not tokens:
            raise AuthConfigError("AUTH_MODE=bearer requires non-empty MCP_AUTH_TOKENS.")
        for tok in tokens:
            if len(tok) < min_length:
                raise AuthConfigError(
                    f"Every token in MCP_AUTH_TOKENS must be at least {min_length} characters long."
                )
        self._tokens = list(tokens)

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token:
            return None
        matched_index: int | None = None
        for idx, expected in enumerate(self._tokens, start=1):
            if hmac.compare_digest(token, expected):
                matched_index = idx
        if matched_index is None:
            return None
        return AccessToken(
            token=token,
            client_id=f"bearer-client-{matched_index}",
            scopes=["read"],
        )


class AllowlistedTokenVerifier(TokenVerifier):
    """Wraps an upstream TokenVerifier and enforces a single-owner identity allowlist."""

    def __init__(self, inner: TokenVerifier, allowed_identities: set[str]) -> None:
        super().__init__()
        if not allowed_identities:
            raise AuthConfigError("AUTH_MODE=oauth requires non-empty OAUTH_ALLOWED_IDENTITIES.")
        self._inner = inner
        self._allowed = {ident.lower() for ident in allowed_identities}

    async def verify_token(self, token: str) -> AccessToken | None:
        access = await self._inner.verify_token(token)
        if access is None:
            return None
        claims = getattr(access, "claims", None) or {}
        candidates = {
            str(claims.get(key)).lower()
            for key in ("email", "sub", "login", "preferred_username")
            if claims.get(key) is not None
        }
        if access.client_id:
            candidates.add(access.client_id.lower())
        if candidates & self._allowed:
            return access
        logger.warning("Rejected authenticated OAuth user not in OAUTH_ALLOWED_IDENTITIES")
        return None


def _build_oauth_provider(settings: Settings) -> AuthProvider:
    allowed = settings.parsed_oauth_allowed_identities
    if not allowed:
        raise AuthConfigError("AUTH_MODE=oauth requires non-empty OAUTH_ALLOWED_IDENTITIES.")
    if not settings.oauth_provider:
        raise AuthConfigError("AUTH_MODE=oauth requires OAUTH_PROVIDER (github, google, or oidc).")
    if (
        not settings.oauth_client_id
        or not settings.oauth_client_secret
        or not settings.oauth_base_url
    ):
        raise AuthConfigError(
            "AUTH_MODE=oauth requires OAUTH_CLIENT_ID, OAUTH_CLIENT_SECRET, and OAUTH_BASE_URL."
        )

    if settings.oauth_provider == "google":
        provider: OAuthProxy = GoogleProvider(
            client_id=settings.oauth_client_id,
            client_secret=settings.oauth_client_secret,
            base_url=settings.oauth_base_url,
            required_scopes=[
                "openid",
                "https://www.googleapis.com/auth/userinfo.email",
            ],
        )
    elif settings.oauth_provider == "github":
        provider = GitHubProvider(
            client_id=settings.oauth_client_id,
            client_secret=settings.oauth_client_secret,
            base_url=settings.oauth_base_url,
        )
    elif settings.oauth_provider == "oidc":
        if (
            not settings.oauth_authorize_url
            or not settings.oauth_token_url
            or not settings.oauth_jwks_uri
            or not settings.oauth_issuer
        ):
            raise AuthConfigError(
                "OAUTH_PROVIDER=oidc requires OAUTH_AUTHORIZE_URL, OAUTH_TOKEN_URL, "
                "OAUTH_JWKS_URI, and OAUTH_ISSUER."
            )
        jwt_verifier = JWTVerifier(
            jwks_uri=settings.oauth_jwks_uri,
            issuer=settings.oauth_issuer,
            audience=settings.oauth_client_id,
        )
        return OAuthProxy(
            upstream_authorization_endpoint=settings.oauth_authorize_url,
            upstream_token_endpoint=settings.oauth_token_url,
            upstream_client_id=settings.oauth_client_id,
            upstream_client_secret=settings.oauth_client_secret,
            token_verifier=AllowlistedTokenVerifier(jwt_verifier, allowed),
            base_url=settings.oauth_base_url,
        )
    else:  # pragma: no cover
        raise AuthConfigError(f"Unsupported OAUTH_PROVIDER: {settings.oauth_provider}")

    inner_verifier = getattr(provider, "_token_validator", None) or getattr(
        provider, "token_verifier", None
    )
    if isinstance(inner_verifier, TokenVerifier):
        wrapped = AllowlistedTokenVerifier(inner_verifier, allowed)
        if hasattr(provider, "_token_validator"):
            provider._token_validator = wrapped
        elif hasattr(provider, "token_verifier"):
            provider.token_verifier = wrapped
    return provider


def build_auth_provider(settings: Settings) -> AuthProvider | None:
    """Create the configured FastMCP AuthProvider, failing closed by default."""
    if settings.auth_mode == "bearer":
        return ConstantTimeBearerVerifier(settings.parsed_auth_tokens)
    if settings.auth_mode == "oauth":
        return _build_oauth_provider(settings)
    if settings.auth_mode == "none":
        if not settings.allow_unauthenticated:
            raise AuthConfigError(
                "AUTH_MODE=none is disabled by default. Set ALLOW_UNAUTHENTICATED=true "
                "for local development only."
            )
        logger.warning("Running Bluecoins MCP server WITHOUT authentication (local dev mode)")
        return None
    raise AuthConfigError(f"Unsupported AUTH_MODE: {settings.auth_mode}")
