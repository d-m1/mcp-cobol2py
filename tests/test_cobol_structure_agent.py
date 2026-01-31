"""
Tests for COBOL Structure Agent MCP server.

These tests verify tool registration and handler logic WITHOUT
running a full MCP stdio server.
"""

from __future__ import annotations

import pytest

from mcp_cobol2py.agents.cobol_structure_agent.server import (
    get_tools,
    handle_extract_structure,
    handle_list_copybooks,
    CobolStructureAgent,
    EXTRACT_STRUCTURE_TOOL,
    LIST_COPYBOOKS_TOOL,
)


# =============================================================================
# Test Data
# =============================================================================

MINIMAL_COBOL = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-NUM       PIC 9(3).
       PROCEDURE DIVISION.
       MAIN-PARA.
           STOP RUN.
"""

COBOL_WITH_COPYBOOKS = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. COPYTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY CUSTCOPY.
       COPY ACCTCOPY.
       01  WS-LOCAL       PIC X(10).
       PROCEDURE DIVISION.
       MAIN-PARA.
           STOP RUN.
"""


# =============================================================================
# Tool Registration Tests
# =============================================================================

class TestToolRegistration:
    """Tests verifying that tools are properly defined."""
    
    def test_get_tools_returns_two_tools(self):
        """get_tools() should return exactly two tools."""
        tools = get_tools()
        assert len(tools) == 2
    
    def test_extract_structure_tool_defined(self):
        """extract_structure tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "extract_structure" in tool_names
    
    def test_list_copybooks_tool_defined(self):
        """list_copybooks tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "list_copybooks" in tool_names
    
    def test_extract_structure_tool_has_correct_schema(self):
        """extract_structure tool should have correct input schema."""
        tool = EXTRACT_STRUCTURE_TOOL
        
        assert tool.name == "extract_structure"
        assert "Deterministic" in tool.description
        assert tool.inputSchema["type"] == "object"
        assert "source" in tool.inputSchema["properties"]
        assert tool.inputSchema["properties"]["source"]["type"] == "string"
        assert "source" in tool.inputSchema["required"]
    
    def test_list_copybooks_tool_has_correct_schema(self):
        """list_copybooks tool should have correct input schema."""
        tool = LIST_COPYBOOKS_TOOL
        
        assert tool.name == "list_copybooks"
        assert "Deterministic" in tool.description
        assert tool.inputSchema["type"] == "object"
        assert "source" in tool.inputSchema["properties"]
        assert "source" in tool.inputSchema["required"]


# =============================================================================
# Handler Logic Tests (without MCP transport)
# =============================================================================

class TestExtractStructureHandler:
    """Tests for the extract_structure handler logic."""
    
    def test_extracts_program_id(self):
        """Should extract PROGRAM-ID from source."""
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        assert result["program_id"] == "DEMO"
    
    def test_extracts_divisions(self):
        """Should find IDENTIFICATION, DATA, and PROCEDURE divisions."""
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        div_names = [d["name"] for d in result["divisions"]]
        
        assert "IDENTIFICATION" in div_names
        assert "DATA" in div_names
        assert "PROCEDURE" in div_names
    
    def test_extracts_working_storage_items(self):
        """Should find data items in WORKING-STORAGE."""
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        ws_items = result["working_storage_items"]
        
        assert len(ws_items) > 0
        item_names = [item["name"] for item in ws_items]
        assert "WS-NUM" in item_names
    
    def test_extracts_paragraphs(self):
        """Should find MAIN-PARA paragraph."""
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        paragraphs = result["procedure"]["paragraphs"]
        
        para_names = [p["name"] for p in paragraphs]
        assert "MAIN-PARA" in para_names
    
    def test_returns_dict(self):
        """Result should be a plain dict (JSON serializable)."""
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        assert isinstance(result, dict)
    
    def test_missing_source_raises_error(self):
        """Should raise ValueError if source is missing."""
        with pytest.raises(ValueError, match="Missing required argument"):
            handle_extract_structure({})
    
    def test_empty_source_handled(self):
        """Empty source should return valid structure with notes."""
        result = handle_extract_structure({"source": ""})
        assert result["program_id"] is None
        assert len(result["extraction_notes"]) > 0


