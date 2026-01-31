"""
Documentation Agent - MCP Server

An MCP server that generates human-readable documentation from COBOL
program structure. Uses LLM when available, with deterministic fallback.

Tools:
- generate_program_summary: Generate overview of a COBOL program
- explain_paragraph: Explain purpose of a specific paragraph
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server, NotificationOptions
from mcp.server.models import InitializationOptions


# =============================================================================
# LLM Client Abstraction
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
    
    async def complete(self, prompt: str, max_tokens: int = 1024) -> str:
        """
        Get a completion from the LLM.
        
        Raises:
            RuntimeError: If no LLM provider is available.
        """
        if not self.is_available:
            raise RuntimeError("No LLM provider available")
        
        if self.provider == "anthropic":
            # Anthropic API is synchronous, run in executor
            import asyncio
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
            # OpenAI API (works for both standard and Azure OpenAI)
            import asyncio
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.chat.completions.create(
                    model=self.model,
                    max_completion_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}]
                )
            )
            return response.choices[0].message.content
        
        raise RuntimeError(f"Unknown provider: {self.provider}")


# =============================================================================
# Tool Definitions
# =============================================================================

GENERATE_PROGRAM_SUMMARY_TOOL = types.Tool(
    name="generate_program_summary",
    description="Generate a human-readable summary of a COBOL program from its extracted structure.",
    inputSchema={
        "type": "object",
        "properties": {
            "structure": {
                "type": "object",
                "description": "CobolProgramSummary JSON produced by cobol_structure_agent.extract_structure",
            },
            "source": {
                "type": "string",
                "description": "Optional COBOL source code (may be truncated).",
            },
            "format": {
                "type": "string",
                "enum": ["markdown", "text"],
                "default": "markdown",
                "description": "Output format: markdown or plain text.",
            },
        },
        "required": ["structure"],
    },
)

EXPLAIN_PARAGRAPH_TOOL = types.Tool(
    name="explain_paragraph",
    description="Explain the purpose of a specific COBOL paragraph, based on the program structure.",
    inputSchema={
        "type": "object",
        "properties": {
            "structure": {
                "type": "object",
                "description": "CobolProgramSummary JSON produced by cobol_structure_agent.extract_structure",
            },
            "paragraph_name": {
                "type": "string",
                "description": "Name of the paragraph to explain (e.g., 'MAIN-PARA').",
            },
            "source": {
                "type": "string",
                "description": "Optional COBOL source code (may be truncated).",
            },
            "format": {
                "type": "string",
                "enum": ["markdown", "text"],
                "default": "markdown",
                "description": "Output format: markdown or plain text.",
            },
        },
        "required": ["structure", "paragraph_name"],
    },
)

TOOLS = [GENERATE_PROGRAM_SUMMARY_TOOL, EXPLAIN_PARAGRAPH_TOOL]


# =============================================================================
# Helper Functions
# =============================================================================

def get_tools() -> list[types.Tool]:
    """Return list of tools exposed by this agent."""
    return TOOLS


def extract_structure_stats(structure: dict[str, Any]) -> dict[str, Any]:
    """Extract key statistics from the structure JSON."""
    program_id = structure.get("program_id", "UNKNOWN")
    author = structure.get("author")
    source_lines = structure.get("source_lines", 0)
    
    divisions = structure.get("divisions", [])
    division_names = [d.get("name", "?") for d in divisions]
    
    ws_items = structure.get("working_storage_items", [])
    file_items = structure.get("file_section_items", [])
    
    procedure = structure.get("procedure", {})
    paragraphs = procedure.get("paragraphs", [])
    sections = procedure.get("sections", [])
    
    copybooks = structure.get("copybooks", [])
    
    return {
        "program_id": program_id,
        "author": author,
        "source_lines": source_lines,
        "division_count": len(divisions),
        "division_names": division_names,
        "working_storage_count": len(ws_items),
        "file_section_count": len(file_items),
        "paragraph_count": len(paragraphs),
        "section_count": len(sections),
        "copybook_count": len(copybooks),
        "paragraphs": paragraphs,
        "sections": sections,
        "working_storage_items": ws_items,
        "copybooks": copybooks,
    }


def find_paragraph(structure: dict[str, Any], name: str) -> dict[str, Any] | None:
    """Find a paragraph by name in the structure."""
    procedure = structure.get("procedure", {})
    paragraphs = procedure.get("paragraphs", [])
    
    name_upper = name.upper()
    for para in paragraphs:
        if para.get("name", "").upper() == name_upper:
            return para
    return None


def get_neighboring_paragraphs(
    structure: dict[str, Any],
    name: str,
    context: int = 2
) -> tuple[list[str], list[str]]:
    """Get paragraphs before and after the named paragraph."""
    procedure = structure.get("procedure", {})
    paragraphs = procedure.get("paragraphs", [])
    
    names = [p.get("name", "") for p in paragraphs]
    name_upper = name.upper()
    
    try:
        idx = [n.upper() for n in names].index(name_upper)
    except ValueError:
        return [], []
    
    before = names[max(0, idx - context):idx]
    after = names[idx + 1:idx + 1 + context]
    
    return before, after


# =============================================================================
# Fallback (Deterministic) Generators
# =============================================================================

def generate_fallback_summary(
    structure: dict[str, Any],
    fmt: str = "markdown"
) -> str:
    """Generate deterministic summary when no LLM is available."""
    stats = extract_structure_stats(structure)
    
    if fmt == "markdown":
        lines = [
            f"# Program Summary: {stats['program_id']}",
            "",
        ]
        if stats["author"]:
            lines.append(f"**Author:** {stats['author']}")
        lines.extend([
            f"**Source Lines:** {stats['source_lines']}",
            f"**Divisions:** {', '.join(stats['division_names']) or 'None detected'}",
            "",
            "## Structure Overview",
            "",
            f"- Working Storage Items: {stats['working_storage_count']}",
            f"- File Section Items: {stats['file_section_count']}",
            f"- Sections: {stats['section_count']}",
            f"- Paragraphs: {stats['paragraph_count']}",
            f"- Copybooks: {stats['copybook_count']}",
            "",
        ])
        
        if stats["paragraphs"]:
            lines.append("## Paragraphs")
            lines.append("")
            for para in stats["paragraphs"][:10]:  # Limit to first 10
                location = para.get("location", {})
                line_num = location.get("line", "?")
                section = para.get("section", "")
                section_info = f" (in {section})" if section else ""
                lines.append(f"- `{para.get('name', '?')}` at line {line_num}{section_info}")
            if len(stats["paragraphs"]) > 10:
                lines.append(f"- ... and {len(stats['paragraphs']) - 10} more")
            lines.append("")
        
        lines.append("---")
        lines.append("*Note: AI-powered summary not available (no API key configured).*")
        
        return "\n".join(lines)
    
    else:  # plain text
        lines = [
            f"Program Summary: {stats['program_id']}",
        ]
        if stats["author"]:
            lines.append(f"Author: {stats['author']}")
        lines.extend([
            f"Source Lines: {stats['source_lines']}",
            f"Divisions: {', '.join(stats['division_names']) or 'None detected'}",
            "",
            "Structure:",
            f"  Working Storage Items: {stats['working_storage_count']}",
            f"  File Section Items: {stats['file_section_count']}",
            f"  Sections: {stats['section_count']}",
            f"  Paragraphs: {stats['paragraph_count']}",
            f"  Copybooks: {stats['copybook_count']}",
            "",
            "Note: AI-powered summary not available (no API key configured).",
        ])
        
        return "\n".join(lines)


def generate_fallback_paragraph_explanation(
    structure: dict[str, Any],
    paragraph_name: str,
    fmt: str = "markdown"
) -> str:
    """Generate deterministic paragraph explanation when no LLM is available."""
    stats = extract_structure_stats(structure)
    para = find_paragraph(structure, paragraph_name)
    before, after = get_neighboring_paragraphs(structure, paragraph_name)
    
    if para is None:
        if fmt == "markdown":
            return f"**Error:** Paragraph `{paragraph_name}` not found in program `{stats['program_id']}`."
        else:
            return f"Error: Paragraph '{paragraph_name}' not found in program '{stats['program_id']}'."
    
    location = para.get("location", {})
    line_num = location.get("line", "?")
    section = para.get("section")
    
    if fmt == "markdown":
        lines = [
            f"# Paragraph: {para.get('name', paragraph_name)}",
            "",
            f"**Program:** {stats['program_id']}",
            f"**Location:** Line {line_num}",
        ]
        if section:
            lines.append(f"**Section:** {section}")
        
        lines.extend([
            "",
            "## Context",
            "",
            f"- Total paragraphs in program: {stats['paragraph_count']}",
        ])
        
        if before:
            lines.append(f"- Preceding paragraphs: {', '.join(f'`{p}`' for p in before)}")
        if after:
            lines.append(f"- Following paragraphs: {', '.join(f'`{p}`' for p in after)}")
        
        lines.extend([
            "",
            "---",
            "*Note: AI-powered explanation not available (no API key configured).*",
        ])
        
        return "\n".join(lines)
    
    else:  # plain text
        lines = [
            f"Paragraph: {para.get('name', paragraph_name)}",
            f"Program: {stats['program_id']}",
            f"Location: Line {line_num}",
        ]
        if section:
            lines.append(f"Section: {section}")
        
        lines.extend([
            "",
            f"Total paragraphs in program: {stats['paragraph_count']}",
        ])
        
        if before:
            lines.append(f"Preceding paragraphs: {', '.join(before)}")
        if after:
            lines.append(f"Following paragraphs: {', '.join(after)}")
        
        lines.extend([
            "",
            "Note: AI-powered explanation not available (no API key configured).",
        ])
        
        return "\n".join(lines)


# =============================================================================
# LLM-Powered Generators
# =============================================================================

def build_summary_prompt(
    structure: dict[str, Any],
    source: str | None = None
) -> str:
    """Build prompt for program summary generation."""
    stats = extract_structure_stats(structure)
    
    # Build data item summary
    data_items_summary = []
    for item in stats["working_storage_items"][:5]:
        name = item.get("name", "?")
        pic = item.get("pic", "")
        pic_info = f" ({pic})" if pic else ""
        data_items_summary.append(f"  - {name}{pic_info}")
    if len(stats["working_storage_items"]) > 5:
        data_items_summary.append(f"  - ... and {len(stats['working_storage_items']) - 5} more")
    
    # Build paragraph summary
    para_summary = []
    for para in stats["paragraphs"][:5]:
        para_summary.append(f"  - {para.get('name', '?')}")
    if len(stats["paragraphs"]) > 5:
        para_summary.append(f"  - ... and {len(stats['paragraphs']) - 5} more")
    
    prompt = f"""Analyze this COBOL program structure and provide a concise, helpful summary.

