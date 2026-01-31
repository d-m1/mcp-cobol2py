"""
Tests for Documentation Agent MCP server.

These tests verify tool registration and handler logic WITHOUT requiring
a real LLM API key. Tests focus on the deterministic fallback behavior.
"""

from __future__ import annotations

import pytest

from mcp_cobol2py.agents.documentation_agent.server import (
    get_tools,
    handle_generate_program_summary,
    handle_explain_paragraph,
    generate_fallback_summary,
    generate_fallback_paragraph_explanation,
    extract_structure_stats,
    find_paragraph,
    get_neighboring_paragraphs,
    DocumentationAgent,
    LLMClient,
    GENERATE_PROGRAM_SUMMARY_TOOL,
    EXPLAIN_PARAGRAPH_TOOL,
)


# =============================================================================
# Test Data
# =============================================================================

MINIMAL_STRUCTURE = {
    "program_id": "TESTPROG",
    "author": "PYTEST",
    "source_lines": 50,
    "divisions": [
        {"name": "IDENTIFICATION", "start_line": 1, "end_line": 5},
        {"name": "DATA", "start_line": 6, "end_line": 20},
        {"name": "PROCEDURE", "start_line": 21, "end_line": 50},
    ],
    "working_storage_items": [
        {"level": 1, "name": "WS-COUNTER", "pic": "PIC 9(5)", "value": "0", "location": {"line": 10}},
        {"level": 1, "name": "WS-NAME", "pic": "PIC X(20)", "value": None, "location": {"line": 11}},
    ],
    "file_section_items": [],
    "procedure": {
        "sections": [
            {"name": "MAIN-SECTION", "location": {"line": 22}, "paragraphs": ["INIT-PARA", "PROCESS-PARA"]},
        ],
        "paragraphs": [
            {"name": "INIT-PARA", "location": {"line": 23}, "section": "MAIN-SECTION"},
            {"name": "PROCESS-PARA", "location": {"line": 30}, "section": "MAIN-SECTION"},
            {"name": "CLEANUP-PARA", "location": {"line": 40}, "section": None},
        ],
    },
    "copybooks": [
        {"name": "CUSTCOPY", "raw_statement": "COPY CUSTCOPY.", "location": {"line": 8}},
    ],
    "extraction_notes": [],
}


# =============================================================================
# Tool Registration Tests
# =============================================================================

class TestToolRegistration:
    """Tests verifying that tools are properly defined."""
    
    def test_get_tools_returns_two_tools(self):
        """get_tools() should return exactly two tools."""
        tools = get_tools()
        assert len(tools) == 2
    
    def test_generate_program_summary_tool_defined(self):
        """generate_program_summary tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "generate_program_summary" in tool_names
    
    def test_explain_paragraph_tool_defined(self):
        """explain_paragraph tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "explain_paragraph" in tool_names
    
    def test_generate_program_summary_has_correct_schema(self):
        """generate_program_summary tool should have correct input schema."""
        tool = GENERATE_PROGRAM_SUMMARY_TOOL
        
        assert tool.name == "generate_program_summary"
        assert "summary" in tool.description.lower()
        assert tool.inputSchema["type"] == "object"
        assert "structure" in tool.inputSchema["properties"]
        assert "source" in tool.inputSchema["properties"]
        assert "format" in tool.inputSchema["properties"]
        assert "structure" in tool.inputSchema["required"]
    
    def test_explain_paragraph_has_correct_schema(self):
        """explain_paragraph tool should have correct input schema."""
        tool = EXPLAIN_PARAGRAPH_TOOL
        
        assert tool.name == "explain_paragraph"
        assert "paragraph" in tool.description.lower()
        assert tool.inputSchema["type"] == "object"
        assert "structure" in tool.inputSchema["properties"]
        assert "paragraph_name" in tool.inputSchema["properties"]
        assert "structure" in tool.inputSchema["required"]
        assert "paragraph_name" in tool.inputSchema["required"]
    
    def test_format_property_has_enum(self):
        """Format property should have enum with markdown and text."""
        tool = GENERATE_PROGRAM_SUMMARY_TOOL
        format_prop = tool.inputSchema["properties"]["format"]
        
        assert format_prop["type"] == "string"
        assert "markdown" in format_prop["enum"]
        assert "text" in format_prop["enum"]


