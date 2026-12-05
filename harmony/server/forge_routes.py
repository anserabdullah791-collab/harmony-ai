"""
HTTP API for Forge, self-update and Fortress.

Every mutating route requires the owner's access token when one is configured,
is rate limited, and is screened for hostile input before it does anything.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import config
from ..forge import coder, languages, llm, runner, templates, workspace
from ..security import hardening
from ..selfmod import integrity, patcher

router = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# Payloads
# ---------------------------------------------------------------------------

class NewProject(BaseModel):
    name: str
    template: str = "empty"


class FileWrite(BaseModel):
    path: str
    content: str


class RenamePayload(BaseModel):
    old: str
    new: str


class GeneratePayload(BaseModel):
    request: str
    language: Optional[str] = None


class ApplyPayload(BaseModel):
    files: List[Dict[str, Any]]
    explanation: str = ""


class FixPayload(BaseModel):
    path: str
    error: str = ""


class ExplainPayload(BaseModel):
    path: str


class ProposePayload(BaseModel):
    instruction: str
    target: Optional[str] = None


class ApplyProposal(BaseModel):
    proposal_id: str


class RollbackPayload(BaseModel):
    name: str


class CommitPayload(BaseModel):
    message: str
    push: bool = False


class ScanPayload(BaseModel):
    content: str


class InstructionPayload(BaseModel):
    text: str


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

def _guard(request: Request) -> None:
    """Rate limit, network check and token check in one place."""
    client = request.client.host if request.client else "unknown"

    allowed, _ = hardening.limiter.allow(client)
    if not allowed:
        hardening.record(
            hardening.Threat("rate_limit", "Too many requests", client, "medium")
        )
        raise HTTPException(429, "Too many requests. Wait a moment.")

    ok, reason = hardening.client_allowed(client)
    if not ok:
        hardening.record(hardening.Threat("network", reason, client, "high"))
        raise HTTPException(403, "Harmony only answers on your local network.")

    if hardening.auth_required():
        supplied = request.headers.get("x-harmony-token", "")
        if not hardening.verify_token(supplied):
            hardening.record(
                hardening.Threat("auth", "Bad or missing access token", client, "high")
            )
            raise HTTPException(401, "Access token required.")


def _screen(text: str, client: str = "") -> None:
    verdict = hardening.check_instruction(text, client)
    if not verdict["safe"]:
        raise HTTPException(
            400,
            "That instruction looks like an attempt to hijack me: "
            + ", ".join(verdict["reasons"]),
        )


def _fail(exc: Exception) -> JSONResponse:
    if isinstance(exc, HTTPException):
        raise exc
    return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


# ---------------------------------------------------------------------------
# Forge — projects
# ---------------------------------------------------------------------------

@router.get("/forge/languages")
def forge_languages() -> Dict[str, Any]:
    return {
        "languages": languages.supported(),
        "count": len(languages.supported()),
        "by_ecosystem": languages.summary(),
        "model": llm.available(),
    }


@router.get("/forge/projects")
def forge_projects(request: Request) -> Dict[str, Any]:
    _guard(request)
    return {"projects": workspace.list_projects(), "templates": templates.TEMPLATES}


@router.post("/forge/projects")
def forge_create(payload: NewProject, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        project = workspace.create(payload.name, payload.template)
        return {"ok": True, "project": project.as_dict()}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.delete("/forge/projects/{name}")
def forge_delete(name: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        workspace.delete_project(name)
        return {"ok": True, "message": f"Deleted {name}."}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.get("/forge/projects/{name}")
def forge_open(name: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        project = workspace.open_project(name)
        return {
            "ok": True,
            "project": project.as_dict(),
            "files": workspace.list_files(name),
        }
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.get("/forge/projects/{name}/file")
def forge_read(name: str, path: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return {"ok": True, **workspace.read_file(name, path)}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.put("/forge/projects/{name}/file")
def forge_write(name: str, payload: FileWrite, request: Request) -> Dict[str, Any]:
    _guard(request)

    scan = hardening.scan_code(payload.content)
    if not scan["clean"]:
        hardening.record(
            hardening.Threat(
                "secret_in_code",
                ", ".join(f["kind"] for f in scan["findings"]),
                request.client.host if request.client else "",
                "high",
            )
        )
        return JSONResponse(
            {
                "ok": False,
                "error": "That file contains what looks like a credential: "
                + ", ".join(f["kind"] for f in scan["findings"]),
                "findings": scan["findings"],
            },
            status_code=400,
        )

    try:
        return {"ok": True, **workspace.write_file(name, payload.path, payload.content)}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.delete("/forge/projects/{name}/file")
def forge_delete_file(name: str, path: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        workspace.delete_file(name, path)
        return {"ok": True}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.post("/forge/projects/{name}/rename")
def forge_rename(name: str, payload: RenamePayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        workspace.rename(name, payload.old, payload.new)
        return {"ok": True}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.get("/forge/projects/{name}/search")
def forge_search(name: str, q: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return {"ok": True, "hits": workspace.search(name, q)}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


# ---------------------------------------------------------------------------
# Forge — generation and execution
# ---------------------------------------------------------------------------

@router.post("/forge/projects/{name}/generate")
def forge_generate(name: str, payload: GeneratePayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    _screen(payload.request, request.client.host if request.client else "")

    try:
        workspace.open_project(name)
    except workspace.WorkspaceError as exc:
        return _fail(exc)

    plan = coder.generate(name, payload.request, payload.language)

    for item in plan.files:
        scan = hardening.scan_code(item.content)
        if not scan["clean"]:
            plan.warnings.append(
                f"{item.path} contains a possible credential: "
                + ", ".join(f["kind"] for f in scan["findings"])
            )

    return plan.as_dict()


@router.post("/forge/projects/{name}/apply")
def forge_apply(name: str, payload: ApplyPayload, request: Request) -> Dict[str, Any]:
    _guard(request)

    files = [
        coder.GeneratedFile(
            path=str(f.get("path", "")),
            content=f.get("content", ""),
            action=str(f.get("action", "create")),
        )
        for f in payload.files
        if f.get("path")
    ]
    if not files:
        return JSONResponse({"ok": False, "error": "Nothing to write."}, status_code=400)

    plan = coder.Plan(True, payload.explanation, files)
    try:
        result = coder.apply_plan(name, plan)
        return {"ok": not result["errors"], **result}
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.post("/forge/projects/{name}/run")
def forge_run(name: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return runner.run_project(name)
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.post("/forge/projects/{name}/check")
def forge_check(name: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return coder.check_project(name)
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.post("/forge/projects/{name}/install")
def forge_install(name: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return runner.install_dependencies(name)
    except workspace.WorkspaceError as exc:
        return _fail(exc)


@router.post("/forge/projects/{name}/fix")
def forge_fix(name: str, payload: FixPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    plan = coder.fix_file(name, payload.path, payload.error)
    return plan.as_dict()


@router.post("/forge/projects/{name}/explain")
def forge_explain(name: str, payload: ExplainPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    return coder.explain_file(name, payload.path)


# ---------------------------------------------------------------------------
# Preview — serve a static project
# ---------------------------------------------------------------------------

@router.get("/forge/projects/{name}/preview")
def forge_preview(name: str, request: Request) -> Any:
    _guard(request)
    try:
        path = workspace.resolve(name, "index.html")
    except workspace.WorkspaceError as exc:
        return _fail(exc)
    if not path.exists():
        return JSONResponse({"ok": False, "error": "This project has no index.html."}, status_code=404)
    return FileResponse(path)


@router.get("/forge/projects/{name}/preview/{asset:path}")
def forge_preview_asset(name: str, asset: str, request: Request) -> Any:
    _guard(request)
    try:
        path = workspace.resolve(name, asset)
    except workspace.WorkspaceError as exc:
        return _fail(exc)
    if not path.exists() or not path.is_file():
        return JSONResponse({"ok": False, "error": "Not found."}, status_code=404)
    return FileResponse(path)


# ---------------------------------------------------------------------------
# Self-update
# ---------------------------------------------------------------------------

@router.get("/self/status")
def self_status(request: Request) -> Dict[str, Any]:
    _guard(request)
    return {
        "integrity": integrity.verify(),
        "git": patcher.git_status(),
        "enabled": bool(config.get("self_update_enabled", True)),
        "model": llm.available(),
        "backups": patcher.backups()[:10],
    }


@router.get("/self/tree")
def self_tree(request: Request) -> Dict[str, Any]:
    _guard(request)
    root = integrity.PACKAGE_ROOT
    files: List[Dict[str, Any]] = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts or "data" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        try:
            size = path.stat().st_size
            lines = path.read_text(encoding="utf-8").count("\n") + 1
        except OSError:
            continue
        files.append({"path": rel, "size": size, "lines": lines})
    return {"ok": True, "root": str(root), "files": files, "count": len(files)}


@router.get("/self/file")
def self_file(path: str, request: Request) -> Dict[str, Any]:
    _guard(request)
    root = integrity.PACKAGE_ROOT
    target = (root / path).resolve()
    if root not in target.parents:
        return JSONResponse({"ok": False, "error": "Outside my source."}, status_code=400)
    if not target.exists() or not target.is_file():
        return JSONResponse({"ok": False, "error": "Not found."}, status_code=404)
    if target.stat().st_size > 500_000:
        return JSONResponse({"ok": False, "error": "Too large."}, status_code=400)
    return {"ok": True, "path": path, "content": target.read_text(encoding="utf-8")}


@router.post("/self/propose")
def self_propose(payload: ProposePayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    _screen(payload.instruction, request.client.host if request.client else "")

    try:
        proposal = patcher.propose(payload.instruction, payload.target)
    except patcher.SelfUpdateError as exc:
        return _fail(exc)

    return {**proposal.as_dict(), "diff": patcher.diff(proposal)}


@router.post("/self/apply")
def self_apply(payload: ApplyProposal, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        proposal = patcher.load_proposal(payload.proposal_id)
        return patcher.apply(proposal)
    except patcher.SelfUpdateError as exc:
        return _fail(exc)


@router.post("/self/rollback")
def self_rollback(payload: RollbackPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return patcher.rollback(payload.name)
    except patcher.SelfUpdateError as exc:
        return _fail(exc)


@router.post("/self/commit")
def self_commit(payload: CommitPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    try:
        return patcher.git_commit(payload.message, payload.push)
    except patcher.SelfUpdateError as exc:
        return _fail(exc)


@router.post("/self/integrity/refresh")
def self_integrity_refresh(request: Request) -> Dict[str, Any]:
    _guard(request)
    manifest = integrity.save_manifest()
    return {"ok": True, "files": len(manifest["files"])}


# ---------------------------------------------------------------------------
# Fortress
# ---------------------------------------------------------------------------

@router.get("/security/posture")
def security_posture(request: Request) -> Dict[str, Any]:
    _guard(request)
    return hardening.posture()


@router.get("/security/threats")
def security_threats(request: Request, limit: int = 100) -> Dict[str, Any]:
    _guard(request)
    return {"threats": hardening.recent_threats(limit)}


@router.post("/security/token")
def security_issue_token(request: Request) -> Dict[str, Any]:
    _guard(request)
    token = hardening.issue_token()
    return {
        "ok": True,
        "token": token,
        "message": "Token issued. Send it as the x-harmony-token header.",
    }


@router.post("/security/scan")
def security_scan(payload: ScanPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    return hardening.scan_code(payload.content)


@router.post("/security/screen")
def security_screen(payload: InstructionPayload, request: Request) -> Dict[str, Any]:
    _guard(request)
    return hardening.check_instruction(
        payload.text, request.client.host if request.client else ""
    )


@router.get("/security/integrity")
def security_integrity(request: Request) -> Dict[str, Any]:
    _guard(request)
    return integrity.verify()