Program ID: {stats['program_id']}
Author: {stats['author'] or 'Not specified'}
Source Lines: {stats['source_lines']}
Divisions: {', '.join(stats['division_names'])}

Working Storage Items ({stats['working_storage_count']} total):
{chr(10).join(data_items_summary) if data_items_summary else '  None'}

Paragraphs ({stats['paragraph_count']} total):
{chr(10).join(para_summary) if para_summary else '  None'}

Copybooks referenced: {stats['copybook_count']}
"""
    
    if source:
        # Include a snippet (first 30 lines or so)
        source_lines = source.split('\n')[:30]
        snippet = '\n'.join(source_lines)
        prompt += f"""
Source snippet (first 30 lines):
```cobol
{snippet}
```
"""
    
    prompt += """
Please provide a summary covering:
1. **Program Purpose**: What does this program likely do?
2. **Main Business Logic**: Key operations and data flow.
3. **Key Data Structures**: Important working storage items and their purposes.
4. **Program Flow**: Main paragraphs and their roles.

Keep the summary concise but informative. Use markdown formatting."""

    return prompt


def build_paragraph_prompt(
    structure: dict[str, Any],
    paragraph_name: str,
    source: str | None = None
) -> str:
    """Build prompt for paragraph explanation."""
    stats = extract_structure_stats(structure)
    para = find_paragraph(structure, paragraph_name)
    before, after = get_neighboring_paragraphs(structure, paragraph_name)
    
    if para is None:
        return f"Paragraph '{paragraph_name}' not found in the program structure."
    
    location = para.get("location", {})
    line_num = location.get("line", "?")
    section = para.get("section")
    
    prompt = f"""Explain the purpose of this COBOL paragraph based on the program context.

