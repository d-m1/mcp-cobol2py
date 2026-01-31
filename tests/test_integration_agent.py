"""
Tests for Integration Agent MCP server.

These tests verify tool registration and handler logic WITHOUT requiring
a real LLM API key. Tests focus on the deterministic fallback behavior.
"""

from __future__ import annotations

import json
import pytest

from mcp_cobol2py.agents.integration_agent.server import (
    get_tools,
    handle_propose_api,
    generate_fallback_api_proposal,
    extract_business_hints,
    extract_class_names,
    IntegrationAgent,
    LLMClient,
    PROPOSE_API_TOOL,
)


# =============================================================================
# Test Data
# =============================================================================

BANKING_STRUCTURE = {
    "program_id": "BANKACCT",
    "author": "TEST",
    "source_lines": 200,
    "divisions": [
        {"name": "IDENTIFICATION", "start_line": 1, "end_line": 5},
        {"name": "DATA", "start_line": 6, "end_line": 50},
        {"name": "PROCEDURE", "start_line": 51, "end_line": 200},
    ],
    "working_storage_items": [
        {
            "level": 1,
            "name": "WS-ACCOUNT-RECORD",
            "pic": None,
            "children": [
                {"level": 5, "name": "WS-ACCOUNT-ID", "pic": "PIC 9(10)", "children": []},
                {"level": 5, "name": "WS-BALANCE", "pic": "PIC S9(9)V99", "children": []},
                {"level": 5, "name": "WS-CUSTOMER-NAME", "pic": "PIC X(30)", "children": []},
            ],
        },
        {
            "level": 1,
            "name": "WS-TRANSACTION",
            "pic": None,
            "children": [
                {"level": 5, "name": "WS-TRANS-AMOUNT", "pic": "PIC S9(9)V99", "children": []},
                {"level": 5, "name": "WS-TRANS-DATE", "pic": "PIC 9(8)", "children": []},
            ],
        },
    ],
    "file_section_items": [],
    "procedure": {
        "sections": [],
        "paragraphs": [
            {"name": "INIT-PARA", "location": {"line": 60}, "section": None},
            {"name": "PROCESS-DEPOSIT", "location": {"line": 80}, "section": None},
            {"name": "PROCESS-WITHDRAWAL", "location": {"line": 100}, "section": None},
            {"name": "UPDATE-BALANCE", "location": {"line": 120}, "section": None},
        ],
    },
    "copybooks": [],
    "extraction_notes": [],
}

SAMPLE_DATACLASSES = """
from dataclasses import dataclass
from decimal import Decimal

@dataclass
class WsAccountRecord:
    ws_account_id: int
    ws_balance: Decimal
    ws_customer_name: str

@dataclass
class WsTransaction:
    ws_trans_amount: Decimal
    ws_trans_date: int
"""


# =============================================================================
# Tool Registration Tests
# =============================================================================

class TestToolRegistration:
    """Tests verifying that tools are properly defined."""
    
    def test_get_tools_returns_one_tool(self):
        """get_tools() should return exactly one tool."""
        tools = get_tools()
        assert len(tools) == 1
    
    def test_propose_api_tool_defined(self):
        """propose_api tool should be in the tools list."""
        tools = get_tools()
        tool_names = [t.name for t in tools]
        assert "propose_api" in tool_names
    
    def test_propose_api_has_correct_schema(self):
        """propose_api tool should have correct input schema."""
        tool = PROPOSE_API_TOOL
        
        assert tool.name == "propose_api"
        assert "api" in tool.description.lower()
        assert tool.inputSchema["type"] == "object"
        assert "structure" in tool.inputSchema["properties"]
        assert "program_summary" in tool.inputSchema["properties"]
        assert "python_data_classes" in tool.inputSchema["properties"]
        assert "python_paragraph_functions" in tool.inputSchema["properties"]
        assert "format" in tool.inputSchema["properties"]
        assert "structure" in tool.inputSchema["required"]
    
    def test_format_property_has_enum(self):
        """Format property should have enum with markdown and json."""
        tool = PROPOSE_API_TOOL
        format_prop = tool.inputSchema["properties"]["format"]
        
        assert format_prop["type"] == "string"
        assert "markdown" in format_prop["enum"]
        assert "json" in format_prop["enum"]


# =============================================================================
# Helper Function Tests
# =============================================================================

class TestHelperFunctions:
    """Tests for helper functions."""
    
    def test_extract_business_hints_finds_account(self):
        """Should detect account-related fields."""
        hints = extract_business_hints(BANKING_STRUCTURE)
        
        assert hints["has_account"] is True
        assert "WS-ACCOUNT-RECORD" in hints["data_fields"]
    
    def test_extract_business_hints_finds_balance(self):
        """Should detect balance fields."""
        hints = extract_business_hints(BANKING_STRUCTURE)
        
        assert hints["has_balance"] is True
    
    def test_extract_business_hints_finds_amount(self):
        """Should detect amount/transaction fields."""
        hints = extract_business_hints(BANKING_STRUCTURE)
        
        assert hints["has_amount"] is True
        assert hints["has_transaction"] is True
    
    def test_extract_business_hints_finds_date(self):
        """Should detect date fields."""
        hints = extract_business_hints(BANKING_STRUCTURE)
        
        assert hints["has_date"] is True
    
    def test_extract_class_names(self):
        """Should extract class names from Python code."""
        class_names = extract_class_names(SAMPLE_DATACLASSES)
        
        assert "WsAccountRecord" in class_names
        assert "WsTransaction" in class_names
    
    def test_extract_class_names_empty(self):
        """Should return empty list for no classes."""
        class_names = extract_class_names("")
        assert class_names == []


# =============================================================================
# Fallback Generator Tests
# =============================================================================

