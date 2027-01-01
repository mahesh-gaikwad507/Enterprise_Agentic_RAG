"""Phase 1 API: verified identity, safe errors, gateway pass-through. No RAG yet."""
import asyncio
import hashlib
import json
import logging
import time
import uuid

import httpx
import jwt
import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings
from starlette.exceptions import HTTPException

from app import answering, db, documents, tracing, vectors


class Settings(BaseSettings):
    keycloak_issuer: str = "http://localhost:8080/realms/rag"
    keycloak_audience: str = "rag-api"
    keycloak_jwks_url: str = "http://keycloak:8080/realms/rag/protocol/openid-connect/certs"
    litellm_base_url: str = "http://gateway:4000"
    litellm_master_key: SecretStr = SecretStr("")
    model_alias: str = "chat-default"
    model_timeout_seconds: float = 30
    max_chat_input_chars: int = 4000
    max_chat_output_tokens: int = 512
    database_url: SecretStr = SecretStr("")
    file_root: str = "/data/files"
    max_upload_bytes: int = 20 * 1024 * 1024


settings = Settings()
log = logging.getLogger("rag")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler())


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


def error(request: Request, status: int, code: str, message: str, retryable: bool = False):
    rid = request.state.request_id
    body = {"code": code, "message": message, "request_id": rid, "retryable": retryable}
    return JSONResponse({"error": body}, status, headers={"X-Request-ID": rid})


app = FastAPI(title="Secure HR knowledge assistant (prototype)", version="0.1.0")


@app.middleware("http")
async def request_context(request: Request, call_next):
    request.state.request_id = str(uuid.uuid4())
    start = time.monotonic()
    try:
        with tracing.span("http.request", request_id=request.state.request_id,
                          method=request.method) as span:
            response = await call_next(request)
            route = request.scope.get("route")  # the template, never the raw path
            span.set_attribute("route", getattr(route, "path", "unmatched"))
            span.set_attribute("status", response.status_code)
    except Exception as exc:  # log the type only: messages can contain secrets
        log.error(json.dumps({"request_id": request.state.request_id, "error": type(exc).__name__}))
        response = error(request, 500, "INTERNAL_ERROR", "Unexpected error.")
    response.headers["X-Request-ID"] = request.state.request_id
    log.info(json.dumps({
        "request_id": request.state.request_id, "method": request.method,
        "path": request.url.path, "status": response.status_code,
        "ms": round((time.monotonic() - start) * 1000),
    }))
    return response


@app.exception_handler(ApiError)
async def on_api_error(request: Request, exc: ApiError):
    return error(request, exc.status, exc.code, exc.message, exc.retryable)


@app.exception_handler(RequestValidationError)
async def on_validation_error(request: Request, exc: RequestValidationError):
    return error(request, 422, "VALIDATION_ERROR", "The request is not valid.")


@app.exception_handler(HTTPException)
async def on_http_error(request: Request, exc: HTTPException):
    return error(request, exc.status_code, "VALIDATION_ERROR", "The request could not be handled.")


_jwks: jwt.PyJWKClient | None = None


def signing_key(token: str):
    global _jwks
    _jwks = _jwks or jwt.PyJWKClient(settings.keycloak_jwks_url, timeout=5)
    return _jwks.get_signing_key_from_jwt(token).key


class Principal(BaseModel):
    user_id: str
    tenant_id: str
    roles: list[str]


def principal(request: Request) -> Principal:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
    try:
        claims = jwt.decode(
            token, signing_key(token), algorithms=["RS256"],
            audience=settings.keycloak_audience, issuer=settings.keycloak_issuer,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
    except jwt.PyJWKClientConnectionError:
        raise ApiError(503, "INTERNAL_ERROR", "Sign-in service unavailable.", True)
    except jwt.PyJWTError:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
    tenant = claims.get("tenant_id")
    try:
        tenant = str(uuid.UUID(tenant))
    except (TypeError, ValueError, AttributeError):
        raise ApiError(403, "TENANT_CONTEXT_INVALID", "No tenant is assigned to this account.")
    return Principal(user_id=claims["sub"], tenant_id=tenant,
                     roles=claims.get("realm_access", {}).get("roles", []))


def gateway() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=settings.litellm_base_url,
                             timeout=settings.model_timeout_seconds)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=settings.max_chat_input_chars)


@app.get("/health/live")
async def live():
    return {"status": "ok"}