Program ID: {stats['program_id']}
Paragraph Name: {para.get('name', paragraph_name)}
Location: Line {line_num}
Section: {section or 'None'}

Context:
- Preceding paragraphs: {', '.join(before) if before else 'None (this is first or near first)'}
- Following paragraphs: {', '.join(after) if after else 'None (this is last or near last)'}
- Total paragraphs in program: {stats['paragraph_count']}
"""
    
    # Try to extract source around this paragraph if available
    if source and isinstance(line_num, int):
        source_lines = source.split('\n')
        start = max(0, line_num - 1)
        end = min(len(source_lines), line_num + 15)
        snippet = '\n'.join(source_lines[start:end])
        prompt += f"""
Source around this paragraph:
```cobol
{snippet}
```
"""
    
    prompt += """
Please explain:
1. **Paragraph Purpose**: What does this paragraph likely do?
2. **Role in Program**: How does it fit into the overall program flow?
3. **Key Operations**: What operations or data manipulations might it perform?

Keep the explanation concise. Use markdown formatting."""

    return prompt


# =============================================================================
# Handler Functions (Testable without MCP transport)
# =============================================================================

async def handle_generate_program_summary(
    arguments: dict[str, Any],
    llm_client: LLMClient | None = None
) -> list[types.TextContent]:
    """
    Handle the generate_program_summary tool call.
    
    Args:
        arguments: Dict with "structure" (required), "source" (optional), "format" (optional).
        llm_client: Optional LLM client for AI-powered summaries.
    
    Returns:
        List containing TextContent with the summary.
    """
    structure = arguments.get("structure")
    if structure is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'structure'"})
        )]
    
    source = arguments.get("source")
    fmt = arguments.get("format", "markdown")
    
    # Try LLM-powered summary
    if llm_client and llm_client.is_available:
        try:
            prompt = build_summary_prompt(structure, source)
            summary = await llm_client.complete(prompt)
            return [types.TextContent(type="text", text=summary)]
        except Exception as e:
            # Fall back to deterministic on error
            fallback = generate_fallback_summary(structure, fmt)
            fallback += f"\n\n*LLM error: {str(e)}*"
            return [types.TextContent(type="text", text=fallback)]
    
    # Deterministic fallback
    summary = generate_fallback_summary(structure, fmt)
    return [types.TextContent(type="text", text=summary)]


async def handle_explain_paragraph(
    arguments: dict[str, Any],
    llm_client: LLMClient | None = None
) -> list[types.TextContent]:
    """
    Handle the explain_paragraph tool call.
    
    Args:
        arguments: Dict with "structure", "paragraph_name" (required), 
                   "source" (optional), "format" (optional).
        llm_client: Optional LLM client for AI-powered explanations.
    
    Returns:
        List containing TextContent with the explanation.
    """
    structure = arguments.get("structure")
    paragraph_name = arguments.get("paragraph_name")
    
    if structure is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'structure'"})
        )]
    
    if paragraph_name is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'paragraph_name'"})
        )]
    
    source = arguments.get("source")
    fmt = arguments.get("format", "markdown")
    
    # Try LLM-powered explanation
    if llm_client and llm_client.is_available:
        try:
            prompt = build_paragraph_prompt(structure, paragraph_name, source)
            explanation = await llm_client.complete(prompt)
            return [types.TextContent(type="text", text=explanation)]
        except Exception as e:
            # Fall back to deterministic on error
            fallback = generate_fallback_paragraph_explanation(structure, paragraph_name, fmt)
            fallback += f"\n\n*LLM error: {str(e)}*"
            return [types.TextContent(type="text", text=fallback)]
    
    # Deterministic fallback
    explanation = generate_fallback_paragraph_explanation(structure, paragraph_name, fmt)
    return [types.TextContent(type="text", text=explanation)]


# =============================================================================
# MCP Server Class
# =============================================================================

class DocumentationAgent:
    """
    MCP agent for generating COBOL documentation.
    
    Uses LLM when available (ANTHROPIC_API_KEY or OPENAI_API_KEY),
    falls back to deterministic output otherwise.
    """
    
    def __init__(self) -> None:
        self.server = Server("documentation-agent-v2")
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
            
            if name == "generate_program_summary":
                return await handle_generate_program_summary(arguments, self.llm_client)
            elif name == "explain_paragraph":
                return await handle_explain_paragraph(arguments, self.llm_client)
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
                    server_name="documentation-agent-v2",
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
    agent = DocumentationAgent()
    await agent.run()


def main() -> None:
    """Main entry point for the MCP server."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
