"""
Tests for simple_structure_extractor.

Test strategy:
1. Minimal synthetic examples (focused on one feature each)
2. Real sample files from data/samples/legacy_cobol/
"""

from __future__ import annotations

import pytest
from pathlib import Path

from mcp_cobol2py.core import (
    extract_structure,
    CobolProgramSummary,
    DataItem,
    ParagraphRef,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def samples_dir() -> Path:
    """Path to sample COBOL files."""
    # Navigate from tests/ to examples/legacy_cobol/
    return Path(__file__).parent.parent / "examples" / "legacy_cobol"


@pytest.fixture
def bankacct_source(samples_dir: Path) -> str:
    """Load bankacct.cob sample file."""
    path = samples_dir / "bankacct.cob"
    if path.exists():
        return path.read_text()
    pytest.skip(f"Sample file not found: {path}")


@pytest.fixture
def calcint_source(samples_dir: Path) -> str:
    """Load calcint.cob sample file."""
    path = samples_dir / "calcint.cob"
    if path.exists():
        return path.read_text()
    pytest.skip(f"Sample file not found: {path}")


# =============================================================================
# Minimal Synthetic Tests
# =============================================================================

MINIMAL_COBOL = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. TESTPROG.
       AUTHOR. PYTEST.
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-COUNTER          PIC 9(5) VALUE 0.
       01  WS-NAME             PIC X(20).
       
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 1 TO WS-COUNTER.
           STOP RUN.
"""


class TestMinimalExtraction:
    """Test basic extraction with minimal synthetic COBOL."""
    
    def test_extracts_program_id(self):
        """PROGRAM-ID should be extracted."""
        result = extract_structure(MINIMAL_COBOL)
        assert result.program_id == "TESTPROG"
    
    def test_extracts_author(self):
        """AUTHOR should be extracted."""
        result = extract_structure(MINIMAL_COBOL)
        assert result.author == "PYTEST"
    
    def test_finds_divisions(self):
        """Should find IDENTIFICATION, DATA, and PROCEDURE divisions."""
        result = extract_structure(MINIMAL_COBOL)
        div_names = [d.name for d in result.divisions]
        assert "IDENTIFICATION" in div_names
        assert "DATA" in div_names
        assert "PROCEDURE" in div_names
    
    def test_extracts_working_storage_items(self):
        """Should find data items in WORKING-STORAGE."""
        result = extract_structure(MINIMAL_COBOL)
        ws_names = [item.name for item in result.working_storage_items]
        assert "WS-COUNTER" in ws_names
        assert "WS-NAME" in ws_names
    
    def test_extracts_pic_clause(self):
        """PIC clauses should be captured."""
        result = extract_structure(MINIMAL_COBOL)
        counter = next(
            (item for item in result.working_storage_items if item.name == "WS-COUNTER"),
            None
        )
        assert counter is not None
        assert counter.pic is not None
        assert "9(5)" in counter.pic
    
    def test_extracts_value_clause(self):
        """VALUE clauses should be captured."""
        result = extract_structure(MINIMAL_COBOL)
        counter = next(
            (item for item in result.working_storage_items if item.name == "WS-COUNTER"),
            None
        )
        assert counter is not None
        assert counter.value == "0"
    
    def test_extracts_paragraph(self):
        """Should find MAIN-PARA paragraph."""
        result = extract_structure(MINIMAL_COBOL)
        para_names = [p.name for p in result.procedure.paragraphs]
        assert "MAIN-PARA" in para_names
    
    def test_source_lines_counted(self):
        """Source line count should be accurate."""
        result = extract_structure(MINIMAL_COBOL)
        expected_lines = len(MINIMAL_COBOL.split('\n'))
        assert result.source_lines == expected_lines


# =============================================================================
# Hierarchical Data Items
# =============================================================================

HIERARCHICAL_DATA = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. HIERTEST.
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-CUSTOMER-RECORD.
           05  WS-CUSTOMER-ID      PIC 9(10).
           05  WS-CUSTOMER-NAME.
               10  WS-FIRST-NAME   PIC X(20).
               10  WS-LAST-NAME    PIC X(30).
           05  WS-BALANCE          PIC S9(9)V99.
       
       PROCEDURE DIVISION.
       MAIN-PARA.
           STOP RUN.
"""


class TestHierarchicalData:
    """Test extraction of nested data structures."""
    
    def test_root_item_found(self):
        """Level 01 item should be a root."""
        result = extract_structure(HIERARCHICAL_DATA)
        root_names = [item.name for item in result.working_storage_items]
        assert "WS-CUSTOMER-RECORD" in root_names
    
    def test_nested_children(self):
        """Level 05 items should be children of level 01."""
        result = extract_structure(HIERARCHICAL_DATA)
        root = next(
            (item for item in result.working_storage_items 
             if item.name == "WS-CUSTOMER-RECORD"),
            None
        )
        assert root is not None
        child_names = [c.name for c in root.children]
        assert "WS-CUSTOMER-ID" in child_names
        assert "WS-CUSTOMER-NAME" in child_names
        assert "WS-BALANCE" in child_names
    
    def test_deeply_nested_children(self):
        """Level 10 items should be children of level 05."""
        result = extract_structure(HIERARCHICAL_DATA)
        root = next(
            (item for item in result.working_storage_items 
             if item.name == "WS-CUSTOMER-RECORD"),
            None
        )
        assert root is not None
        
        name_group = next(
            (c for c in root.children if c.name == "WS-CUSTOMER-NAME"),
            None
        )
        assert name_group is not None
        
        grandchild_names = [gc.name for gc in name_group.children]
        assert "WS-FIRST-NAME" in grandchild_names
        assert "WS-LAST-NAME" in grandchild_names


# =============================================================================
# Sections in PROCEDURE DIVISION
# =============================================================================

SECTIONED_PROCEDURE = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. SECTTEST.
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-FLAG              PIC X VALUE 'N'.
       
       PROCEDURE DIVISION.
       
       INIT-SECTION SECTION.
       INIT-PARA.
           MOVE 'Y' TO WS-FLAG.
       
       PROCESS-SECTION SECTION.
       PROCESS-PARA.
           DISPLAY "PROCESSING".
       
       CLEANUP-SECTION SECTION.
       CLEANUP-PARA.
           STOP RUN.
"""


class TestProcedureSections:
    """Test extraction of sections and paragraphs."""
    
    def test_finds_sections(self):
        """Should find all SECTIONs."""
        result = extract_structure(SECTIONED_PROCEDURE)
        section_names = [s.name for s in result.procedure.sections]
        assert "INIT-SECTION" in section_names
        assert "PROCESS-SECTION" in section_names
        assert "CLEANUP-SECTION" in section_names
    
    def test_paragraphs_have_section_reference(self):
        """Paragraphs should reference their containing section."""
        result = extract_structure(SECTIONED_PROCEDURE)
        init_para = next(
            (p for p in result.procedure.paragraphs if p.name == "INIT-PARA"),
            None
        )
        assert init_para is not None
        assert init_para.section == "INIT-SECTION"
    
    def test_section_contains_paragraph_names(self):
        """Section should list its paragraph names."""
        result = extract_structure(SECTIONED_PROCEDURE)
        init_section = next(
            (s for s in result.procedure.sections if s.name == "INIT-SECTION"),
            None
        )
        assert init_section is not None
        assert "INIT-PARA" in init_section.paragraphs


# =============================================================================
# COPY Statement Extraction
# =============================================================================

COPY_EXAMPLE = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. COPYTEST.
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY CUSTCOPY.
       COPY ACCTCOPY.
       01  WS-LOCAL             PIC X(10).
       
       PROCEDURE DIVISION.
       MAIN-PARA.
           STOP RUN.
"""


class TestCopyStatements:
    """Test extraction of COPY statements."""
    
    def test_finds_copy_statements(self):
        """Should find all COPY statements."""
        result = extract_structure(COPY_EXAMPLE)
        copy_names = [c.name for c in result.copybooks]
        assert "CUSTCOPY" in copy_names
        assert "ACCTCOPY" in copy_names
    
    def test_copy_has_location(self):
        """COPY statement should have line number."""
        result = extract_structure(COPY_EXAMPLE)
        custcopy = next(
            (c for c in result.copybooks if c.name == "CUSTCOPY"),
            None
        )
        assert custcopy is not None
        assert custcopy.location is not None
        assert custcopy.location.line > 0


# =============================================================================
# Edge Cases
# =============================================================================

class TestEdgeCases:
    """Test edge cases and error handling."""
    
    def test_empty_source(self):
        """Empty source should return empty result, not crash."""
        result = extract_structure("")
        assert result.program_id is None
        assert result.divisions == []
        assert "No valid COBOL lines" in result.extraction_notes[0]
    
    def test_comment_only_source(self):
        """Source with only comments should be handled."""
        source = """\
      * This is a comment
      * Another comment
      * Nothing but comments
"""
        result = extract_structure(source)
        assert result.program_id is None
    
    def test_json_serializable(self):
        """Result should be JSON serializable via Pydantic."""
        result = extract_structure(MINIMAL_COBOL)
        json_str = result.model_dump_json()
        assert isinstance(json_str, str)
        assert "TESTPROG" in json_str


# =============================================================================
# Real Sample File Tests
# =============================================================================

class TestBankacctSample:
    """Test extraction from bankacct.cob real sample."""
    
    def test_extracts_program_id(self, bankacct_source: str):
        """Should find PROGRAM-ID in bankacct.cob."""
        result = extract_structure(bankacct_source)
        assert result.program_id is not None
        assert len(result.program_id) > 0
    
    def test_finds_all_four_divisions(self, bankacct_source: str):
        """Should find all standard divisions."""
        result = extract_structure(bankacct_source)
        div_names = {d.name for d in result.divisions}
        # bankacct.cob should have at least ID, DATA, PROCEDURE
        assert "IDENTIFICATION" in div_names
        assert "DATA" in div_names
        assert "PROCEDURE" in div_names
    
    def test_finds_working_storage_items(self, bankacct_source: str):
        """Should find data items in WORKING-STORAGE."""
        result = extract_structure(bankacct_source)
        assert len(result.working_storage_items) > 0
    
    def test_finds_paragraphs(self, bankacct_source: str):
        """Should find paragraphs in PROCEDURE DIVISION."""
        result = extract_structure(bankacct_source)
        assert len(result.procedure.paragraphs) > 0
    
    def test_result_is_json_serializable(self, bankacct_source: str):
        """Result should serialize to JSON."""
        result = extract_structure(bankacct_source)
        json_str = result.model_dump_json(indent=2)
        assert isinstance(json_str, str)
        assert len(json_str) > 100  # Should have substantial content


class TestCalcintSample:
    """Test extraction from calcint.cob real sample."""
    
    def test_extracts_program_id(self, calcint_source: str):
        """Should find PROGRAM-ID in calcint.cob."""
        result = extract_structure(calcint_source)
        assert result.program_id is not None
    
    def test_finds_data_items(self, calcint_source: str):
        """Should find data items."""
        result = extract_structure(calcint_source)
        # calcint.cob is simpler, but should have some data
        total_items = (
            len(result.working_storage_items) + 
            len(result.file_section_items)
        )
        assert total_items > 0
    
    def test_finds_procedure_structure(self, calcint_source: str):
        """Should find procedure structure."""
        result = extract_structure(calcint_source)
        # At minimum, should have a main paragraph or entry point
        has_structure = (
            len(result.procedure.paragraphs) > 0 or
            len(result.procedure.sections) > 0
        )
        assert has_structure


# =============================================================================
# Integration: Full Round-Trip
# =============================================================================

class TestIntegration:
    """Integration tests for full extraction workflow."""
    
    def test_full_extraction_round_trip(self):
        """Full extraction → JSON → dict round trip."""
        result = extract_structure(MINIMAL_COBOL)
        
        # To JSON
        json_str = result.model_dump_json()
        
        # From JSON back to dict
        import json
        data = json.loads(json_str)
        
        # Verify structure
        assert data["program_id"] == "TESTPROG"
        assert isinstance(data["working_storage_items"], list)
        assert isinstance(data["procedure"]["paragraphs"], list)
    
    def test_extraction_notes_for_missing_data(self):
        """Extraction notes should flag missing elements."""
        no_id_source = """\
       IDENTIFICATION DIVISION.
       
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-X  PIC X.
       
       PROCEDURE DIVISION.
           STOP RUN.
"""
        result = extract_structure(no_id_source)
        assert any("PROGRAM-ID" in note for note in result.extraction_notes)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
