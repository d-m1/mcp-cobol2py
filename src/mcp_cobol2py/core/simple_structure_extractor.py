"""
Simple COBOL Structure Extractor

A deterministic, line-based COBOL parser that extracts structural information
into a JSON-serializable format.

This is intentionally simple — no full grammar, no semantic analysis.
The goal is to identify:
- Division headers
- PROGRAM-ID and AUTHOR
- WORKING-STORAGE and FILE SECTION data items (with PIC, VALUE, hierarchy)
- PROCEDURE DIVISION paragraphs and sections
- COPY statements

Design principle: Line-by-line regex scanning, clear and robust.
"""

from __future__ import annotations

import re
from typing import Sequence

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


# =============================================================================
# Constants and Patterns
# =============================================================================

# COBOL fixed-format column boundaries (1-based)
# Columns 1-6: Sequence number area (ignored)
# Column 7: Indicator area (* = comment, / = page break, D = debug, - = continuation)
# Columns 8-72: Program text (Area A: 8-11, Area B: 12-72)
# Columns 73-80: Identification area (ignored)

COMMENT_INDICATORS = {'*', '/'}
DEBUG_INDICATOR = 'D'
CONTINUATION_INDICATOR = '-'

# Regex patterns
DIVISION_PATTERN = re.compile(
    r'\b(IDENTIFICATION|ENVIRONMENT|DATA|PROCEDURE)\s+DIVISION\b',
    re.IGNORECASE
)

PROGRAM_ID_PATTERN = re.compile(
    r'PROGRAM-ID\s*[.\s]+\s*([A-Z0-9][-A-Z0-9]*)',
    re.IGNORECASE
)

AUTHOR_PATTERN = re.compile(
    r'AUTHOR\s*[.\s]+\s*(.+?)(?:\.|$)',
    re.IGNORECASE
)

# Data item: level number followed by name
# Level numbers: 01-49, 66, 77, 88
LEVEL_PATTERN = re.compile(
    r'^\s*(0[1-9]|[1-4][0-9]|66|77|88)\s+([A-Z0-9][-A-Z0-9]*)',
    re.IGNORECASE
)

# PIC clause variations
PIC_PATTERN = re.compile(
    r'\bPIC(?:TURE)?\s+(?:IS\s+)?([^\s.]+)',
    re.IGNORECASE
)

# VALUE clause (captures until period or end)
VALUE_PATTERN = re.compile(
    r'\bVALUE\s+(?:IS\s+)?(.+?)(?:\s*\.|$)',
    re.IGNORECASE
)

# USAGE clause
USAGE_PATTERN = re.compile(
    r'\bUSAGE\s+(?:IS\s+)?(BINARY|COMP(?:-[1-5])?|COMPUTATIONAL(?:-[1-5])?|DISPLAY|INDEX|PACKED-DECIMAL|POINTER)',
    re.IGNORECASE
)

# OCCURS clause (simple: just the count)
OCCURS_PATTERN = re.compile(
    r'\bOCCURS\s+(\d+)',
    re.IGNORECASE
)

# REDEFINES clause
REDEFINES_PATTERN = re.compile(
    r'\bREDEFINES\s+([A-Z0-9][-A-Z0-9]*)',
    re.IGNORECASE
)

# Section header in PROCEDURE DIVISION
SECTION_HEADER_PATTERN = re.compile(
    r'^\s*([A-Z][A-Z0-9-]*)\s+SECTION\s*\.?\s*$',
    re.IGNORECASE
)

# Paragraph header (name followed by period, alone on line or nearly alone)
# Must start with a letter, can contain letters, digits, hyphens
PARAGRAPH_PATTERN = re.compile(
    r'^\s{0,7}([A-Z][A-Z0-9-]*)\s*\.\s*$',
    re.IGNORECASE
)

# COPY statement
COPY_PATTERN = re.compile(
    r'\bCOPY\s+([A-Z0-9][-A-Z0-9]*)',
    re.IGNORECASE
)

# Section markers in DATA DIVISION
FILE_SECTION_PATTERN = re.compile(r'\bFILE\s+SECTION\b', re.IGNORECASE)
WORKING_STORAGE_PATTERN = re.compile(r'\bWORKING-STORAGE\s+SECTION\b', re.IGNORECASE)
LOCAL_STORAGE_PATTERN = re.compile(r'\bLOCAL-STORAGE\s+SECTION\b', re.IGNORECASE)
LINKAGE_SECTION_PATTERN = re.compile(r'\bLINKAGE\s+SECTION\b', re.IGNORECASE)

