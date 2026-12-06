"""
One import surface for the web layer, with two backends.

The problem this solves is concrete. Termux ships Python 3.14 on aarch64, and
FastAPI depends on pydantic, which depends on pydantic-core, which is Rust. There
is no prebuilt pydantic-core wheel for `cpython-314-aarch64-linux-android`, so pip
falls back to building it, tries to install Rust through rustup, and rustup does
not support the Android target triple:

    Target triple not supported by rustup: aarch64-unknown-linux-android
    error: metadata-generation-failed

Termux does ship its own `rust`, so a native build is possible, but it costs a
large install and a long compile that can run out of memory on a phone. That is a
poor thing to depend on for an assistant that is meant to live on the phone.

So the web layer is written against this module instead of against FastAPI
directly. On the MacBook, FastAPI is present and is used untouched. On the phone,
where it cannot be installed, a small Starlette-backed stand-in provides exactly
the parts of the FastAPI API this project uses, and nothing else.

Starlette is pure Python, so it installs anywhere, and uvicorn is pure Python too.
That makes the phone install compile-free apart from numpy and cryptography, which
Termux ships prebuilt.

What the stand-in implements, and only this:

    APIRouter with get/post/put/delete, path templates, status_code
    Request bodies as BaseModel subclasses, with Field(..., ge=, le=)
    Query parameters with type coercion
    File(...) and Form(...) for multipart uploads
    Request and Response injection
    JSONResponse, FileResponse, HTMLResponse, RedirectResponse, Response
    FastAPI(): include_router, mount, add_middleware, middleware("http"),
              on_event, websocket

What it deliberately does not implement: automatic OpenAPI docs, dependency
injection, response_model, background tasks, and pydantic's full validation
engine. None of those are used here, and faking them badly would be worse than
not having them.

Set HARMONY_FORCE_MICROAPI=1 to use the stand-in on a machine that does have
FastAPI. That is how it is tested, and it is why the phone path is not untested
code running only on his device.
"""

from __future__ import annotations

import dataclasses
import inspect
import os
from contextlib import asynccontextmanager
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, get_type_hints

# --------------------------------------------------------------------------
# Real FastAPI when it is available
# --------------------------------------------------------------------------

_FORCE = os.environ.get("HARMONY_FORCE_MICROAPI", "") not in ("", "0", "false")

try:
    if _FORCE:
        raise ImportError("forced")

    from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
    from fastapi import WebSocket, WebSocketDisconnect
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.middleware.gzip import GZipMiddleware
    from fastapi.responses import (
        FileResponse,
        HTMLResponse,
        JSONResponse,
        RedirectResponse,
    )
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field

    BACKEND = "fastapi"

