from __future__ import annotations

import pytest
from fastmcp.server.auth import AccessToken, TokenVerifier

from bluecoins_mcp.auth import (
    AllowlistedTokenVerifier,
    AuthConfigError,
    ConstantTimeBearerVerifier,
    build_auth_provider,
)
from bluecoins_mcp.config import Settings


class _StubVerifier(TokenVerifier):
    def __init__(self, token_map: dict[str, AccessToken]) -> None:
        super().__init__()
        self._map = token_map

    async def verify_token(self, token: str) -> AccessToken | None:
        return self._map.get(token)


async def test_bearer_verifier_accepts_rotated_tokens_and_rejects_bad() -> None:
    tok1 = "x" * 32
    tok2 = "y" * 40
    verifier = ConstantTimeBearerVerifier([tok1, tok2])

    valid1 = await verifier.verify_token(tok1)
    valid2 = await verifier.verify_token(tok2)
    invalid = await verifier.verify_token("z" * 32)

    assert valid1 is not None and valid1.client_id == "bearer-client-1"
    assert valid2 is not None and valid2.client_id == "bearer-client-2"
    assert invalid is None


def test_bearer_fail_closed_on_missing_or_short_tokens() -> None:
    with pytest.raises(AuthConfigError, match="MCP_AUTH_TOKENS"):
        build_auth_provider(Settings(auth_mode="bearer", mcp_auth_tokens=""))

    with pytest.raises(AuthConfigError, match="at least 32"):
        build_auth_provider(Settings(auth_mode="bearer", mcp_auth_tokens="too-short"))


def test_none_mode_requires_explicit_opt_in() -> None:
    with pytest.raises(AuthConfigError, match="ALLOW_UNAUTHENTICATED"):
        build_auth_provider(Settings(auth_mode="none", allow_unauthenticated=False))

    assert build_auth_provider(Settings(auth_mode="none", allow_unauthenticated=True)) is None


async def test_oauth_allowlist_permits_only_configured_owner() -> None:
    owner = AccessToken(
        token="t-owner",
        client_id="oauth",
        scopes=["openid"],
        claims={"email": "Owner@Example.com", "sub": "111"},
    )
    stranger = AccessToken(
        token="t-stranger",
        client_id="oauth",
        scopes=["openid"],
        claims={"email": "stranger@example.com", "sub": "222"},
    )
    wrapped = AllowlistedTokenVerifier(
        inner=_StubVerifier({"t-owner": owner, "t-stranger": stranger}),
        allowed_identities={"owner@example.com"},
    )
    assert await wrapped.verify_token("t-owner") is not None
    assert await wrapped.verify_token("t-stranger") is None
    assert await wrapped.verify_token("missing") is None


def test_oauth_mode_requires_allowlist_and_provider_config() -> None:
    with pytest.raises(AuthConfigError, match="OAUTH_ALLOWED_IDENTITIES"):
        build_auth_provider(
            Settings(
                auth_mode="oauth",
                oauth_provider="google",
                oauth_client_id="cid",
                oauth_client_secret="csec",
                oauth_base_url="https://mcp.example.com",
                oauth_allowed_identities="",
            )
        )
