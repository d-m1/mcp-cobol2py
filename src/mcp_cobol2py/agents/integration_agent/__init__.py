"""
Integration Agent - MCP server for proposing API designs.

This agent generates API proposals (FastAPI-style endpoints and schemas)
from COBOL program structure and Python sketches.
"""

from .server import main, IntegrationAgent

__all__ = ["main", "IntegrationAgent"]
