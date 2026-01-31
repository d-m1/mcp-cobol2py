"""
COBOL Structure Agent - MCP server for deterministic COBOL analysis.

This agent exposes tools for extracting structural information from COBOL source.
It is purely deterministic (no LLM calls).
"""

from .server import main, CobolStructureAgent

__all__ = ["main", "CobolStructureAgent"]
