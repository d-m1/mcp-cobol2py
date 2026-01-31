"""
Integration Agent - MCP Server

An MCP server that proposes API designs for modernized COBOL programs.
Generates FastAPI-style endpoint proposals and OpenAPI-like schemas.

Tools:
- propose_api: Propose Python API surface and schema for COBOL program
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions


# =============================================================================
# LLM Client (reused pattern)
# =============================================================================

class LLMClient:
    """
    Abstraction over LLM providers (Anthropic, OpenAI, Azure OpenAI).
    
    Detects available API keys and uses the appropriate provider.
    Priority: Anthropic → Azure OpenAI → OpenAI → None
    """
    
    def __init__(self) -> None:
        self.provider: str | None = None
        self.client: Any = None
        self.model: str | None = None
        
        # Try Anthropic first
        anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
        if anthropic_key:
            try:
                import anthropic
                self.client = anthropic.Anthropic(api_key=anthropic_key)
                self.provider = "anthropic"
                self.model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
            except ImportError:
                pass
        
        # Try Azure OpenAI next
        if not self.provider:
            azure_key = os.environ.get("AZURE_OPENAI_API_KEY")
            azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
            if azure_key and azure_endpoint:
                try:
                    import openai
                    self.client = openai.AzureOpenAI(
                        api_key=azure_key,
                        azure_endpoint=azure_endpoint,
                        api_version=os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
                    )
                    self.provider = "azure_openai"
                    # Azure uses deployment name instead of model name
                    self.model = os.environ.get("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4")
                except ImportError:
                    pass
        
        # Fall back to standard OpenAI
        if not self.provider:
            openai_key = os.environ.get("OPENAI_API_KEY")
            if openai_key:
                try:
                    import openai
                    self.client = openai.OpenAI(api_key=openai_key)
                    self.provider = "openai"
                    self.model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
                except ImportError:
                    pass
    
    @property
    def is_available(self) -> bool:
        """Check if an LLM provider is available."""
        return self.provider is not None and self.client is not None
    
    async def complete(self, prompt: str, max_tokens: int = 2048, response_format: dict | None = None) -> str:
        """Get a completion from the LLM."""
        if not self.is_available:
            raise RuntimeError("No LLM provider available")
        
        if self.provider == "anthropic":
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}]
                )
            )
            return response.content[0].text
        
        elif self.provider in ("openai", "azure_openai"):
            loop = asyncio.get_event_loop()
            
            # Build kwargs with optional response_format
            kwargs = {
                "model": self.model,
                "max_completion_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]
            }
            if response_format is not None:
                kwargs["response_format"] = response_format
            
            response = await loop.run_in_executor(
                None,
                lambda: self.client.chat.completions.create(**kwargs)
            )
            return response.choices[0].message.content
        
        raise RuntimeError(f"Unknown provider: {self.provider}")


# =============================================================================
# Tool Definitions
# =============================================================================

PROPOSE_API_TOOL = types.Tool(
    name="propose_api",
    description="Propose a Python API surface (e.g. FastAPI) and simple OpenAPI-like schema for a modernized version of the COBOL program.",
    inputSchema={
        "type": "object",
        "properties": {
            "structure": {
                "type": "object",
                "description": "CobolProgramSummary JSON (from cobol_structure_agent.extract_structure)",
            },
            "program_summary": {
                "type": "string",
                "description": "Optional Markdown/text summary from documentation_agent.generate_program_summary",
            },
            "python_data_classes": {
                "type": "string",
                "description": "Optional Python code from python_sketch_agent.propose_data_classes",
            },
            "python_paragraph_functions": {
                "type": "string",
                "description": "Optional Python code from python_sketch_agent.propose_paragraph_functions",
            },
            "format": {
                "type": "string",
                "enum": ["markdown", "json"],
                "default": "markdown",
                "description": "Output format: markdown narrative or JSON schema",
            },
        },
        "required": ["structure"],
    },
)

TOOLS = [PROPOSE_API_TOOL]


# =============================================================================
# Helper Functions
# =============================================================================

def get_tools() -> list[types.Tool]:
    """Return list of tools exposed by this agent."""
    return TOOLS


def extract_business_hints(structure: dict[str, Any]) -> dict[str, Any]:
    """Extract hints about business logic from structure."""
    ws_items = structure.get("working_storage_items", [])
    paragraphs = structure.get("procedure", {}).get("paragraphs", [])
    
    # Look for common business entities
    hints = {
        "has_account": False,
        "has_balance": False,
        "has_amount": False,
        "has_transaction": False,
        "has_customer": False,
        "has_date": False,
        "data_fields": [],
        "paragraph_names": [],
    }
    
    def check_item_and_children(item: dict[str, Any]) -> None:
        """Recursively check an item and its children."""
        name = item.get("name", "").upper()
        hints["data_fields"].append(name)
        
        if "ACCOUNT" in name or "ACCT" in name:
            hints["has_account"] = True
        if "BALANCE" in name or "BAL" in name:
            hints["has_balance"] = True
        if "AMOUNT" in name or "AMT" in name:
            hints["has_amount"] = True
        if "TRANSACTION" in name or "TRANS" in name or "TXN" in name:
            hints["has_transaction"] = True
        if "CUSTOMER" in name or "CUST" in name:
            hints["has_customer"] = True
        if "DATE" in name:
            hints["has_date"] = True
        
        # Recursively check children
        for child in item.get("children", []):
            check_item_and_children(child)
    
    # Check data items recursively
    for item in ws_items:
        check_item_and_children(item)
    
    # Check paragraph names for operations
    for para in paragraphs:
        name = para.get("name", "")
        hints["paragraph_names"].append(name)
    
    return hints


def extract_class_names(python_code: str) -> list[str]:
    """Extract class names from Python code."""
    if not python_code:
        return []
    
    class_pattern = re.compile(r'^class\s+([A-Z][A-Za-z0-9_]*)', re.MULTILINE)
    matches = class_pattern.findall(python_code)
    return matches


# =============================================================================
# Fallback (Deterministic) Generator
# =============================================================================

def generate_fallback_api_proposal(
    structure: dict[str, Any],
    fmt: str = "markdown"
) -> str:
    """Generate deterministic API proposal when no LLM is available."""
    program_id = structure.get("program_id", "UNKNOWN")
    hints = extract_business_hints(structure)
    
    ws_count = len(structure.get("working_storage_items", []))
    para_count = len(structure.get("procedure", {}).get("paragraphs", []))
    
    # Suggest endpoints based on hints
    endpoints = []
    
    if hints["has_account"] and hints["has_balance"]:
        endpoints.append({
            "method": "GET",
            "path": "/accounts/{account_id}",
            "summary": "Retrieve account details and balance",
            "request_model": None,
            "response_model": "Account",
        })
        
        if hints["has_amount"]:
            endpoints.append({
                "method": "POST",
                "path": "/accounts/{account_id}/transactions",
                "summary": "Process a transaction (deposit/withdrawal)",
                "request_model": "TransactionRequest",
                "response_model": "TransactionResponse",
            })
    
    if hints["has_customer"]:
        endpoints.append({
            "method": "GET",
            "path": "/customers/{customer_id}",
            "summary": "Retrieve customer information",
            "request_model": None,
            "response_model": "Customer",
        })
    
    # Generic fallback if no specific patterns detected
    if not endpoints:
        endpoints.append({
            "method": "POST",
            "path": "/execute",
            "summary": f"Execute {program_id} batch job",
            "request_model": "JobRequest",
            "response_model": "JobResponse",
        })
    
    notes = [
        "NOTE: Generated without AI - this is a template based on data field names.",
        "Review and refine based on actual business requirements.",
        f"Program has {ws_count} working storage items and {para_count} paragraphs.",
    ]
    
    if fmt == "markdown":
        return _format_fallback_markdown(program_id, endpoints, notes)
    else:  # json
        return json.dumps({
            "program_id": program_id,
            "endpoints": endpoints,
            "notes": notes,
        }, indent=2)


def _format_fallback_markdown(
    program_id: str,
    endpoints: list[dict[str, Any]],
    notes: list[str]
) -> str:
    """Format fallback proposal as Markdown."""
    lines = [
        f"# API Proposal for {program_id}",
        "",
        "## Proposed Endpoints",
        "",
    ]
    
    for ep in endpoints:
        lines.append(f"### {ep['method']} {ep['path']}")
        lines.append("")
        lines.append(f"**Summary:** {ep['summary']}")
        lines.append("")
        
        if ep["request_model"]:
            lines.append(f"**Request:** `{ep['request_model']}`")
        else:
            lines.append("**Request:** None (path parameters only)")
        
        lines.append(f"**Response:** `{ep['response_model']}`")
        lines.append("")
    
    lines.append("## Notes")
    lines.append("")
    for note in notes:
        lines.append(f"- {note}")
    
    lines.append("")
    lines.append("## Example FastAPI Implementation")
    lines.append("")
    lines.append("```python")
    lines.append("from fastapi import FastAPI, HTTPException")
    lines.append("from pydantic import BaseModel")
    lines.append("")
    lines.append("app = FastAPI()")
    lines.append("")
    
    # Add one example endpoint
    if endpoints:
        ep = endpoints[0]
        lines.append(f'@app.{ep["method"].lower()}("{ep["path"]}")')
        
        if ep["method"] == "GET":
            path_params = re.findall(r'\{([^}]+)\}', ep['path'])
            param_str = ", ".join(f"{p}: str" for p in path_params)
            lines.append(f"async def {ep['path'].split('/')[-1]}({param_str}):")
        else:
            lines.append(f"async def {ep['path'].split('/')[-1]}(request: {ep['request_model']}):")
        
        lines.append("    # TODO: Implement business logic")
        lines.append("    pass")
    
    lines.append("```")
    lines.append("")
    
    return "\n".join(lines)


# =============================================================================
# LLM-Powered Generator
# =============================================================================

def build_api_proposal_prompt(
    structure: dict[str, Any],
    program_summary: str | None = None,
    python_data_classes: str | None = None,
    python_paragraph_functions: str | None = None,
    output_format: str = "markdown"
) -> str:
    """Build prompt for LLM to generate API proposal."""
    program_id = structure.get("program_id", "UNKNOWN")
    hints = extract_business_hints(structure)
    
    prompt = f"""Design a REST API for a modernized version of COBOL program: {program_id}

