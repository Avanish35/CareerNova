from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)
ALGORITHMS = ("ES256", "RS256")


class SupabaseVerifier:
    def __init__(self, project_url: str):
        self.issuer = f"{project_url}/auth/v1"
        self.keys = jwt.PyJWKClient(f"{self.issuer}/.well-known/jwks.json", timeout=3, lifespan=300)

    def verify(self, token: str) -> UUID:
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in ALGORITHMS or not isinstance(header.get("kid"), str):
            raise jwt.InvalidTokenError("Unsupported signing key")
        key = self.keys.get_signing_key(header["kid"])
        if key.algorithm_name != header["alg"]:
            raise jwt.InvalidTokenError("Signing algorithm mismatch")
        claims = jwt.decode(
            token,
            key.key,
            algorithms=ALGORITHMS,
            issuer=self.issuer,
            audience="authenticated",
            options={"require": ["exp", "iat", "iss", "aud", "sub", "role", "session_id"]},
        )
        if claims["role"] != "authenticated" or claims.get("is_anonymous", False) is not False:
            raise jwt.InvalidTokenError("A non-anonymous user session is required")
        UUID(str(claims["session_id"]))
        return UUID(claims["sub"])


def authenticated_subject(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if credentials is not None:
        verifier: SupabaseVerifier | None = request.app.state.verifier
        if verifier is None:
            raise HTTPException(503, "Authentication is not configured")
        try:
            return verifier.verify(credentials.credentials)
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, "Authentication temporarily unavailable") from None
        except (jwt.PyJWTError, ValueError, TypeError):
            pass
    raise HTTPException(401, "Valid sign-in required", headers={"WWW-Authenticate": "Bearer"})
