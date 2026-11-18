"""Entrypoint mỏng chạy Uvicorn cho muse-bridge (Rule A1: <= 35 dòng)."""
from __future__ import annotations

import uvicorn

from app.config import load_dotenv_file, settings


def main() -> None:
    """Nạp .env và khởi chạy MCP Streamable HTTP server trên loopback."""
    load_dotenv_file()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level="info",
    )


__all__ = ["main"]

if __name__ == "__main__":
    main()