# FD (File Descriptor) pattern
FD_PATTERN = re.compile(r'^\s*FD\s+([A-Z0-9][-A-Z0-9]*)', re.IGNORECASE)


# =============================================================================
# Line Preprocessing
# =============================================================================

def preprocess_lines(source: str) -> list[tuple[int, str]]:
    """
    Split source into numbered lines, handling COBOL fixed format.
    
    Returns:
        List of (1-based line number, cleaned program text) tuples.
        Comment and debug lines are excluded.
        Continuation lines are merged with previous line.
    """
    raw_lines = source.split('\n')
    result: list[tuple[int, str]] = []
    
    for i, raw_line in enumerate(raw_lines, start=1):
        # Handle short lines
        if len(raw_line) < 7:
            # Too short to have program text
            continue
        
        # Column 7 indicator (0-indexed position 6)
        indicator = raw_line[6] if len(raw_line) > 6 else ' '
        
        # Skip comment and debug lines
        if indicator in COMMENT_INDICATORS:
            continue
        if indicator.upper() == DEBUG_INDICATOR:
            continue
        
        # Extract program text (columns 8-72, 0-indexed 7-71)
        if len(raw_line) >= 72:
            program_text = raw_line[7:72]
        else:
            program_text = raw_line[7:] if len(raw_line) > 7 else ''
        
        # Handle continuation
        if indicator == CONTINUATION_INDICATOR:
            # Append to previous line (strip leading spaces from continuation)
            if result:
                prev_line_num, prev_text = result[-1]
                result[-1] = (prev_line_num, prev_text + program_text.lstrip())
            continue
        
        # Normal line
        if program_text.strip():
            result.append((i, program_text))
    
    return result


# =============================================================================
# Division Detection
# =============================================================================

def detect_divisions(lines: list[tuple[int, str]]) -> list[DivisionInfo]:
    """
    Scan for DIVISION headers and return their boundaries.
    
    End lines are inferred from next division start or end of file.
    """
    divisions: list[DivisionInfo] = []
    
    for line_num, text in lines:
        match = DIVISION_PATTERN.search(text)
        if match:
            div_name = match.group(1).upper()
            # Validate it's one of the four standard divisions
            if div_name in ("IDENTIFICATION", "ENVIRONMENT", "DATA", "PROCEDURE"):
                divisions.append(DivisionInfo(
                    name=div_name,  # type: ignore
                    start_line=line_num,
                    end_line=None
                ))
    
    # Fill in end_line for each division
    for i, div in enumerate(divisions):
        if i + 1 < len(divisions):
            div.end_line = divisions[i + 1].start_line - 1
        # Last division: end_line stays None (means end of file)
    
    return divisions


def get_division_lines(
    lines: list[tuple[int, str]],
    divisions: list[DivisionInfo],
    division_name: str
) -> list[tuple[int, str]]:
    """
    Get all lines belonging to a specific division.
    """
    div = next((d for d in divisions if d.name == division_name), None)
    if not div:
        return []
    
    start = div.start_line
    end = div.end_line
    
    result = []
    for line_num, text in lines:
        if line_num >= start:
            if end is None or line_num <= end:
                result.append((line_num, text))
            else:
                break
    return result


# =============================================================================
# Identification Extraction
# =============================================================================

def extract_identification(
    lines: list[tuple[int, str]],
    divisions: list[DivisionInfo]
) -> tuple[str | None, str | None]:
    """
    Extract PROGRAM-ID and AUTHOR from IDENTIFICATION DIVISION.
    """
    id_lines = get_division_lines(lines, divisions, "IDENTIFICATION")
    
    program_id: str | None = None
    author: str | None = None
    
    # Combine lines for multi-line matching
    combined = ' '.join(text for _, text in id_lines)
    
    # Find PROGRAM-ID
    match = PROGRAM_ID_PATTERN.search(combined)
    if match:
        program_id = match.group(1).strip().rstrip('.')
    
    # Find AUTHOR
    match = AUTHOR_PATTERN.search(combined)
    if match:
        author = match.group(1).strip().rstrip('.')
    
    return program_id, author


# =============================================================================
# Data Item Extraction
# =============================================================================