@app.get("/health/ready")
async def ready():
    checks = {}
    async with httpx.AsyncClient(timeout=3) as client:
        for name, url in (("gateway", f"{settings.litellm_base_url}/health/readiness"),
                          ("identity", settings.keycloak_jwks_url)):
            try:
                checks[name] = (await client.get(url)).status_code == 200
            except httpx.HTTPError:
                checks[name] = False
    try:
        await db.ping(settings.database_url.get_secret_value())
        checks["database"] = True
    except Exception:
        checks["database"] = False
    ok = all(checks.values())
    return JSONResponse({"status": "ok" if ok else "unavailable", "checks": checks},
                        200 if ok else 503)


@app.get("/api/v1/me")
async def me(user: Principal = Depends(principal)):
    return user


def db_unavailable(request: Request, exc: Exception) -> ApiError:
    log.error(json.dumps({"request_id": request.state.request_id, "error": type(exc).__name__}))
    return ApiError(503, "INTERNAL_ERROR", "The service is unavailable. Try again later.", True)


@app.post("/api/v1/documents", status_code=201)
async def upload(request: Request, user: Principal = Depends(principal)):
    return await store(request, user)


@app.put("/api/v1/documents/{document_id}", status_code=202)
async def replace(document_id: uuid.UUID, request: Request,
                  user: Principal = Depends(principal)):
    """The old version stays searchable until the worker has indexed the new one."""
    if not documents.UPLOAD_ROLES & set(user.roles):
        raise ApiError(403, "PERMISSION_DENIED", "You cannot replace documents.")
    found = await visible(request, user, str(document_id))
    if not found:
        raise ApiError(404, "DOCUMENT_NOT_FOUND", "Document not found.")
    if found[0]["status"] != "READY":
        raise ApiError(409, "VALIDATION_ERROR", "Only a ready document can be replaced.", True)
    return await store(request, user, found[0])


async def store(request: Request, user: Principal, old: dict | None = None):
    # The body is read only after the caller is authenticated and allowed to upload.
    if not documents.UPLOAD_ROLES & set(user.roles):
        raise ApiError(403, "PERMISSION_DENIED", "You cannot upload documents.")
    bad = ApiError(422, "VALIDATION_ERROR", "Send one PDF, DOCX, TXT or MD file and its access level.")
    too_large = ApiError(413, "VALIDATION_ERROR", "The file is too large.")
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise bad
    if int(length) > settings.max_upload_bytes + 64 * 1024:
        raise too_large
    async with request.form(max_files=1, max_fields=1) as form:
        file, access = form.get("file"), form.get("access")
        if old:  # a replacement keeps the access level of the document it replaces
            if access is not None:
                raise bad
            access = "employee" if "employee" in old["allowed_roles"] else "hr_admin"
        if not hasattr(file, "read") or access not in documents.ACCESS_ROLES:
            raise bad
        if access == "hr_admin" and "hr_admin" not in user.roles:
            raise ApiError(403, "PERMISSION_DENIED", "You cannot upload HR-restricted documents.")
        data = await file.read(settings.max_upload_bytes + 1)
        name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1][:200]
    if len(data) > settings.max_upload_bytes:
        raise too_large
    kind = documents.media_type(name, data)
    if kind is None or not name.isprintable():
        raise bad
    doc = {"id": str(uuid.uuid4()), "filename": name, "media_type": kind,
           "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
           "allowed_roles": ["hr_admin"] if access == "hr_admin" else ["employee", "hr_admin"]}
    if old:
        doc["replaces_id"] = old["id"]
    path = None
    try:
        path = documents.save(settings.file_root, user.tenant_id, doc["id"], data)
        await db.insert_document(settings.database_url.get_secret_value(), user.tenant_id,
                                 user.user_id, request.state.request_id, doc)
    except Exception as exc:
        if path:
            path.unlink(missing_ok=True)
        if isinstance(exc, psycopg.errors.UniqueViolation):
            raise ApiError(409, "VALIDATION_ERROR", "This file is already uploaded, or a replacement is in progress.")
        if isinstance(exc, LookupError):
            raise ApiError(403, "TENANT_CONTEXT_INVALID", "This tenant is not active.")
        raise db_unavailable(request, exc)
    return {"id": doc["id"], "filename": name, "status": "UPLOADED"}


async def visible(request: Request, user: Principal, document_id: str | None = None):
    try:
        return await db.visible_documents(settings.database_url.get_secret_value(),
                                          user.tenant_id, user.roles, document_id)
    except Exception as exc:
        raise db_unavailable(request, exc)


@app.get("/api/v1/documents")
async def list_documents(request: Request, user: Principal = Depends(principal)):
    return {"documents": await visible(request, user)}


@app.get("/api/v1/documents/{document_id}")
async def get_document(document_id: uuid.UUID, request: Request,
                       user: Principal = Depends(principal)):
    found = await visible(request, user, str(document_id))
    if not found:  # same reply for missing and forbidden, so existence is not revealed
        raise ApiError(404, "DOCUMENT_NOT_FOUND", "Document not found.")
    return found[0]


