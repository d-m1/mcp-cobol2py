# Core Structure Extractor

## Overview

The core structure extractor (`core/simple_structure_extractor.py`) is a deterministic COBOL parser that extracts program structure without requiring a full compiler. It's intentionally limited in scope but sufficient for the MCP learning goals of this project.

## What It Extracts

### 1. Program Metadata
- **PROGRAM-ID**: Program name from IDENTIFICATION DIVISION
- **AUTHOR**: Author information (if present)
- **Divisions**: Start/end lines for IDENTIFICATION, ENVIRONMENT, DATA, PROCEDURE

### 2. Data Items

From DATA DIVISION → WORKING-STORAGE SECTION and FILE SECTION:

- **Hierarchical structure**: Level numbers (01, 05, 10, etc.)
- **Names**: Data item identifiers (e.g., `WS-CUSTOMER-RECORD`)
- **PIC clauses**: Data types and sizes (e.g., `PIC X(30)`, `PIC 9(10)`, `PIC S9(9)V99`)
- **VALUE clauses**: Initial values
- **Special clauses**: USAGE, OCCURS, REDEFINES
- **Source location**: Line numbers for each item

**Example:**
```cobol
01 WS-CUSTOMER-RECORD.
   05 WS-CUST-ID        PIC 9(10).
   05 WS-CUST-NAME      PIC X(30).
   05 WS-BALANCE        PIC S9(9)V99 VALUE 0.
```

Extracted as:
```python
DataItem(
    level=1,
    name="WS-CUSTOMER-RECORD",
    children=[
        DataItem(level=5, name="WS-CUST-ID", pic="PIC 9(10)"),
        DataItem(level=5, name="WS-CUST-NAME", pic="PIC X(30)"),
        DataItem(level=5, name="WS-BALANCE", pic="PIC S9(9)V99", value="0"),
    ]
)
```

### 3. Procedure Division Structure

- **Sections**: Named procedure sections (less common in modern COBOL)
- **Paragraphs**: Named procedure paragraphs with line numbers
- **Section membership**: Which paragraphs belong to which sections

**Example:**
```cobol
PROCEDURE DIVISION.
MAIN-PARA.
    PERFORM INIT-PARA.
    PERFORM PROCESS-PARA.
    STOP RUN.

INIT-PARA.
    MOVE ZEROS TO WS-COUNTER.
```

Extracted as:
```python
ProcedureSummary(
    sections=[],
    paragraphs=[
        ParagraphRef(name="MAIN-PARA", location=SourceLocation(line=50)),
        ParagraphRef(name="INIT-PARA", location=SourceLocation(line=55)),
    ]
)
```

### 4. Copybook References

- **COPY statements**: References to external COBOL copybooks
- **Location**: Line where COPY appears

**Example:**
```cobol
COPY CUSTMAST.
```

Extracted as:
```python
CopybookRef(name="CUSTMAST", location=SourceLocation(line=35))
```

## How It Works

### Algorithm Overview

The extractor uses a **line-by-line scanning approach** with regex patterns:

1. **Preprocessing**
   - Split source into lines
   - Track current line number
   - Skip comment lines (indicated by `*` in column 7)

2. **Division Detection**
   - Scan for division headers: `IDENTIFICATION DIVISION`, `DATA DIVISION`, etc.
   - Record start/end lines for each division

3. **Identification Division Parsing**
   - Extract `PROGRAM-ID` using regex
   - Extract `AUTHOR` if present

4. **Data Division Parsing**
   - Detect section headers (`WORKING-STORAGE SECTION`, `FILE SECTION`)
   - For each data item line:
     - Extract level number (01-99)
     - Extract name (alphanumeric identifier)
     - Extract PIC clause (if present)
     - Extract VALUE clause (if present)
     - Extract special clauses (USAGE, OCCURS, REDEFINES)
   - Build hierarchical structure based on level numbers

5. **Procedure Division Parsing**
   - Detect section headers (e.g., `MAIN-SECTION SECTION.`)
   - Detect paragraph headers (identified by name followed by period at end of line)
   - Track which section (if any) each paragraph belongs to

6. **Copybook Detection**
   - Scan all lines for `COPY <name>` statements
   - Record copybook name and location

### Data Model Schema

The extractor produces a `CobolProgramSummary` Pydantic model:

```python
@dataclass
class CobolProgramSummary:
    program_id: str | None
    author: str | None
    source_lines: int
    divisions: list[DivisionInfo]
    working_storage_items: list[DataItem]
    file_section_items: list[DataItem]
    procedure: ProcedureSummary
    copybooks: list[CopybookRef]
    extraction_notes: list[str]
```