def extract_data_items(
    lines: list[tuple[int, str]],
    start_line: int,
    end_line: int | None
) -> list[DataItem]:
    """
    Extract data items from a section of lines.
    
    Builds a hierarchy based on level numbers:
    - Level 01 items are roots
    - Higher level numbers (05, 10, etc.) become children of lower-numbered items
    """
    # Filter lines to the section
    section_lines = [
        (ln, text) for ln, text in lines
        if ln >= start_line and (end_line is None or ln <= end_line)
    ]
    
    # Parse all data items flat first
    flat_items: list[tuple[int, DataItem]] = []  # (level, item)
    
    for line_num, text in section_lines:
        level_match = LEVEL_PATTERN.match(text)
        if not level_match:
            continue
        
        level = int(level_match.group(1))
        name = level_match.group(2).upper()
        
        # Skip FILLER items (they're structural padding)
        if name == "FILLER":
            continue
        
        # Extract clauses
        pic_match = PIC_PATTERN.search(text)
        pic = f"PIC {pic_match.group(1)}" if pic_match else None
        
        value_match = VALUE_PATTERN.search(text)
        value = value_match.group(1).strip() if value_match else None
        
        usage_match = USAGE_PATTERN.search(text)
        usage = usage_match.group(1).upper() if usage_match else None
        
        occurs_match = OCCURS_PATTERN.search(text)
        occurs = int(occurs_match.group(1)) if occurs_match else None
        
        redefines_match = REDEFINES_PATTERN.search(text)
        redefines = redefines_match.group(1).upper() if redefines_match else None
        
        item = DataItem(
            level=level,
            name=name,
            pic=pic,
            value=value,
            usage=usage,
            occurs=occurs,
            redefines=redefines,
            location=SourceLocation(line=line_num),
            children=[]
        )
        flat_items.append((level, item))
    
    # Build hierarchy
    return _build_data_hierarchy(flat_items)


def _build_data_hierarchy(flat_items: list[tuple[int, DataItem]]) -> list[DataItem]:
    """
    Convert flat list of (level, item) into a tree based on level numbers.
    
    Level 01 items are roots. Items with higher level numbers become children
    of the most recent item with a lower level number.
    """
    if not flat_items:
        return []
    
    roots: list[DataItem] = []
    # Stack of (level, item) to track current hierarchy
    stack: list[tuple[int, DataItem]] = []
    
    for level, item in flat_items:
        # Level 01 or 77 items are always roots
        if level in (1, 77):
            roots.append(item)
            stack = [(level, item)]
            continue
        
        # Level 88 items are condition names, attach to previous item
        if level == 88:
            if stack:
                _, parent = stack[-1]
                parent.children.append(item)
            continue
        
        # Pop stack until we find a parent with lower level
        while stack and stack[-1][0] >= level:
            stack.pop()
        
        if stack:
            # Attach to parent
            _, parent = stack[-1]
            parent.children.append(item)
        else:
            # No parent found, treat as root
            roots.append(item)
        
        # Push this item onto stack
        stack.append((level, item))
    
    return roots


def find_section_boundaries(
    lines: list[tuple[int, str]],
    divisions: list[DivisionInfo]
) -> dict[str, tuple[int, int | None]]:
    """
    Find the start and end lines of FILE SECTION and WORKING-STORAGE SECTION.
    """
    data_lines = get_division_lines(lines, divisions, "DATA")
    
    sections: dict[str, tuple[int, int | None]] = {}
    section_markers: list[tuple[int, str]] = []  # (line, section_name)
    
    for line_num, text in data_lines:
        if FILE_SECTION_PATTERN.search(text):
            section_markers.append((line_num, "FILE"))
        elif WORKING_STORAGE_PATTERN.search(text):
            section_markers.append((line_num, "WORKING-STORAGE"))
        elif LOCAL_STORAGE_PATTERN.search(text):
            section_markers.append((line_num, "LOCAL-STORAGE"))
        elif LINKAGE_SECTION_PATTERN.search(text):
            section_markers.append((line_num, "LINKAGE"))
    
    # Determine boundaries
    data_div = next((d for d in divisions if d.name == "DATA"), None)
    data_end = data_div.end_line if data_div else None
    
    for i, (start_line, name) in enumerate(section_markers):
        if i + 1 < len(section_markers):
            end_line = section_markers[i + 1][0] - 1
        else:
            end_line = data_end
        sections[name] = (start_line, end_line)
    
    return sections


# =============================================================================
# Procedure Division Extraction
# =============================================================================

