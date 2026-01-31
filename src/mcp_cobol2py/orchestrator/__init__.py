"""
Orchestrator - Coordinates v2 agents into end-to-end workflow.

This module provides the main pipeline for COBOL modernization,
orchestrating calls to structure, documentation, python_sketch, and
integration agents.
"""

from .flow import modernize_cobol_file, main

__all__ = ["modernize_cobol_file", "main"]
