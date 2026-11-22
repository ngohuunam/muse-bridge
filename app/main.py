"""Facade FastMCP & Starlette HTTP App (Rules A1, A6: <= 140 dòng)."""
from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.admin_atoms.ui_routes import register_admin_routes
from app.auth import BridgeAuthMiddleware
from app.config import VERSION, settings
from app.tool_atoms.delete_tools import repo_delete
from app.tool_atoms.exec_tools import repo_test
from app.tool_atoms.git_read_tools import repo_diff, repo_status
from app.tool_atoms.batch_tools import repo_read_many, repo_write_many
from app.tool_atoms.binary_tools import repo_read_binary, repo_write_binary
from app.tool_atoms.git_write_tools import repo_commit, repo_push
from app.tool_atoms.move_tools import repo_move, repo_restore
from app.tool_atoms.read_fs_tools import repo_list, repo_read
from app.tool_atoms.search_tools import repo_grep
from app.tool_atoms.write_tools import repo_patch, repo_replace, repo_write

_READ_ANN = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
_WRITE_ANN = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False
)
_EXEC_ANN = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
)

mcp = FastMCP(
    "muse-bridge",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(settings.allowed_hosts),
    ),
)


_REGISTERED_TOOLS = (
    (repo_list, _READ_ANN),
    (repo_read, _READ_ANN),
    (repo_grep, _READ_ANN),
    (repo_status, _READ_ANN),
    (repo_diff, _READ_ANN),
    (repo_write, _WRITE_ANN),
    (repo_replace, _WRITE_ANN),
    (repo_patch, _WRITE_ANN),
    (repo_test, _EXEC_ANN),
    (repo_delete, _WRITE_ANN),
    (repo_commit, _WRITE_ANN),
    (repo_push, _WRITE_ANN),
    (repo_move, _WRITE_ANN),
    (repo_restore, _WRITE_ANN),
    (repo_read_many, _READ_ANN),
    (repo_write_many, _WRITE_ANN),
    (repo_read_binary, _READ_ANN),
    (repo_write_binary, _WRITE_ANN),
)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_request: Request) -> JSONResponse:
    """Endpoint kiểm tra trạng thái sống nội bộ (không yêu cầu token)."""
    return JSONResponse({"status": "ok", "version": VERSION, "tools": len(_REGISTERED_TOOLS)})


for _fn, _ann in _REGISTERED_TOOLS:
    mcp.tool(annotations=_ann)(_fn)


register_admin_routes(mcp)


def create_app() -> Starlette:
    """Khởi tạo Starlette app từ FastMCP kèm BridgeAuthMiddleware và lifespan tái sử dụng."""
    starlette_app = mcp.streamable_http_app()
    orig_lifespan = starlette_app.router.lifespan_context

    @contextlib.asynccontextmanager
    async def _reusable_lifespan(target_app: Starlette) -> AsyncIterator[None]:
        if mcp._session_manager is not None:
            mcp._session_manager._has_started = False
        async with orig_lifespan(target_app):
            yield

    starlette_app.router.lifespan_context = _reusable_lifespan
    starlette_app.add_middleware(BridgeAuthMiddleware)
    return starlette_app


app = create_app()

__all__ = [
    "mcp",
    "app",
    "create_app",
    "healthz",
    "register_admin_routes",
    "repo_list",
    "repo_read",
    "repo_grep",
    "repo_status",
    "repo_diff",
    "repo_write",
    "repo_replace",
    "repo_patch",
    "repo_test",
    "repo_delete",
    "repo_commit",
    "repo_push",
    "repo_move",
    "repo_restore",
    "repo_read_many",
    "repo_write_many",
    "repo_read_binary",
    "repo_write_binary",
]