# =============================================================================
# Helper Function Tests
# =============================================================================

class TestHelperFunctions:
    """Tests for helper functions."""
    
    def test_extract_structure_stats(self):
        """extract_structure_stats should extract key statistics."""
        stats = extract_structure_stats(MINIMAL_STRUCTURE)
        
        assert stats["program_id"] == "TESTPROG"
        assert stats["author"] == "PYTEST"
        assert stats["source_lines"] == 50
        assert stats["division_count"] == 3
        assert "IDENTIFICATION" in stats["division_names"]
        assert stats["working_storage_count"] == 2
        assert stats["paragraph_count"] == 3
        assert stats["copybook_count"] == 1
    
    def test_find_paragraph_exists(self):
        """find_paragraph should find existing paragraph."""
        para = find_paragraph(MINIMAL_STRUCTURE, "INIT-PARA")
        
        assert para is not None
        assert para["name"] == "INIT-PARA"
        assert para["location"]["line"] == 23
    
    def test_find_paragraph_case_insensitive(self):
        """find_paragraph should be case-insensitive."""
        para = find_paragraph(MINIMAL_STRUCTURE, "init-para")
        
        assert para is not None
        assert para["name"] == "INIT-PARA"
    
    def test_find_paragraph_not_found(self):
        """find_paragraph should return None for non-existent paragraph."""
        para = find_paragraph(MINIMAL_STRUCTURE, "NONEXISTENT")
        assert para is None
    
    def test_get_neighboring_paragraphs(self):
        """get_neighboring_paragraphs should return before and after."""
        before, after = get_neighboring_paragraphs(MINIMAL_STRUCTURE, "PROCESS-PARA")
        
        assert "INIT-PARA" in before
        assert "CLEANUP-PARA" in after


# =============================================================================
# Fallback Generator Tests
# =============================================================================

class TestFallbackGenerators:
    """Tests for deterministic fallback generators."""
    
    def test_fallback_summary_markdown(self):
        """Fallback summary should include key info in markdown."""
        summary = generate_fallback_summary(MINIMAL_STRUCTURE, "markdown")
        
        assert "TESTPROG" in summary
        assert "PYTEST" in summary
        assert "50" in summary  # source lines
        assert "Working Storage Items: 2" in summary
        assert "Paragraphs: 3" in summary
        assert "no api key" in summary.lower()
    
    def test_fallback_summary_text(self):
        """Fallback summary should include key info in plain text."""
        summary = generate_fallback_summary(MINIMAL_STRUCTURE, "text")
        
        assert "TESTPROG" in summary
        assert "Working Storage Items: 2" in summary
        assert "no api key" in summary.lower()
        assert "**" not in summary  # No markdown formatting
    
    def test_fallback_paragraph_explanation_markdown(self):
        """Fallback paragraph explanation should include key info."""
        explanation = generate_fallback_paragraph_explanation(
            MINIMAL_STRUCTURE, "INIT-PARA", "markdown"
        )
        
        assert "INIT-PARA" in explanation
        assert "TESTPROG" in explanation
        assert "Line 23" in explanation
        assert "MAIN-SECTION" in explanation
        assert "no api key" in explanation.lower()
    
    def test_fallback_paragraph_explanation_not_found(self):
        """Fallback should handle non-existent paragraph."""
        explanation = generate_fallback_paragraph_explanation(
            MINIMAL_STRUCTURE, "NONEXISTENT", "markdown"
        )
        
        assert "Error" in explanation
        assert "not found" in explanation.lower()
    
    def test_fallback_paragraph_explanation_text(self):
        """Fallback paragraph explanation in text format."""
        explanation = generate_fallback_paragraph_explanation(
            MINIMAL_STRUCTURE, "PROCESS-PARA", "text"
        )
        
        assert "PROCESS-PARA" in explanation
        assert "Line 30" in explanation
        assert "**" not in explanation  # No markdown


# =============================================================================
# Handler Tests (without LLM)
# =============================================================================

