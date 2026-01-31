"""
Documentation Agent - MCP server for LLM-powered COBOL documentation.

This agent generates human-readable documentation from COBOL structure JSON.
Uses LLM when API key is available, falls back to deterministic output otherwise.
"""

from .server import main, DocumentationAgent

__all__ = ["main", "DocumentationAgent"]
