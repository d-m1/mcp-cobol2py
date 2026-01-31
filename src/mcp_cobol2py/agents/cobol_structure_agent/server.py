"""
COBOL Structure Agent - MCP Server

An MCP server exposing deterministic COBOL structure extraction tools.
No LLM calls — purely wraps the core extractor from Phase 1.

Tools:
- extract_structure: Extract full program structure from COBOL source
- list_copybooks: List COPY statement references in COBOL source
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions

from mcp_cobol2py.core.simple_structure_extractor import extract_structure as core_extract_structure


# =============================================================================
# Tool Definitions
# =============================================================================

EXTRACT_STRUCTURE_TOOL = types.Tool(
    name="extract_structure",
    description=(
        "Extract COBOL program structure (divisions, data items, paragraphs, "
        "copybooks) from raw COBOL source. Deterministic, no LLM."
    ),
    inputSchema={
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Full COBOL source code as a string",
            },
        },
        "required": ["source"],
    },
)

LIST_COPYBOOKS_TOOL = types.Tool(
    name="list_copybooks",
    description="List copybook references found in COBOL source. Deterministic, no LLM.",
    inputSchema={
        "type": "object",
        "properties": {
            "source": {
                "type": "string",
                "description": "Full COBOL source code as a string",
            },
        },
        "required": ["source"],
    },
)

# All tools exposed by this agent
TOOLS = [EXTRACT_STRUCTURE_TOOL, LIST_COPYBOOKS_TOOL]


# =============================================================================
# Tool Handlers (testable without MCP transport)
# =============================================================================

def handle_extract_structure(arguments: dict[str, Any]) -> dict[str, Any]:
    """
    Handle the extract_structure tool call.
    
    Args:
        arguments: Dict with "source" key containing COBOL source code.
    
    Returns:
        Dict representation of CobolProgramSummary.
    
    Raises:
        ValueError: If "source" argument is missing.
    """
    source = arguments.get("source")
    if source is None:
        raise ValueError("Missing required argument: 'source'")
    
    # Call the core extractor
    result = core_extract_structure(source)
    
    # Convert Pydantic model to dict
    return result.model_dump()


def handle_list_copybooks(arguments: dict[str, Any]) -> dict[str, Any]:
    """
    Handle the list_copybooks tool call.
    
    Args:
        arguments: Dict with "source" key containing COBOL source code.
    
    Returns:
        Dict with "copybooks" list containing name, line, and raw_statement.
    
    Raises:
        ValueError: If "source" argument is missing.
    """
    source = arguments.get("source")
    if source is None:
        raise ValueError("Missing required argument: 'source'")
    
    # Call the core extractor
    result = core_extract_structure(source)
    
    # Extract just the copybooks
    copybooks = [
        {
            "name": cb.name,
            "line": cb.location.line if cb.location else None,
            "raw_statement": cb.raw_statement,
        }
        for cb in result.copybooks
    ]
    
    return {"copybooks": copybooks}


def get_tools() -> list[types.Tool]:
    """Return list of tools exposed by this agent."""
    return TOOLS


# =============================================================================
# MCP Server Class
# =============================================================================

class CobolStructureAgent:
    """
    MCP agent for COBOL structure extraction.
    
    This agent wraps the deterministic core extractor and exposes it
    via MCP tools. No LLM calls are made.
    """
    
    def __init__(self) -> None:
        self.server = Server("cobol-structure-agent")
        self._setup_handlers()
    
    def _setup_handlers(self) -> None:
        """Register MCP handlers for tools."""
        
        @self.server.list_tools()
        async def list_tools() -> list[types.Tool]:
            """Return available tools."""
            return get_tools()
        
        @self.server.call_tool()
        async def call_tool(
            name: str,
            arguments: dict[str, Any] | None
        ) -> list[types.TextContent | types.ImageContent | types.EmbeddedResource]:
            """
            Handle tool calls.
            
            Dispatches to the appropriate handler based on tool name.
            """
            if arguments is None:
                arguments = {}
            
            try:
                if name == "extract_structure":
                    result = handle_extract_structure(arguments)
                elif name == "list_copybooks":
                    result = handle_list_copybooks(arguments)
                else:
                    raise ValueError(f"Unknown tool: {name}")
                
                # Return as pretty-printed JSON in TextContent
                return [
                    types.TextContent(
                        type="text",
                        text=json.dumps(result, indent=2),
                    )
                ]
            
            except Exception as e:
                # Return error as text content
                return [
                    types.TextContent(
                        type="text",
                        text=json.dumps({
                            "error": str(e),
                            "tool": name,
                        }),
                    )
                ]
    
    async def run(self) -> None:
        """Run the MCP server via stdio."""
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="cobol-structure-agent",
                    server_version="0.1.0",
                    capabilities=self.server.get_capabilities(
                        notification_options=NotificationOptions(),
                        experimental_capabilities={},
                    ),
                ),
            )


# =============================================================================
# Entry Point
# =============================================================================

async def run() -> None:
    """Async entry point for the MCP server."""
    agent = CobolStructureAgent()
    await agent.run()


def main() -> None:
    """Main entry point for the MCP server."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