Context:
"""
    
    if program_summary:
        # Include first 500 chars of summary
        summary_snippet = program_summary[:500]
        prompt += f"\nProgram Summary:\n{summary_snippet}\n"
    
    # Extract class names from dataclasses
    class_names = []
    if python_data_classes:
        class_names = extract_class_names(python_data_classes)
    
    prompt += f"""
Business entities detected:
- Data items: {', '.join(hints['data_fields'][:10])}
"""
    
    if class_names:
        prompt += f"- Python dataclasses: {', '.join(class_names)}\n"
    
    prompt += f"- Key paragraphs: {', '.join(hints['paragraph_names'][:5])}\n"
    
    if output_format == "json":
        prompt += """

Your task: Propose a REST API design as a JSON object with the following structure:

{
  "program_id": "string",
  "endpoints": [
    {
      "method": "GET|POST|PUT|DELETE",
      "path": "string (e.g., /accounts/{account_id}/balance)",
      "summary": "string (brief description)",
      "request_model": "string or null",
      "response_model": "string"
    }
  ],
  "fastapi_example": "string (optional: 1-2 example FastAPI endpoint implementations)",
  "design_notes": [
    "string (authentication/authorization)",
    "string (idempotency for transactions)",
    "string (logging/audit)",
    "string (rate limiting)"
  ]
}