def extract_procedure_structure(
    lines: list[tuple[int, str]],
    divisions: list[DivisionInfo]
) -> ProcedureSummary:
    """
    Extract sections and paragraphs from PROCEDURE DIVISION.
    """
    proc_lines = get_division_lines(lines, divisions, "PROCEDURE")
    
    sections: list[SectionRef] = []
    paragraphs: list[ParagraphRef] = []
    
    current_section: str | None = None
    
    # Skip the PROCEDURE DIVISION header line itself
    skip_header = True
    
    for line_num, text in proc_lines:
        # Skip the "PROCEDURE DIVISION" header line
        if skip_header:
            if DIVISION_PATTERN.search(text):
                skip_header = False
                continue
        
        # Check for section header
        section_match = SECTION_HEADER_PATTERN.match(text)
        if section_match:
            section_name = section_match.group(1).upper()
            current_section = section_name
            sections.append(SectionRef(
                name=section_name,
                location=SourceLocation(line=line_num),
                paragraphs=[]
            ))
            continue
        
        # Check for paragraph header
        para_match = PARAGRAPH_PATTERN.match(text)
        if para_match:
            para_name = para_match.group(1).upper()
            
            # Skip if this looks like a COBOL keyword that could be confused
            # Common false positives: EXIT, CONTINUE, etc.
            if para_name in ("EXIT", "CONTINUE", "STOP", "GOBACK"):
                continue
            
            para = ParagraphRef(
                name=para_name,
                location=SourceLocation(line=line_num),
                section=current_section
            )
            paragraphs.append(para)
            
            # Also add to current section's paragraph list
            if current_section and sections:
                sections[-1].paragraphs.append(para_name)
    
    return ProcedureSummary(sections=sections, paragraphs=paragraphs)


# =============================================================================
# COPY Statement Extraction
# =============================================================================

def extract_copybooks(lines: list[tuple[int, str]]) -> list[CopybookRef]:
    """
    Find all COPY statements and extract copybook names.
    """
    copybooks: list[CopybookRef] = []
    
    for line_num, text in lines:
        match = COPY_PATTERN.search(text)
        if match:
            copybook_name = match.group(1).upper()
            copybooks.append(CopybookRef(
                name=copybook_name,
                raw_statement=text.strip(),
                location=SourceLocation(line=line_num)
            ))
    
    return copybooks


# =============================================================================
# Main Extraction Function
# =============================================================================

def extract_structure(source: str, file_path: str | None = None) -> CobolProgramSummary:
    """
    Main entry point: COBOL source → CobolProgramSummary.
    
    Args:
        source: Complete COBOL source code as a string.
        file_path: Optional file path for context (not read, just metadata).
    
    Returns:
        CobolProgramSummary with extracted structural information.
    """
    notes: list[str] = []
    
    # Count raw lines for metadata
    raw_lines = source.split('\n')
    source_lines = len(raw_lines)
    
    # Preprocess
    lines = preprocess_lines(source)
    
    if not lines:
        notes.append("No valid COBOL lines found after preprocessing")
        return CobolProgramSummary(
            source_lines=source_lines,
            extraction_notes=notes
        )
    
    # Detect divisions
    divisions = detect_divisions(lines)
    
    if not divisions:
        notes.append("No DIVISION headers found")
    
    # Extract identification
    program_id, author = extract_identification(lines, divisions)
    
    if not program_id:
        notes.append("PROGRAM-ID not found")
    
    # Find data section boundaries
    section_bounds = find_section_boundaries(lines, divisions)
    
    # Extract FILE SECTION items
    file_section_items: list[DataItem] = []
    if "FILE" in section_bounds:
        start, end = section_bounds["FILE"]
        file_section_items = extract_data_items(lines, start, end)
    
    # Extract WORKING-STORAGE items
    working_storage_items: list[DataItem] = []
    if "WORKING-STORAGE" in section_bounds:
        start, end = section_bounds["WORKING-STORAGE"]
        working_storage_items = extract_data_items(lines, start, end)
    
    # Extract PROCEDURE DIVISION structure
    procedure = extract_procedure_structure(lines, divisions)
    
    if not procedure.paragraphs:
        notes.append("No paragraphs found in PROCEDURE DIVISION")
    
    # Extract COPY statements
    copybooks = extract_copybooks(lines)
    
    return CobolProgramSummary(
        program_id=program_id,
        author=author,
        divisions=divisions,
        file_section_items=file_section_items,
        working_storage_items=working_storage_items,
        procedure=procedure,
        copybooks=copybooks,
        source_lines=source_lines,
        extraction_notes=notes
    )
