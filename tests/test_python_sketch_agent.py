"""
Tests for Python Sketch Agent MCP server.

These tests verify tool registration and handler logic WITHOUT requiring
a real LLM API key. Tests focus on the deterministic fallback behavior.
"""

from __future__ import annotations

import pytest

from mcp_cobol2py.agents.python_sketch_agent.server import (
    get_tools,
    handle_propose_data_classes,
    handle_propose_paragraph_functions,
    generate_fallback_data_classes,
    generate_fallback_paragraph_functions,
    cobol_name_to_python,
    cobol_name_to_class,
    guess_python_type,
    extract_data_items_summary,
    extract_paragraphs_summary,
    PythonSketchAgent,
    LLMClient,
    PROPOSE_DATA_CLASSES_TOOL,
    PROPOSE_PARAGRAPH_FUNCTIONS_TOOL,
)


# =============================================================================
# Test Data
# =============================================================================

MINIMAL_STRUCTURE = {
    "program_id": "DEMO",
    "author": "TEST",
    "source_lines": 100,
    "divisions": [
        {"name": "IDENTIFICATION", "start_line": 1, "end_line": 5},
        {"name": "DATA", "start_line": 6, "end_line": 30},
        {"name": "PROCEDURE", "start_line": 31, "end_line": 100},
    ],
    "working_storage_items": [
        {
            "level": 1,
            "name": "WS-CUSTOMER-RECORD",
            "pic": None,
            "value": None,
            "location": {"line": 10},
            "children": [
                {
                    "level": 5,
                    "name": "WS-CUSTOMER-ID",
                    "pic": "PIC 9(10)",
                    "value": "0",
                    "location": {"line": 11},
                    "children": [],
                },
                {
                    "level": 5,
                    "name": "WS-CUSTOMER-NAME",
                    "pic": "PIC X(30)",
                    "value": None,
                    "location": {"line": 12},
                    "children": [],
                },
                {
                    "level": 5,
                    "name": "WS-BALANCE",
                    "pic": "PIC S9(9)V99",
                    "value": None,
                    "location": {"line": 13},
                    "children": [],
                },
            ],
        },
        {
            "level": 77,
            "name": "WS-EOF-FLAG",
            "pic": "PIC X",
            "value": "'N'",
            "location": {"line": 15},
            "children": [],
        },
    ],
    "file_section_items": [],
    "procedure": {
        "sections": [
            {"name": "MAIN-SECTION", "location": {"line": 32}, "paragraphs": ["INIT-PARA", "PROCESS-PARA"]},
        ],
        "paragraphs": [
            {"name": "INIT-PARA", "location": {"line": 35}, "section": "MAIN-SECTION"},
            {"name": "PROCESS-PARA", "location": {"line": 45}, "section": "MAIN-SECTION"},
            {"name": "READ-CUSTOMER", "location": {"line": 60}, "section": None},
            {"name": "WRITE-OUTPUT", "location": {"line": 75}, "section": None},
            {"name": "CLEANUP-PARA", "location": {"line": 90}, "section": None},
        ],
    },
    "copybooks": [],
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
    
    def test_propose_data_classes_tool_defined(self):
        """propose_data_classes tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "propose_data_classes" in tool_names
    
    def test_propose_paragraph_functions_tool_defined(self):
        """propose_paragraph_functions tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "propose_paragraph_functions" in tool_names
    
    def test_propose_data_classes_has_correct_schema(self):
        """propose_data_classes tool should have correct input schema."""
        tool = PROPOSE_DATA_CLASSES_TOOL
        
        assert tool.name == "propose_data_classes"
        assert "dataclass" in tool.description.lower()
        assert tool.inputSchema["type"] == "object"
        assert "structure" in tool.inputSchema["properties"]
        assert "format" in tool.inputSchema["properties"]
        assert "structure" in tool.inputSchema["required"]
    
    def test_propose_paragraph_functions_has_correct_schema(self):
        """propose_paragraph_functions tool should have correct input schema."""
        tool = PROPOSE_PARAGRAPH_FUNCTIONS_TOOL
        
        assert tool.name == "propose_paragraph_functions"
        assert "function" in tool.description.lower()
        assert tool.inputSchema["type"] == "object"
        assert "structure" in tool.inputSchema["properties"]
        assert "paragraphs" in tool.inputSchema["properties"]
        assert "format" in tool.inputSchema["properties"]
        assert "structure" in tool.inputSchema["required"]
    
    def test_format_property_has_enum(self):
        """Format property should have enum with python and markdown."""
        tool = PROPOSE_DATA_CLASSES_TOOL
        format_prop = tool.inputSchema["properties"]["format"]
        
        assert format_prop["type"] == "string"
        assert "python" in format_prop["enum"]
        assert "markdown" in format_prop["enum"]


# =============================================================================
# Helper Function Tests
# =============================================================================

class TestHelperFunctions:
    """Tests for helper functions."""
    
    def test_cobol_name_to_python(self):
        """COBOL names should convert to snake_case."""
        assert cobol_name_to_python("WS-CUSTOMER-NAME") == "ws_customer_name"
        assert cobol_name_to_python("MAIN-PARA") == "main_para"
        assert cobol_name_to_python("EOF-FLAG") == "eof_flag"
    
    def test_cobol_name_to_class(self):
        """COBOL names should convert to PascalCase."""
        assert cobol_name_to_class("WS-CUSTOMER-RECORD") == "WsCustomerRecord"
        assert cobol_name_to_class("MAIN-PARA") == "MainPara"
        assert cobol_name_to_class("EOF-FLAG") == "EofFlag"
    
    def test_guess_python_type_alphanumeric(self):
        """PIC X should map to str."""
        item = {"name": "TEST", "pic": "PIC X(20)"}
        assert guess_python_type(item) == "str"
    
    def test_guess_python_type_numeric(self):
        """PIC 9 should map to int."""
        item = {"name": "TEST", "pic": "PIC 9(5)"}
        assert guess_python_type(item) == "int"
    
    def test_guess_python_type_decimal(self):
        """PIC with V should map to Decimal."""
        item = {"name": "TEST", "pic": "PIC S9(9)V99"}
        assert guess_python_type(item) == "Decimal"
    
    def test_guess_python_type_group(self):
        """Group item (no PIC) with children should map to class name."""
        item = {"name": "WS-RECORD", "pic": None, "children": [{"name": "FIELD"}]}
        assert guess_python_type(item) == "WsRecord"
    
    def test_extract_data_items_summary(self):
        """Should extract summaries of data items."""
        summaries = extract_data_items_summary(MINIMAL_STRUCTURE)
        
        assert len(summaries) == 2  # WS-CUSTOMER-RECORD and WS-EOF-FLAG
        
        # Check first item (group)
        customer_record = summaries[0]
        assert customer_record["name"] == "WS-CUSTOMER-RECORD"
        assert customer_record["python_name"] == "ws_customer_record"
        assert len(customer_record["children"]) == 3
    
    def test_extract_paragraphs_summary(self):
        """Should extract summaries of paragraphs."""
        summaries = extract_paragraphs_summary(MINIMAL_STRUCTURE)
        
        assert len(summaries) == 5
        
        init_para = summaries[0]
        assert init_para["name"] == "INIT-PARA"
        assert init_para["python_name"] == "init_para"
        assert init_para["line"] == 35
        assert init_para["section"] == "MAIN-SECTION"
    
    def test_extract_paragraphs_summary_filtered(self):
        """Should filter paragraphs when names provided."""
        summaries = extract_paragraphs_summary(
            MINIMAL_STRUCTURE,
            filter_names=["INIT-PARA", "CLEANUP-PARA"]
        )
        
        assert len(summaries) == 2
        names = [s["name"] for s in summaries]
        assert "INIT-PARA" in names
        assert "CLEANUP-PARA" in names


# =============================================================================
# Fallback Generator Tests
# =============================================================================

class TestFallbackGenerators:
    """Tests for deterministic fallback generators."""
    
    def test_fallback_data_classes_contains_header(self):
        """Fallback should include warning header."""
        code = generate_fallback_data_classes(MINIMAL_STRUCTURE)
        
        assert "Generated without AI" in code
        assert "DEMO" in code  # program_id
    
    def test_fallback_data_classes_has_imports(self):
        """Fallback should include necessary imports."""
        code = generate_fallback_data_classes(MINIMAL_STRUCTURE)
        
        assert "from dataclasses import dataclass" in code
        assert "from decimal import Decimal" in code
    
    def test_fallback_data_classes_has_dataclass_decorator(self):
        """Fallback should generate @dataclass decorators."""
        code = generate_fallback_data_classes(MINIMAL_STRUCTURE)
        
        assert "@dataclass" in code
    
    def test_fallback_data_classes_has_class_definitions(self):
        """Fallback should generate class definitions."""
        code = generate_fallback_data_classes(MINIMAL_STRUCTURE)
        
        assert "class WsCustomerRecord:" in code
        assert "class WsEofFlag:" in code
    
    def test_fallback_data_classes_has_fields(self):
        """Fallback should generate fields with types."""
        code = generate_fallback_data_classes(MINIMAL_STRUCTURE)
        
        # Check for fields from WS-CUSTOMER-RECORD children
        assert "ws_customer_id: int" in code
        assert "ws_customer_name: str" in code
        assert "ws_balance: Decimal" in code
    
    def test_fallback_paragraph_functions_contains_header(self):
        """Fallback should include warning header."""
        code = generate_fallback_paragraph_functions(MINIMAL_STRUCTURE)
        
        assert "Generated without AI" in code
        assert "DEMO" in code  # program_id
    
    def test_fallback_paragraph_functions_has_context_protocol(self):
        """Fallback should include ProgramContext protocol."""
        code = generate_fallback_paragraph_functions(MINIMAL_STRUCTURE)
        
        assert "class ProgramContext" in code
        assert "Protocol" in code
    
    def test_fallback_paragraph_functions_has_function_defs(self):
        """Fallback should generate function definitions."""
        code = generate_fallback_paragraph_functions(MINIMAL_STRUCTURE)
        
        assert "def init_para(" in code
        assert "def process_para(" in code
        assert "def read_customer(" in code
        assert "def cleanup_para(" in code
    
    def test_fallback_paragraph_functions_has_docstrings(self):
        """Fallback should generate docstrings with COBOL info."""
        code = generate_fallback_paragraph_functions(MINIMAL_STRUCTURE)
        
        assert "COBOL paragraph: INIT-PARA" in code
        assert "line 35" in code
    
    def test_fallback_paragraph_functions_has_todos(self):
        """Fallback should include TODO comments."""
        code = generate_fallback_paragraph_functions(MINIMAL_STRUCTURE)
        
        assert "TODO:" in code
    
    def test_fallback_paragraph_functions_filtered(self):
        """Fallback should respect paragraph filter."""
        code = generate_fallback_paragraph_functions(
            MINIMAL_STRUCTURE,
            filter_paragraphs=["INIT-PARA"]
        )
        
        assert "def init_para(" in code
        assert "def process_para(" not in code


# =============================================================================
# Handler Tests (without LLM)
# =============================================================================

class TestHandlersWithoutLLM:
    """Tests for handler functions without LLM client."""
    
    @pytest.mark.asyncio
    async def test_propose_data_classes_no_llm(self):
        """Handler should return fallback when no LLM."""
        result = await handle_propose_data_classes(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "@dataclass" in result[0].text
        assert "Generated without AI" in result[0].text
    
    @pytest.mark.asyncio
    async def test_propose_paragraph_functions_no_llm(self):
        """Handler should return fallback when no LLM."""
        result = await handle_propose_paragraph_functions(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "def " in result[0].text
        assert "Generated without AI" in result[0].text
    
    @pytest.mark.asyncio
    async def test_propose_data_classes_markdown_format(self):
        """Handler should wrap code in markdown fences when format=markdown."""
        result = await handle_propose_data_classes(
            {"structure": MINIMAL_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        assert "```python" in result[0].text
        assert "```" in result[0].text
    
    @pytest.mark.asyncio
    async def test_propose_paragraph_functions_with_filter(self):
        """Handler should respect paragraph filter."""
        result = await handle_propose_paragraph_functions(
            {
                "structure": MINIMAL_STRUCTURE,
                "paragraphs": ["INIT-PARA", "CLEANUP-PARA"],
                "format": "python",
            },
            llm_client=None
        )
        
        text = result[0].text
        assert "def init_para(" in text
        assert "def cleanup_para(" in text
        assert "def process_para(" not in text
    
    @pytest.mark.asyncio
    async def test_propose_data_classes_missing_structure(self):
        """Handler should return error for missing structure."""
        result = await handle_propose_data_classes({}, llm_client=None)
        
        assert len(result) == 1
        assert "error" in result[0].text.lower()
        assert "structure" in result[0].text.lower()
    
    @pytest.mark.asyncio
    async def test_propose_paragraph_functions_missing_structure(self):
        """Handler should return error for missing structure."""
        result = await handle_propose_paragraph_functions({}, llm_client=None)
        
        assert len(result) == 1
        assert "error" in result[0].text.lower()


# =============================================================================
# LLM Client Tests
# =============================================================================

class TestLLMClient:
    """Tests for LLM client."""
    
    def test_llm_client_no_keys(self, monkeypatch):
        """LLM client should not be available without API keys."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        
        client = LLMClient()
        assert not client.is_available


# =============================================================================
# Agent Class Tests
# =============================================================================

class TestPythonSketchAgent:
    """Tests for the PythonSketchAgent class."""
    
    def test_agent_instantiates(self):
        """Agent should instantiate without error."""
        agent = PythonSketchAgent()
        assert agent.server is not None
    
    def test_agent_server_name(self):
        """Agent server should have correct name."""
        agent = PythonSketchAgent()
        assert agent.server.name == "python-sketch-agent"
    
    def test_agent_has_llm_available_property(self):
        """Agent should expose llm_available property."""
        agent = PythonSketchAgent()
        assert isinstance(agent.llm_available, bool)


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for generated code quality."""
    
    @pytest.mark.asyncio
    async def test_generated_dataclass_is_valid_python(self):
        """Generated dataclass code should be syntactically valid Python."""
        result = await handle_propose_data_classes(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        code = result[0].text
        
        # This should not raise SyntaxError
        compile(code, "<string>", "exec")
    
    @pytest.mark.asyncio
    async def test_generated_functions_are_valid_python(self):
        """Generated function code should be syntactically valid Python."""
        result = await handle_propose_paragraph_functions(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        code = result[0].text
        
        # This should not raise SyntaxError
        compile(code, "<string>", "exec")
    
    @pytest.mark.asyncio
    async def test_dataclass_code_contains_all_top_level_items(self):
        """Generated code should have classes for all top-level items."""
        result = await handle_propose_data_classes(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        code = result[0].text
        
        # Should have both top-level items
        assert "WsCustomerRecord" in code
        assert "WsEofFlag" in code
    
    @pytest.mark.asyncio
    async def test_function_code_contains_all_paragraphs(self):
        """Generated code should have functions for all paragraphs."""
        result = await handle_propose_paragraph_functions(
            {"structure": MINIMAL_STRUCTURE, "format": "python"},
            llm_client=None
        )
        
        code = result[0].text
        
        # Should have all paragraphs
        assert "init_para" in code
        assert "process_para" in code
        assert "read_customer" in code
        assert "write_output" in code
        assert "cleanup_para" in code


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