class TestListCopybooksHandler:
    """Tests for the list_copybooks handler logic."""
    
    def test_no_copybooks_returns_empty_list(self):
        """Source without COPY statements should return empty copybooks list."""
        result = handle_list_copybooks({"source": MINIMAL_COBOL})
        
        assert "copybooks" in result
        assert result["copybooks"] == []
    
    def test_finds_copybooks(self):
        """Should find COPY statements in source."""
        result = handle_list_copybooks({"source": COBOL_WITH_COPYBOOKS})
        
        assert "copybooks" in result
        copybooks = result["copybooks"]
        assert len(copybooks) == 2
        
        names = [cb["name"] for cb in copybooks]
        assert "CUSTCOPY" in names
        assert "ACCTCOPY" in names
    
    def test_copybooks_have_line_numbers(self):
        """Each copybook should have a line number."""
        result = handle_list_copybooks({"source": COBOL_WITH_COPYBOOKS})
        
        for cb in result["copybooks"]:
            assert "line" in cb
            assert cb["line"] is not None
            assert cb["line"] > 0
    
    def test_copybooks_have_raw_statement(self):
        """Each copybook should have the raw COPY statement."""
        result = handle_list_copybooks({"source": COBOL_WITH_COPYBOOKS})
        
        for cb in result["copybooks"]:
            assert "raw_statement" in cb
            assert "COPY" in cb["raw_statement"]
    
    def test_returns_dict(self):
        """Result should be a plain dict."""
        result = handle_list_copybooks({"source": MINIMAL_COBOL})
        assert isinstance(result, dict)
    
    def test_missing_source_raises_error(self):
        """Should raise ValueError if source is missing."""
        with pytest.raises(ValueError, match="Missing required argument"):
            handle_list_copybooks({})


# =============================================================================
# Agent Class Tests
# =============================================================================

class TestCobolStructureAgent:
    """Tests for the CobolStructureAgent class."""
    
    def test_agent_instantiates(self):
        """Agent should instantiate without error."""
        agent = CobolStructureAgent()
        assert agent.server is not None
    
    def test_agent_server_name(self):
        """Agent server should have correct name."""
        agent = CobolStructureAgent()
        assert agent.server.name == "cobol-structure-agent"


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for tool output format."""
    
    def test_extract_structure_output_is_json_serializable(self):
        """extract_structure output should be JSON serializable."""
        import json
        
        result = handle_extract_structure({"source": MINIMAL_COBOL})
        json_str = json.dumps(result)
        
        assert isinstance(json_str, str)
        assert "DEMO" in json_str
    
    def test_list_copybooks_output_is_json_serializable(self):
        """list_copybooks output should be JSON serializable."""
        import json
        
        result = handle_list_copybooks({"source": COBOL_WITH_COPYBOOKS})
        json_str = json.dumps(result)
        
        assert isinstance(json_str, str)
        assert "CUSTCOPY" in json_str
    
    def test_both_tools_use_same_extractor(self):
        """Both tools should produce consistent results from same source."""
        extract_result = handle_extract_structure({"source": COBOL_WITH_COPYBOOKS})
        copybooks_result = handle_list_copybooks({"source": COBOL_WITH_COPYBOOKS})
        
        # Copybooks from extract_structure
        extract_copybooks = extract_result["copybooks"]
        
        # Copybooks from list_copybooks
        list_copybooks = copybooks_result["copybooks"]
        
        # Should have same count
        assert len(extract_copybooks) == len(list_copybooks)
        
        # Names should match
        extract_names = {cb["name"] for cb in extract_copybooks}
        list_names = {cb["name"] for cb in list_copybooks}
        assert extract_names == list_names


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