class TestFallbackGenerator:
    """Tests for deterministic fallback generator."""
    
    def test_fallback_contains_program_id(self):
        """Fallback should include program ID."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        assert "BANKACCT" in proposal
    
    def test_fallback_contains_api_proposal_heading(self):
        """Fallback should have clear heading."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        assert "API Proposal" in proposal or "api proposal" in proposal.lower()
    
    def test_fallback_suggests_account_endpoints(self):
        """Should suggest account-related endpoints for banking program."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        # Should suggest account endpoints
        assert "/accounts" in proposal.lower()
    
    def test_fallback_suggests_transaction_endpoints(self):
        """Should suggest transaction endpoints when amount/transaction detected."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        assert "transaction" in proposal.lower()
    
    def test_fallback_contains_without_ai_note(self):
        """Fallback should note it was generated without AI."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        assert "without ai" in proposal.lower() or "template" in proposal.lower()
    
    def test_fallback_json_format(self):
        """Should produce valid JSON when format=json."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "json")
        
        # Should be valid JSON
        data = json.loads(proposal)
        
        assert "program_id" in data
        assert data["program_id"] == "BANKACCT"
        assert "endpoints" in data
        assert isinstance(data["endpoints"], list)
        assert "notes" in data
    
    def test_fallback_json_has_endpoints(self):
        """JSON format should include endpoint details."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "json")
        data = json.loads(proposal)
        
        endpoints = data["endpoints"]
        assert len(endpoints) > 0
        
        # Check first endpoint structure
        ep = endpoints[0]
        assert "method" in ep
        assert "path" in ep
        assert "summary" in ep
    
    def test_fallback_markdown_has_fastapi_example(self):
        """Markdown format should include FastAPI code example."""
        proposal = generate_fallback_api_proposal(BANKING_STRUCTURE, "markdown")
        
        assert "```python" in proposal
        assert "FastAPI" in proposal or "fastapi" in proposal.lower()
        assert "@app" in proposal


# =============================================================================
# Handler Tests (without LLM)
# =============================================================================

class TestHandlersWithoutLLM:
    """Tests for handler functions without LLM client."""
    
    @pytest.mark.asyncio
    async def test_propose_api_no_llm(self):
        """Handler should return fallback when no LLM."""
        result = await handle_propose_api(
            {"structure": BANKING_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "BANKACCT" in result[0].text
        assert "api" in result[0].text.lower()
    
    @pytest.mark.asyncio
    async def test_propose_api_with_optional_inputs(self):
        """Handler should work with optional summary/code inputs."""
        result = await handle_propose_api(
            {
                "structure": BANKING_STRUCTURE,
                "program_summary": "Banking program for deposits/withdrawals",
                "python_data_classes": SAMPLE_DATACLASSES,
                "format": "markdown"
            },
            llm_client=None
        )
        
        assert len(result) == 1
        assert result[0].type == "text"
        assert "BANKACCT" in result[0].text
    
    @pytest.mark.asyncio
    async def test_propose_api_json_format(self):
        """Handler should return JSON when format=json."""
        result = await handle_propose_api(
            {"structure": BANKING_STRUCTURE, "format": "json"},
            llm_client=None
        )
        
        assert len(result) == 1
        text = result[0].text
        
        # Should be valid JSON
        data = json.loads(text)
        assert "program_id" in data or "endpoints" in data
    
    @pytest.mark.asyncio
    async def test_propose_api_missing_structure(self):
        """Handler should return error for missing structure."""
        result = await handle_propose_api({}, llm_client=None)
        
        assert len(result) == 1
        assert "error" in result[0].text.lower()
        assert "structure" in result[0].text.lower()


# =============================================================================
# LLM Client Tests
# =============================================================================

class TestLLMClient:
    """Tests for LLM client abstraction."""
    
    def test_llm_client_no_keys(self, monkeypatch):
        """LLM client should not be available without API keys."""
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        
        client = LLMClient()
        assert not client.is_available
        assert client.provider is None


# =============================================================================
# Agent Class Tests
# =============================================================================

class TestIntegrationAgent:
    """Tests for the IntegrationAgent class."""
    
    def test_agent_instantiates(self):
        """Agent should instantiate without error."""
        agent = IntegrationAgent()
        assert agent.server is not None
    
    def test_agent_server_name(self):
        """Agent server should have correct name."""
        agent = IntegrationAgent()
        assert agent.server.name == "integration-agent"
    
    def test_agent_has_llm_available_property(self):
        """Agent should expose llm_available property."""
        agent = IntegrationAgent()
        assert isinstance(agent.llm_available, bool)


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for API proposal output."""
    
    @pytest.mark.asyncio
    async def test_proposal_mentions_endpoints(self):
        """Proposal should mention specific endpoints."""
        result = await handle_propose_api(
            {"structure": BANKING_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        text = result[0].text.lower()
        
        # Should mention endpoints or API operations
        assert "endpoint" in text or "get" in text or "post" in text
    
    @pytest.mark.asyncio
    async def test_proposal_includes_http_methods(self):
        """Proposal should include HTTP methods."""
        result = await handle_propose_api(
            {"structure": BANKING_STRUCTURE, "format": "markdown"},
            llm_client=None
        )
        
        text = result[0].text
        
        # Should have HTTP methods
        has_methods = any(method in text for method in ["GET", "POST", "PUT", "DELETE"])
        assert has_methods
    
    @pytest.mark.asyncio
    async def test_json_format_is_parseable(self):
        """JSON format output should be valid JSON."""
        result = await handle_propose_api(
            {"structure": BANKING_STRUCTURE, "format": "json"},
            llm_client=None
        )
        
        text = result[0].text
        
        # Should parse as JSON without error
        data = json.loads(text)
        assert isinstance(data, dict)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
