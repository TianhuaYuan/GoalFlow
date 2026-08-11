from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from uuid import uuid4

from core.config import settings
from core.security import decode_access_token
from core.actor import ActorContext, set_workspace


class ActorMiddleware(BaseHTTPMiddleware):
    """Attach a verified actor and enforce auth in private Web mode."""

    async def dispatch(self, request: Request, call_next):
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            claims = decode_access_token(auth[7:].strip())
            if claims:
                request.state.actor = ActorContext(
                    user_id=int(claims["sub"]),
                    workspace_id=int(claims["workspace_id"]),
                    role=str(claims.get("role", "member")),
                )

        actor = getattr(request.state, "actor", None)
        workspace_token = set_workspace(actor.workspace_id if actor else 1)
        try:
            if settings.app_env == "web_private":
                public_paths = {
                    "/api/health",
                    "/api/auth/bootstrap",
                    "/api/auth/login",
                    "/api/auth/refresh",
                    "/docs",
                    "/openapi.json",
                    "/redoc",
                }
                if request.url.path not in public_paths and not actor:
                    return JSONResponse({"message": "authentication required"}, status_code=401)
            return await call_next(request)
        finally:
            from core.actor import current_workspace_id

            current_workspace_id.reset(workspace_token)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Permissions-Policy", "microphone=(self), camera=()")
        response.headers.setdefault("X-Request-ID", request.headers.get("X-Request-ID", str(uuid4())))
        if settings.app_env == "web_private":
            response.headers.setdefault("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'self'")
        return response