@app.delete("/api/v1/documents/{document_id}")
async def delete_document(document_id: uuid.UUID, request: Request,
                          user: Principal = Depends(principal)):
    if not documents.UPLOAD_ROLES & set(user.roles):
        raise ApiError(403, "PERMISSION_DENIED", "You cannot delete documents.")
    try:
        result = await db.delete_document(
            settings.database_url.get_secret_value(), user.tenant_id, user.user_id,
            request.state.request_id, user.roles, str(document_id))
    except Exception as exc:
        raise db_unavailable(request, exc)
    if result == "missing":
        raise ApiError(404, "DOCUMENT_NOT_FOUND", "Document not found.")
    if result == "busy":
        raise ApiError(409, "VALIDATION_ERROR", "The document is being processed. Try again.", True)
    # The database no longer returns it. Cleaning the vector store and file must not undo that.
    try:
        await asyncio.to_thread(vectors.replace_document, str(document_id), [])
        (documents.Path(settings.file_root) / user.tenant_id / str(document_id)).unlink(missing_ok=True)
    except Exception as exc:
        log.error(json.dumps({"request_id": request.state.request_id,
                              "cleanup_error": type(exc).__name__}))
    return {"id": str(document_id), "status": "DELETED"}


async def retrieve(url: str, user: Principal, question: str) -> list[dict]:
    """Hybrid search limited to what this user may read."""
    vector = await asyncio.to_thread(vectors.embed_query, question)
    semantic = await asyncio.to_thread(vectors.search, vector, user.tenant_id, user.roles)
    keyword = await db.keyword_search(url, user.tenant_id, user.roles, question)
    ids = vectors.fuse(semantic, keyword)[:8]
    return await db.fetch_chunks(url, user.tenant_id, user.roles, ids)


@app.post("/api/v1/search")
async def search(body: ChatRequest, request: Request, user: Principal = Depends(principal)):
    url = settings.database_url.get_secret_value()
    try:
        await db.record_audit(url, user.tenant_id, user.user_id, "search.requested",
                              request.state.request_id)
        with tracing.span("retrieval"):
            results = await retrieve(url, user, body.question)
    except LookupError:
        raise ApiError(403, "TENANT_CONTEXT_INVALID", "This tenant is not active.")
    except Exception as exc:
        raise db_unavailable(request, exc)
    return {"request_id": request.state.request_id, "results": results}


@app.post("/api/v1/chat")
async def chat(body: ChatRequest, request: Request, user: Principal = Depends(principal)):
    try:  # fail closed: no model call without an audit record
        with tracing.span("audit.write"):
            await db.record_audit(settings.database_url.get_secret_value(), user.tenant_id,
                                  user.user_id, "chat.requested", request.state.request_id)
    except LookupError:
        raise ApiError(403, "TENANT_CONTEXT_INVALID", "This tenant is not active.")
    except Exception as exc:
        log.error(json.dumps({"request_id": request.state.request_id, "error": type(exc).__name__}))
        raise ApiError(503, "INTERNAL_ERROR", "The service is unavailable. Try again later.", True)
    abstained = {"request_id": request.state.request_id, "status": "abstained",
                 "answer": answering.NOT_FOUND, "grounded": False, "citations": []}
    try:
        with tracing.span("retrieval"):
            found = await retrieve(settings.database_url.get_secret_value(), user, body.question)
            evidence = await asyncio.to_thread(answering.select, body.question, found)
    except Exception as exc:
        raise db_unavailable(request, exc)
    if not evidence:  # no model call without evidence
        return abstained
    payload = {
        "model": settings.model_alias,
        "max_tokens": settings.max_chat_output_tokens,
        "messages": answering.messages(body.question, evidence),
    }
    headers = {"Authorization": f"Bearer {settings.litellm_master_key.get_secret_value()}"}
    unavailable = ApiError(503, "MODEL_PROVIDER_UNAVAILABLE",
                           "The model service is unavailable. Try again later.", True)
    try:  # no retries here: the gateway owns provider retries
        with tracing.span("model.call", model=settings.model_alias):
            async with gateway() as client:
                reply = await client.post("/v1/chat/completions", json=payload, headers=headers)
        if reply.status_code == 429:
            raise ApiError(429, "RATE_LIMITED", "Too many requests. Try again later.", True)
        reply.raise_for_status()
        answer = reply.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise unavailable
    if not isinstance(answer, str) or not answer.strip():
        raise unavailable
    cited = answering.citations(answer, evidence)
    if cited is None:
        return abstained
    return {"request_id": request.state.request_id, "status": "completed",
            "answer": answer, "grounded": True, "citations": cited}