Return ONLY valid JSON matching this structure. Be pragmatic - this is a modernization proposal.
"""
    else:
        prompt += """

Your task: Propose a REST API design with:

1. **Endpoints** (3-5 endpoints)
   - HTTP method (GET, POST, PUT, DELETE)
   - Path with path parameters (e.g., `/accounts/{account_id}/balance`)
   - Brief summary of what it does
   - Request model name (if applicable)
   - Response model name

2. **FastAPI Implementation Sketch**
   - Show 1-2 example endpoint implementations
   - Use Pydantic models for request/response
   - Include error handling (HTTPException)

3. **Design Notes**
   - Authentication/authorization considerations
   - Idempotency for financial transactions
   - Logging/audit requirements
   - Rate limiting if needed

Output format: Markdown with clear sections.
Be pragmatic - this is a modernization proposal, not production code.
"""
    
    return prompt


# =============================================================================
# Handler Function (Testable without MCP transport)
# =============================================================================

async def handle_propose_api(
    arguments: dict[str, Any],
    llm_client: LLMClient | None = None
) -> list[types.TextContent]:
    """
    Handle the propose_api tool call.
    
    Args:
        arguments: Dict with "structure" (required), optional summary/code, "format".
        llm_client: Optional LLM client for AI-powered proposals.
    
    Returns:
        List containing TextContent with API proposal.
    """
    structure = arguments.get("structure")
    if structure is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'structure'"})
        )]
    
    program_summary = arguments.get("program_summary")
    python_data_classes = arguments.get("python_data_classes")
    python_paragraph_functions = arguments.get("python_paragraph_functions")
    fmt = arguments.get("format", "markdown")
    
    # Try LLM-powered generation
    if llm_client and llm_client.is_available:
        try:
            prompt = build_api_proposal_prompt(
                structure,
                program_summary,
                python_data_classes,
                python_paragraph_functions,
                fmt
            )
            
            # Use structured JSON output only when JSON format is requested
            response_format = {"type": "json_object"} if fmt == "json" else None
            proposal = await llm_client.complete(prompt, max_tokens=3000, response_format=response_format)
            
            # If JSON format requested but LLM returned markdown, try to extract
            if fmt == "json" and not proposal.strip().startswith("{"):
                # LLM likely returned markdown; use fallback JSON
                fallback = generate_fallback_api_proposal(structure, "json")
                note = "Note: LLM returned non-JSON format; using structured fallback.\n\n"
                return [types.TextContent(type="text", text=note + fallback)]
            
            return [types.TextContent(type="text", text=proposal)]
        
        except Exception as e:
            # Fall back to deterministic on error
            fallback = generate_fallback_api_proposal(structure, fmt)
            error_note = f"# LLM Error: {str(e)}\n\n"
            return [types.TextContent(type="text", text=error_note + fallback)]
    
    # Deterministic fallback
    proposal = generate_fallback_api_proposal(structure, fmt)
    return [types.TextContent(type="text", text=proposal)]


# =============================================================================
# MCP Server Class
# =============================================================================

class IntegrationAgent:
    """
    MCP agent for proposing API designs from COBOL programs.
    
    Uses LLM when available (ANTHROPIC_API_KEY or OPENAI_API_KEY),
    falls back to deterministic templates otherwise.
    """
    
    def __init__(self) -> None:
        self.server = Server("integration-agent")
        self.llm_client = LLMClient()
        self._setup_handlers()
    
    @property
    def llm_available(self) -> bool:
        """Check if LLM is available."""
        return self.llm_client.is_available
    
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
            """Handle tool calls."""
            if arguments is None:
                arguments = {}
            
            if name == "propose_api":
                return await handle_propose_api(arguments, self.llm_client)
            else:
                return [types.TextContent(
                    type="text",
                    text=json.dumps({"error": f"Unknown tool: {name}"})
                )]
    
    async def run(self) -> None:
        """Run the MCP server via stdio."""
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="integration-agent",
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
    agent = IntegrationAgent()
    await agent.run()


def main() -> None:
    """Main entry point for the MCP server."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
