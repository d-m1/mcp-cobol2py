"""
Core deterministic logic for COBOL structure extraction.

This module contains no LLM calls — purely deterministic parsing.
"""

from .simple_structure_extractor import extract_structure
from .models import (
    CobolProgramSummary,
    DataItem,
    ParagraphRef,
    SectionRef,
    CopybookRef,
    DivisionInfo,
    ProcedureSummary,
    SourceLocation,
)

__all__ = [
    "extract_structure",
    "CobolProgramSummary",
    "DataItem",
    "ParagraphRef",
    "SectionRef",
    "CopybookRef",
    "DivisionInfo",
    "ProcedureSummary",
    "SourceLocation",
]
