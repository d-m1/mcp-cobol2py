"""
Python Sketch Agent - MCP server for generating Python code sketches from COBOL.

This agent proposes Python dataclasses and function skeletons based on
COBOL program structure. Uses LLM when available, falls back to deterministic
templates otherwise.
"""

from .server import main, PythonSketchAgent

__all__ = ["main", "PythonSketchAgent"]