class TestHandlersWithoutLLM:
    """Tests for handler functions without LLM client."""
    
    @pytest.mark.asyncio
    async def test_generate_program_summary_no_llm(self):
        """Handler should return fallback when no LLM."""
        result = await handle_generate_program_summary(
            {"structure": MINIMAL_STRUCTURE, "format": "text"},
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "TESTPROG" in result[0].text
        assert "no api key" in result[0].text.lower()
    
    @pytest.mark.asyncio
    async def test_explain_paragraph_no_llm(self):
        """Handler should return fallback when no LLM."""
        result = await handle_explain_paragraph(
            {"structure": MINIMAL_STRUCTURE, "paragraph_name": "INIT-PARA", "format": "text"},
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "INIT-PARA" in result[0].text
        assert "no api key" in result[0].text.lower()
    
    @pytest.mark.asyncio
    async def test_generate_program_summary_missing_structure(self):
        """Handler should return error for missing structure."""
        result = await handle_generate_program_summary({}, llm_client=None)
        
        assert len(result) == 1
        assert "error" in result[0].text.lower()
        assert "structure" in result[0].text.lower()
    
    @pytest.mark.asyncio
    async def test_explain_paragraph_missing_paragraph_name(self):
        """Handler should return error for missing paragraph_name."""
        result = await handle_explain_paragraph(
            {"structure": MINIMAL_STRUCTURE},
            llm_client=None
        )
        
        assert len(result) == 1
        assert "error" in result[0].text.lower()
        assert "paragraph_name" in result[0].text.lower()


# =============================================================================
# LLM Client Tests
# =============================================================================

class TestLLMClient:
    """Tests for LLM client abstraction."""
    
    def test_llm_client_no_keys(self, monkeypatch):
        """LLM client should not be available without API keys."""
        # Clear any existing keys
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        
        client = LLMClient()
        assert not client.is_available
        assert client.provider is None
    
    def test_llm_client_detects_no_provider(self, monkeypatch):
        """LLM client should gracefully handle missing keys."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        
        client = LLMClient()
        
        # Calling complete should raise
        with pytest.raises(RuntimeError, match="No LLM provider"):
            import asyncio
            asyncio.get_event_loop().run_until_complete(client.complete("test"))


# =============================================================================
# Agent Class Tests
# =============================================================================

class TestDocumentationAgent:
    """Tests for the DocumentationAgent class."""
    
    def test_agent_instantiates(self):
        """Agent should instantiate without error."""
        agent = DocumentationAgent()
        assert agent.server is not None
    
    def test_agent_server_name(self):
        """Agent server should have correct name."""
        agent = DocumentationAgent()
        assert agent.server.name == "documentation-agent-v2"
    
    def test_agent_has_llm_available_property(self):
        """Agent should expose llm_available property."""
        agent = DocumentationAgent()
        # Property should exist and return a boolean
        assert isinstance(agent.llm_available, bool)


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for handler output format."""
    
    @pytest.mark.asyncio
    async def test_summary_output_contains_structural_info(self):
        """Summary should contain key structural information."""
        result = await handle_generate_program_summary(
            {"structure": MINIMAL_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        text = result[0].text
        
        # Should contain program info
        assert "TESTPROG" in text
        
        # Should contain counts
        assert "2" in text  # working storage items
        assert "3" in text  # paragraphs
    
    @pytest.mark.asyncio
    async def test_paragraph_explanation_contains_context(self):
        """Paragraph explanation should contain context info."""
        result = await handle_explain_paragraph(
            {
                "structure": MINIMAL_STRUCTURE,
                "paragraph_name": "PROCESS-PARA",
                "format": "markdown"
            },
            llm_client=None
        )
        
        text = result[0].text
        
        # Should contain paragraph info
        assert "PROCESS-PARA" in text
        assert "30" in text  # line number
        
        # Should contain context about neighbors
        assert "INIT-PARA" in text or "CLEANUP-PARA" in text
    
    @pytest.mark.asyncio
    async def test_format_affects_output(self):
        """Different formats should produce different output styles."""
        markdown_result = await handle_generate_program_summary(
            {"structure": MINIMAL_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        text_result = await handle_generate_program_summary(
            {"structure": MINIMAL_STRUCTURE, "format": "text"},
            llm_client=None
        )
        
        markdown_text = markdown_result[0].text
        plain_text = text_result[0].text
        
        # Markdown should have markdown formatting
        assert "#" in markdown_text or "**" in markdown_text
        
        # Plain text should not have markdown headers
        assert plain_text.startswith("Program Summary:")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
