"""
Tests for orchestrator flow.

End-to-end integration tests verifying that the full pipeline
works correctly and produces expected artifacts.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pytest

from mcp_cobol2py.orchestrator.flow import modernize_cobol_file


# =============================================================================
# Test Data
# =============================================================================

# Path to sample COBOL files (now in examples/)
SAMPLES_DIR = Path(__file__).parent.parent / "examples" / "legacy_cobol"
BANKACCT_PATH = SAMPLES_DIR / "bankacct.cob"
CALCINT_PATH = SAMPLES_DIR / "calcint.cob"


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def temp_output_dir():
    """Create a temporary directory for test outputs."""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    # Cleanup after test
    shutil.rmtree(temp_dir, ignore_errors=True)


# =============================================================================
# End-to-End Tests
# =============================================================================

class TestOrchestratorFlow:
    """Tests for the full modernization pipeline."""
    
    def test_modernize_bankacct(self, temp_output_dir):
        """Test full pipeline on bankacct.cob sample."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        # Check result has expected keys
        assert "program_id" in result
        assert "structure_path" in result
        assert "summary_path" in result
        assert "data_classes_path" in result
        assert "paragraph_functions_path" in result
        assert "api_proposal_md_path" in result
        assert "api_proposal_json_path" in result
    
    def test_all_files_created(self, temp_output_dir):
        """Test that all expected files are created."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        # Verify all paths exist
        for key, path_str in result.items():
            if key.endswith("_path"):
                path = Path(path_str)
                assert path.exists(), f"File not created: {path}"
                assert path.stat().st_size > 0, f"File is empty: {path}"
    
    def test_structure_json_valid(self, temp_output_dir):
        """Test that structure.json is valid JSON."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        structure_path = Path(result["structure_path"])
        structure_data = json.loads(structure_path.read_text())
        
        # Verify structure has expected fields
        assert "program_id" in structure_data
        assert "working_storage_items" in structure_data
        assert "procedure" in structure_data
        
        # Program ID should match
        assert structure_data["program_id"] == result["program_id"]
    
    def test_summary_contains_program_id(self, temp_output_dir):
        """Test that summary.md contains the program ID."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        summary_path = Path(result["summary_path"])
        summary_text = summary_path.read_text()
        
        # Should mention the program ID
        assert result["program_id"] in summary_text
    
    def test_data_classes_has_dataclass(self, temp_output_dir):
        """Test that data_classes.py contains @dataclass."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        dataclasses_path = Path(result["data_classes_path"])
        dataclasses_code = dataclasses_path.read_text()
        
        # Should have dataclass decorator
        assert "@dataclass" in dataclasses_code
        assert "from dataclasses import dataclass" in dataclasses_code
    
    def test_paragraph_functions_has_functions(self, temp_output_dir):
        """Test that paragraph_functions.py contains function definitions."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        functions_path = Path(result["paragraph_functions_path"])
        functions_code = functions_path.read_text()
        
        # Should have function definitions
        assert "def " in functions_code
        # Should have some COBOL paragraph name pattern
        # (bankacct has paragraphs like MAIN-PARA, INIT-PARA, etc.)
    
    def test_api_proposal_md_has_content(self, temp_output_dir):
        """Test that api_proposal.md has API-related content."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        api_md_path = Path(result["api_proposal_md_path"])
        api_md = api_md_path.read_text()
        
        # Should mention API or endpoints
        assert "API" in api_md or "api" in api_md.lower()
        assert "endpoint" in api_md.lower() or "GET" in api_md or "POST" in api_md
    
    def test_api_proposal_json_valid(self, temp_output_dir):
        """Test that api_proposal.json is valid JSON."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        api_json_path = Path(result["api_proposal_json_path"])
        api_json_data = json.loads(api_json_path.read_text())
        
        # Should have expected structure
        assert isinstance(api_json_data, dict)
        # Likely has endpoints or program_id
        assert "endpoints" in api_json_data or "program_id" in api_json_data
    
    def test_output_directory_structure(self, temp_output_dir):
        """Test that output directory has correct structure."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        program_id = result["program_id"]
        program_dir = Path(temp_output_dir) / program_id
        
        # Directory should exist
        assert program_dir.exists()
        assert program_dir.is_dir()
        
        # Should contain expected files
        expected_files = [
            "structure.json",
            "summary.md",
            "data_classes.py",
            "paragraph_functions.py",
            "api_proposal.md",
            "api_proposal.json",
        ]
        
        for filename in expected_files:
            file_path = program_dir / filename
            assert file_path.exists(), f"Missing file: {filename}"
    
    def test_modernize_calcint(self, temp_output_dir):
        """Test full pipeline on calcint.cob sample (smaller file)."""
        if not CALCINT_PATH.exists():
            pytest.skip(f"Sample file not found: {CALCINT_PATH}")
        
        result = modernize_cobol_file(
            str(CALCINT_PATH),
            temp_output_dir
        )
        
        # Check result has expected keys
        assert "program_id" in result
        assert result["program_id"] is not None
        
        # Verify all files created
        for key, path_str in result.items():
            if key.endswith("_path"):
                path = Path(path_str)
                assert path.exists()
    
    def test_with_specific_paragraphs(self, temp_output_dir):
        """Test pipeline with specific paragraph selection."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir,
            paragraphs_for_functions=["MAIN-PARA", "INIT-PARA"]
        )
        
        # Should complete successfully
        assert "paragraph_functions_path" in result
        
        functions_path = Path(result["paragraph_functions_path"])
        functions_code = functions_path.read_text()
        
        # Should have function definitions
        assert "def " in functions_code
    
    def test_nonexistent_file_raises_error(self, temp_output_dir):
        """Test that nonexistent file raises error."""
        with pytest.raises(FileNotFoundError):
            modernize_cobol_file(
                "/nonexistent/file.cob",
                temp_output_dir
            )


# =============================================================================
# Content Validation Tests
# =============================================================================

class TestGeneratedContent:
    """Tests validating the content of generated artifacts."""
    
    def test_structure_has_divisions(self, temp_output_dir):
        """Test that structure includes division information."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        structure_path = Path(result["structure_path"])
        structure_data = json.loads(structure_path.read_text())
        
        # Should have divisions
        assert "divisions" in structure_data
        divisions = structure_data["divisions"]
        assert len(divisions) > 0
    
    def test_data_classes_has_type_hints(self, temp_output_dir):
        """Test that data classes include Python type hints."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        dataclasses_path = Path(result["data_classes_path"])
        dataclasses_code = dataclasses_path.read_text()
        
        # Should have type hints (str, int, Decimal, etc.)
        has_types = any(
            type_hint in dataclasses_code
            for type_hint in ["str", "int", "Decimal", "float"]
        )
        assert has_types
    
    def test_summary_has_sections(self, temp_output_dir):
        """Test that summary has markdown sections."""
        if not BANKACCT_PATH.exists():
            pytest.skip(f"Sample file not found: {BANKACCT_PATH}")
        
        result = modernize_cobol_file(
            str(BANKACCT_PATH),
            temp_output_dir
        )
        
        summary_path = Path(result["summary_path"])
        summary_text = summary_path.read_text()
        
        # Should have markdown headers
        assert "#" in summary_text


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