except ImportError:  # pragma: no cover - the phone path
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.middleware.cors import CORSMiddleware
    from starlette.middleware.gzip import GZipMiddleware
    from starlette.requests import Request
    from starlette.responses import (
        FileResponse,
        HTMLResponse,
        JSONResponse,
        RedirectResponse,
        Response,
    )
    from starlette.routing import Mount, Route, WebSocketRoute
    from starlette.staticfiles import StaticFiles
    from starlette.websockets import WebSocket, WebSocketDisconnect

    BACKEND = "microapi"

    # ----------------------------------------------------------------------
    # Fields and models
    # ----------------------------------------------------------------------

    _UNSET = object()

    class _FieldInfo:
        """What Field() returns: a required flag plus a default and bounds."""

        __slots__ = ("required", "default", "ge", "le", "description")

        def __init__(self, default: Any = _UNSET, *, ge=None, le=None, description=None, **_):
            self.required = default is Ellipsis or default is _UNSET
            self.default = None if self.required else default
            self.ge = ge
            self.le = le
            self.description = description

    def Field(default: Any = _UNSET, *, ge=None, le=None, description=None, **kwargs: Any) -> Any:
        return _FieldInfo(default, ge=ge, le=le, description=description, **kwargs)

    class _ModelMeta(type):
        def __new__(mcls, name: str, bases: Tuple[type, ...], ns: Dict[str, Any]):
            cls = super().__new__(mcls, name, bases, ns)
            fields: Dict[str, Tuple[Any, Any]] = {}
            for base in reversed(cls.__mro__):
                for fname, annotation in getattr(base, "__annotations__", {}).items():
                    if fname.startswith("_"):
                        continue
                    fields[fname] = (annotation, getattr(base, fname, _UNSET))
            cls.__fields__ = fields
            return cls

    class BaseModel(metaclass=_ModelMeta):
        """
        Enough of pydantic for request bodies: keyword construction, defaults,
        numeric bounds, and model_dump().
        """

        __fields__: Dict[str, Tuple[Any, Any]] = {}

        def __init__(self, **data: Any):
            for fname, (_annotation, declared) in type(self).__fields__.items():
                if isinstance(declared, _FieldInfo):
                    required, default = declared.required, declared.default
                    info = declared
                else:
                    required = declared is _UNSET
                    default = None if required else declared
                    info = None

                if fname in data:
                    value = data[fname]
                elif required:
                    raise HTTPException(422, f"Field required: {fname}")
                else:
                    value = default

                if info is not None and value is not None:
                    if info.ge is not None and value < info.ge:
                        raise HTTPException(422, f"{fname} must be at least {info.ge}")
                    if info.le is not None and value > info.le:
                        raise HTTPException(422, f"{fname} must be at most {info.le}")

                setattr(self, fname, value)

        def model_dump(self, **_kwargs: Any) -> Dict[str, Any]:
            return {f: getattr(self, f, None) for f in type(self).__fields__}

        def dict(self, **_kwargs: Any) -> Dict[str, Any]:
            return self.model_dump()

    # ----------------------------------------------------------------------
    # Upload markers
    # ----------------------------------------------------------------------

    class _Marker:
        __slots__ = ("default", "required")

        def __init__(self, default: Any = Ellipsis, **_kwargs: Any):
            self.required = default is Ellipsis
            self.default = None if self.required else default

    class _FileMarker(_Marker):
        pass

    class _FormMarker(_Marker):
        pass

    def File(default: Any = Ellipsis, **_kwargs: Any) -> Any:  # noqa: N802
        return _FileMarker(default)

    def Form(default: Any = Ellipsis, **_kwargs: Any) -> Any:  # noqa: N802
        return _FormMarker(default)

    # Starlette parses the multipart body and hands back its own UploadFile,
    # which already has the async read() the handlers use.
    from starlette.datastructures import UploadFile  # noqa: E402

    # ----------------------------------------------------------------------
    # Errors
    # ----------------------------------------------------------------------

    from starlette.exceptions import HTTPException  # noqa: E402

    # ----------------------------------------------------------------------
    # Argument injection
    # ----------------------------------------------------------------------

    def _coerce(value: Any, annotation: Any) -> Any:
        if value is None:
            return None
        origin = getattr(annotation, "__origin__", None)
        if origin is Union:
            inner = [a for a in getattr(annotation, "__args__", ()) if a is not type(None)]
            annotation = inner[0] if inner else str
        try:
            if annotation is int:
                return int(value)
            if annotation is float:
                return float(value)
            if annotation is bool:
                return str(value).lower() in ("1", "true", "yes", "on")
            if annotation is str:
                return str(value)
        except (TypeError, ValueError):
            return value
        return value

    def _jsonable(obj: Any, _depth: int = 0) -> Any:
        """
        Turn handler output into something json.dumps accepts.

        FastAPI runs its own encoder here. Handlers in this project return plain
        dicts almost everywhere, but a stray dataclass or Path would otherwise
        raise at the last moment, so those are converted rather than dropped.
        """
        if _depth > 12:
            return str(obj)
        if obj is None or isinstance(obj, (str, int, float, bool)):
            return obj
        if isinstance(obj, dict):
            return {str(k): _jsonable(v, _depth + 1) for k, v in obj.items()}
        if isinstance(obj, (list, tuple, set)):
            return [_jsonable(v, _depth + 1) for v in obj]
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return _jsonable(dataclasses.asdict(obj), _depth + 1)
        if hasattr(obj, "model_dump"):
            return _jsonable(obj.model_dump(), _depth + 1)
        if hasattr(obj, "__dict__"):
            return _jsonable(vars(obj), _depth + 1)
        return str(obj)

    def _to_response(value: Any, status_code: Optional[int]) -> Response:
        if isinstance(value, Response):
            return value
        code = status_code or 200
        return JSONResponse(_jsonable(value), status_code=code)

    def _build_endpoint(func: Callable[..., Any], status_code: Optional[int]) -> Callable[..., Any]:
        signature = inspect.signature(func)
        is_async = inspect.iscoroutinefunction(func)
        params = list(signature.parameters.values())

        # Every route module starts with `from __future__ import annotations`, so
        # the annotations arrive as strings. Without resolving them, a body model
        # parameter looks like an unnamed type, falls through to query handling and
        # is reported missing: the endpoint returns 422 for a perfectly good body.
        try:
            hints = get_type_hints(func)
        except Exception:  # noqa: BLE001
            hints = {}

        async def endpoint(request: Request) -> Response:
            kwargs: Dict[str, Any] = {}
            form = None

            for param in params:
                name = param.name
                annotation = hints.get(name, param.annotation)
                default = param.default

                if annotation is Request or name == "request":
                    kwargs[name] = request
                    continue

                if name in request.path_params:
                    kwargs[name] = _coerce(request.path_params[name], annotation)
                    continue

                if isinstance(default, (_FileMarker, _FormMarker)):
                    if form is None:
                        form = await request.form()
                    if isinstance(default, _FileMarker):
                        kwargs[name] = form.get(name)
                    else:
                        kwargs[name] = form.get(name, default.default)
                    continue

                if isinstance(annotation, type) and issubclass(annotation, BaseModel):
                    try:
                        raw = await request.json()
                    except Exception:  # noqa: BLE001
                        raw = {}
                    kwargs[name] = annotation(**(raw or {}))
                    continue

                if name in request.query_params:
                    kwargs[name] = _coerce(request.query_params[name], annotation)
                    continue

                if isinstance(default, _FieldInfo):
                    kwargs[name] = default.default
                    continue
                if default is not inspect.Parameter.empty:
                    kwargs[name] = default
                    continue

                raise HTTPException(422, f"Missing required value: {name}")

            result = func(**kwargs)
            if inspect.isawaitable(result):
                result = await result
            return _to_response(result, status_code)

        return endpoint

    # ----------------------------------------------------------------------
    # Router and app
    # ----------------------------------------------------------------------

    class APIRouter:
        def __init__(self, *, prefix: str = "", **_kwargs: Any):
            # The routers carry their own prefix: routes.py builds
            # APIRouter(prefix="/api") and app.py includes it without one. Ignoring
            # this serves the whole API at the root and every endpoint 404s.
            self.prefix = prefix.rstrip("/")
            self.routes: List[Tuple[str, str, Callable[..., Any], Optional[int]]] = []

        def _register(self, path: str, method: str, status_code: Optional[int]):
            full = self.prefix + path

            def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
                self.routes.append((full, method, func, status_code))
                return func

            return decorator

        def get(self, path: str, **kwargs: Any):
            return self._register(path, "GET", kwargs.get("status_code"))

        def post(self, path: str, **kwargs: Any):
            return self._register(path, "POST", kwargs.get("status_code"))

        def put(self, path: str, **kwargs: Any):
            return self._register(path, "PUT", kwargs.get("status_code"))

        def delete(self, path: str, **kwargs: Any):
            return self._register(path, "DELETE", kwargs.get("status_code"))

        def patch(self, path: str, **kwargs: Any):
            return self._register(path, "PATCH", kwargs.get("status_code"))

    def _filter_kwargs(target: Any, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """Drop middleware options this Starlette version does not accept."""
        try:
            accepted = inspect.signature(target).parameters
        except (TypeError, ValueError):
            return kwargs
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in accepted.values()):
            return kwargs
        return {k: v for k, v in kwargs.items() if k in accepted}

    class FastAPI(Starlette):
        """
        The decorator surface this project uses, on top of Starlette.
        """

        def __init__(self, **_kwargs: Any):
            self._startup: List[Callable[..., Any]] = []
            self._shutdown: List[Callable[..., Any]] = []
            super().__init__(lifespan=self._lifespan)

        # -- routing ------------------------------------------------------
        def include_router(self, router: APIRouter, *, prefix: str = "", **_kwargs: Any) -> None:
            # The prefix is not optional decoration: app.py mounts the whole API
            # under /api, and dropping it silently serves every route at the root,
            # which looks like a 404 storm on every endpoint.
            stem = prefix.rstrip("/")
            for path, method, func, status_code in router.routes:
                self.router.routes.append(
                    Route(stem + path, _build_endpoint(func, status_code), methods=[method])
                )

        def _direct(self, path: str, method: str, status_code: Optional[int]):
            """Routes declared straight on the app, not on a router."""
            def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
                self.router.routes.append(
                    Route(path, _build_endpoint(func, status_code), methods=[method])
                )
                return func

            return decorator

        def get(self, path: str, **kwargs: Any):
            return self._direct(path, "GET", kwargs.get("status_code"))

        def post(self, path: str, **kwargs: Any):
            return self._direct(path, "POST", kwargs.get("status_code"))

        def put(self, path: str, **kwargs: Any):
            return self._direct(path, "PUT", kwargs.get("status_code"))

        def delete(self, path: str, **kwargs: Any):
            return self._direct(path, "DELETE", kwargs.get("status_code"))

        def mount(self, path: str, app: Any, name: Optional[str] = None) -> None:
            self.router.routes.append(Mount(path, app=app, name=name))

        def websocket(self, path: str):
            def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
                self.router.routes.append(WebSocketRoute(path, func))
                return func

            return decorator

        # -- lifecycle ----------------------------------------------------
        # Starlette removed Router.on_startup and on_shutdown, so the newest
        # version pip installs has no such attribute and the app died at import
        # on his phone. Lifespan is the supported hook and it exists in every
        # version this project could meet, so the callbacks are collected here and
        # run from a lifespan context instead of reaching into the router.
        def on_event(self, event_type: str):
            def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
                if event_type == "startup":
                    self._startup.append(func)
                elif event_type == "shutdown":
                    self._shutdown.append(func)
                return func

            return decorator

        @asynccontextmanager
        async def _lifespan(self, _app: Any):
            for func in self._startup:
                result = func()
                if inspect.isawaitable(result):
                    await result
            yield
            for func in self._shutdown:
                result = func()
                if inspect.isawaitable(result):
                    await result

        # -- middleware ---------------------------------------------------
        def add_middleware(self, middleware_class: Any, **options: Any) -> None:
            super().add_middleware(middleware_class, **_filter_kwargs(middleware_class, options))

        def middleware(self, kind: str):
            def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
                if kind == "http":
                    self.add_middleware(BaseHTTPMiddleware, dispatch=func)
                return func

            return decorator
