"""
Pydantic models for COBOL structure extraction.

These models define the JSON-serializable output schema for the structure extractor.
See DESIGN.md for detailed documentation.
"""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class SourceLocation(BaseModel):
    """Location in source file."""
    line: int = Field(..., description="1-based line number")
    column: int | None = Field(None, description="1-based column number, if known")


class CopybookRef(BaseModel):
    """Reference to a COPY statement."""
    name: str = Field(..., description="Copybook name (e.g., 'CUSTCOPY')")
    raw_statement: str = Field(..., description="Full COPY line text")
    location: SourceLocation


class DataItem(BaseModel):
    """A WORKING-STORAGE or FILE SECTION data item."""
    level: int = Field(..., description="Level number: 01, 05, 10, 77, 88, etc.")
    name: str = Field(..., description="Data item name")
    pic: str | None = Field(None, description="Raw PIC clause text, e.g., 'PIC 9(10)V99'")
    value: str | None = Field(None, description="VALUE clause if present")
    usage: str | None = Field(None, description="USAGE clause if present")
    occurs: int | None = Field(None, description="OCCURS count if present")
    redefines: str | None = Field(None, description="REDEFINES target if present")
    location: SourceLocation
    children: list[DataItem] = Field(default_factory=list, description="Nested items (lower levels)")


class ParagraphRef(BaseModel):
    """Reference to a PROCEDURE DIVISION paragraph."""
    name: str = Field(..., description="Paragraph name (e.g., 'MAIN-PROCEDURE')")
    location: SourceLocation
    section: str | None = Field(None, description="Parent section name if any")


class SectionRef(BaseModel):
    """Reference to a PROCEDURE DIVISION section."""
    name: str = Field(..., description="Section name")
    location: SourceLocation
    paragraphs: list[str] = Field(default_factory=list, description="Names of paragraphs in this section")


class DivisionInfo(BaseModel):
    """Basic info about a COBOL division."""
    name: Literal["IDENTIFICATION", "ENVIRONMENT", "DATA", "PROCEDURE"]
    start_line: int
    end_line: int | None = None


class ProcedureSummary(BaseModel):
    """Summary of PROCEDURE DIVISION structure."""
    sections: list[SectionRef] = Field(default_factory=list)
    paragraphs: list[ParagraphRef] = Field(default_factory=list, description="All paragraphs (including those in sections)")


class CobolProgramSummary(BaseModel):
    """
    Complete structural summary of a COBOL program.
    
    This is the output of the simple_structure_extractor.
    """
    # Program identification
    program_id: str | None = None
    author: str | None = None
    
    # Division boundaries
    divisions: list[DivisionInfo] = Field(default_factory=list)
    
    # Data items from WORKING-STORAGE and FILE SECTION
    file_section_items: list[DataItem] = Field(default_factory=list)
    working_storage_items: list[DataItem] = Field(default_factory=list)
    
    # Procedure structure
    procedure: ProcedureSummary = Field(default_factory=ProcedureSummary)
    
    # Copybook references
    copybooks: list[CopybookRef] = Field(default_factory=list)
    
    # Metadata
    source_lines: int = 0
    extraction_notes: list[str] = Field(default_factory=list, description="Warnings, skipped items, etc.")