**Key nested types:**
- `DivisionInfo`: name, start_line, end_line
- `DataItem`: level, name, pic, value, usage, occurs, redefines, location, children
- `ProcedureSummary`: sections (list), paragraphs (list)
- `ParagraphRef`: name, location, section
- `CopybookRef`: name, location

This model serializes cleanly to JSON for consumption by MCP agents.

## Hierarchical Data Item Building

The most complex part is building the tree structure of nested data items based on level numbers:

```python
def build_hierarchy(items: list[DataItem]) -> list[DataItem]:
    """
    Convert flat list of items with levels into hierarchical tree.
    
    Rules:
    - Items with lower level numbers are parents
    - Items with higher level numbers are children
    - E.g., 01 contains 05, 05 contains 10
    """
    result = []
    stack = []  # Track ancestry
    
    for item in items:
        # Pop stack until we find a valid parent
        while stack and stack[-1].level >= item.level:
            stack.pop()
        
        if stack:
            # Attach to parent
            stack[-1].children.append(item)
        else:
            # Top-level item
            result.append(item)
        
        stack.append(item)
    
    return result
```

This algorithm ensures proper nesting: `01` items at top level, `05` items as children, `10` items as grandchildren, etc.

## Regex Patterns

Key regex patterns used:

```python
# Program ID
PROGRAM_ID_PATTERN = r'PROGRAM-ID\.\s+([A-Z0-9-]+)'

# Data item line
DATA_ITEM_PATTERN = r'^\s*(\d{2})\s+([A-Z0-9-]+)'

# PIC clause
PIC_PATTERN = r'PIC\s+([\w\(\)]+)'

# VALUE clause  
VALUE_PATTERN = r'VALUE\s+([^\s.]+)'

# Paragraph (name followed by period at end)
PARAGRAPH_PATTERN = r'^([A-Z0-9-]+)\.\s*$'

# COPY statement
COPY_PATTERN = r'COPY\s+([A-Z0-9-]+)'
```

## Limitations (By Design)

This is **not** a full COBOL compiler. Intentional limitations:

1. **No expression parsing**: Doesn't analyze COBOL statements (MOVE, COMPUTE, IF, etc.)
2. **No semantic validation**: Doesn't check if variable references are valid
3. **No scope analysis**: Doesn't track variable visibility or lifetime
4. **Limited special forms**: Only basic PIC patterns supported
5. **No preprocessor**: Doesn't expand COPY statements or handle conditional compilation
6. **Column sensitivity**: Assumes free-format COBOL (common in modern code)

These limitations are acceptable because:
- The goal is MCP learning, not production transpilation
- Structure extraction provides enough context for documentation and API proposals
- Full semantic analysis would add massive complexity
- Deterministic extraction is faster and more reliable than LLM-based parsing

## Testing

The extractor has comprehensive tests (`tests/test_simple_structure_extractor.py`):

- **Synthetic tests**: Small hand-crafted COBOL snippets testing specific features
- **Real sample tests**: Full programs from `data/samples/legacy_cobol/`
- **Edge cases**: Empty programs, malformed input, missing divisions

**Test coverage:**
- ✅ Division detection
- ✅ PROGRAM-ID extraction
- ✅ Hierarchical data items (1-3 levels deep)
- ✅ PIC clause parsing (X, 9, V, S, A patterns)
- ✅ VALUE clause extraction
- ✅ USAGE, OCCURS, REDEFINES
- ✅ Paragraph detection
- ✅ Section detection
- ✅ COPY statement extraction
- ✅ Both WORKING-STORAGE and FILE SECTION

All tests run in <0.1 seconds.

## Usage Example

```python
from mcp_cobol2py.core.simple_structure_extractor import extract_structure

# Read COBOL source
with open("bankacct.cob") as f:
    source = f.read()

# Extract structure
summary = extract_structure(source)

# Access results
print(f"Program: {summary.program_id}")
print(f"Working Storage Items: {len(summary.working_storage_items)}")
print(f"Paragraphs: {len(summary.procedure.paragraphs)}")

# Serialize to JSON
import json
json_output = summary.model_dump_json(indent=2)
```

## Next Steps

To enhance the extractor:
1. Add support for more PIC patterns (B, Z, /, etc.)
2. Extract PERFORM targets to build call graph
3. Detect file I/O operations (READ, WRITE, OPEN, CLOSE)
4. Track condition names (88-level items)
5. Parse COBOL expressions in VALUE clauses
6. Handle more ENVIRONMENT DIVISION details

But remember: the goal is learning MCP, not building a perfect parser!
