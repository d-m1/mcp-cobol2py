"""
Python Sketch Agent - MCP Server

An MCP server that generates Python code sketches from COBOL program structure.
Proposes @dataclass definitions and function skeletons.

Tools:
- propose_data_classes: Generate Python @dataclass definitions from COBOL data structures
- propose_paragraph_functions: Generate Python function skeletons for COBOL paragraphs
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
# LLM Client (reused pattern from documentation_agent)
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
    
    async def complete(self, prompt: str, max_tokens: int = 2048) -> str:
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

PROPOSE_DATA_CLASSES_TOOL = types.Tool(
    name="propose_data_classes",
    description=(
        "Generate Python @dataclass definitions that correspond to COBOL "
        "WORKING-STORAGE and FILE SECTION structures."
    ),
    inputSchema={
        "type": "object",
        "properties": {
            "structure": {
                "type": "object",
                "description": "CobolProgramSummary JSON (from cobol_structure_agent.extract_structure)",
            },
            "format": {
                "type": "string",
                "enum": ["python", "markdown"],
                "default": "python",
                "description": "Output format: raw Python code or Markdown with fenced code blocks.",
            },
        },
        "required": ["structure"],
    },
)

PROPOSE_PARAGRAPH_FUNCTIONS_TOOL = types.Tool(
    name="propose_paragraph_functions",
    description=(
        "Generate Python function skeletons for COBOL paragraphs, "
        "using the extracted structure."
    ),
    inputSchema={
        "type": "object",
        "properties": {
            "structure": {
                "type": "object",
                "description": "CobolProgramSummary JSON (from cobol_structure_agent.extract_structure)",
            },
            "paragraphs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Names of specific paragraphs to sketch (optional, defaults to all).",
            },
            "format": {
                "type": "string",
                "enum": ["python", "markdown"],
                "default": "python",
                "description": "Output format: raw Python code or Markdown with fenced code blocks.",
            },
        },
        "required": ["structure"],
    },
)

TOOLS = [PROPOSE_DATA_CLASSES_TOOL, PROPOSE_PARAGRAPH_FUNCTIONS_TOOL]


def get_tools() -> list[types.Tool]:
    """Return list of tools exposed by this agent."""
    return TOOLS


# =============================================================================
# Helper Functions
# =============================================================================

def cobol_name_to_python(name: str) -> str:
    """
    Convert COBOL name to Python snake_case.
    
    WS-CUSTOMER-NAME -> ws_customer_name
    """
    # Replace hyphens with underscores, lowercase
    return name.replace("-", "_").lower()


def cobol_name_to_class(name: str) -> str:
    """
    Convert COBOL name to Python PascalCase class name.
    
    WS-CUSTOMER-RECORD -> WsCustomerRecord
    """
    parts = name.split("-")
    return "".join(p.capitalize() for p in parts)


def guess_python_type(data_item: dict[str, Any]) -> str:
    """
    Guess Python type from COBOL data item.
    
    Based on PIC clause:
    - PIC X(...) -> str
    - PIC 9(...) -> int
    - PIC S9(...)V99 -> Decimal
    - PIC 9(...)V9(...) -> Decimal
    """
    pic = data_item.get("pic", "")
    
    if not pic:
        # Group item (no PIC) - check if it has children
        children = data_item.get("children", [])
        if children:
            return cobol_name_to_class(data_item.get("name", "Unknown"))
        return "Any"
    
    pic_upper = pic.upper()
    
    # Check for alphanumeric first (X or A in PIC)
    if "X" in pic_upper or "A" in pic_upper:
        return "str"
    
    # Check for decimal (V in PIC for implied decimal point)
    if "V" in pic_upper:
        return "Decimal"
    
    # Check for signed or unsigned numeric
    if "9" in pic_upper:
        return "int"
    
    return "str"  # Default fallback


def get_pic_length(pic: str) -> int | None:
    """Extract length from PIC clause if possible."""
    if not pic:
        return None
    
    # Match patterns like X(20), 9(5), etc.
    match = re.search(r'\((\d+)\)', pic)
    if match:
        return int(match.group(1))
    
    # Count repeated characters like XXX or 999
    pic_clean = pic.upper().replace("PIC", "").replace(" ", "")
    x_count = pic_clean.count("X")
    nine_count = pic_clean.count("9")
    
    return max(x_count, nine_count) if (x_count or nine_count) else None


def extract_data_items_summary(structure: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract summary of data items for code generation."""
    ws_items = structure.get("working_storage_items", [])
    file_items = structure.get("file_section_items", [])
    
    all_items = []
    for item in ws_items + file_items:
        all_items.append(_summarize_data_item(item))
    
    return all_items


def _summarize_data_item(item: dict[str, Any], depth: int = 0) -> dict[str, Any]:
    """Recursively summarize a data item."""
    summary = {
        "name": item.get("name", "UNKNOWN"),
        "level": item.get("level", 1),
        "pic": item.get("pic"),
        "value": item.get("value"),
        "python_name": cobol_name_to_python(item.get("name", "unknown")),
        "python_type": guess_python_type(item),
        "children": [],
    }
    
    for child in item.get("children", []):
        summary["children"].append(_summarize_data_item(child, depth + 1))
    
    return summary


def extract_paragraphs_summary(
    structure: dict[str, Any],
    filter_names: list[str] | None = None
) -> list[dict[str, Any]]:
    """Extract summary of paragraphs for code generation."""
    procedure = structure.get("procedure", {})
    paragraphs = procedure.get("paragraphs", [])
    
    summaries = []
    for para in paragraphs:
        name = para.get("name", "")
        
        # Filter if specific paragraphs requested
        if filter_names and name.upper() not in [n.upper() for n in filter_names]:
            continue
        
        location = para.get("location", {})
        summaries.append({
            "name": name,
            "python_name": cobol_name_to_python(name),
            "line": location.get("line"),
            "section": para.get("section"),
        })
    
    return summaries


# =============================================================================
# Fallback (Deterministic) Code Generators
# =============================================================================

def generate_fallback_data_classes(structure: dict[str, Any]) -> str:
    """Generate deterministic @dataclass definitions without LLM."""
    program_id = structure.get("program_id", "UNKNOWN")
    items = extract_data_items_summary(structure)
    
    lines = [
        '"""',
        f"Python dataclass sketches for COBOL program: {program_id}",
        "",
        "NOTE: Generated without AI – types and field semantics are guesses.",
        "Review and refine before use.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from dataclasses import dataclass, field",
        "from decimal import Decimal",
        "from typing import Any, Optional",
        "",
        "",
    ]
    
    if not items:
        lines.append("# No WORKING-STORAGE or FILE SECTION items found")
        return "\n".join(lines)
    
    # Generate a dataclass for each top-level (01) item
    for item in items:
        lines.extend(_generate_dataclass(item))
        lines.append("")
    
    return "\n".join(lines)


def _generate_dataclass(item: dict[str, Any], indent: int = 0) -> list[str]:
    """Generate a single @dataclass definition."""
    prefix = "    " * indent
    class_name = cobol_name_to_class(item["name"])
    children = item.get("children", [])
    
    lines = [
        f"{prefix}@dataclass",
        f"{prefix}class {class_name}:",
        f'{prefix}    """',
        f'{prefix}    COBOL record: {item["name"]}',
    ]
    
    if item.get("pic"):
        lines.append(f'{prefix}    PIC: {item["pic"]}')
    
    lines.extend([
        f'{prefix}    """',
    ])
    
    if not children:
        # Leaf item - single field class
        py_type = item["python_type"]
        default = _get_default_for_type(py_type, item.get("value"))
        lines.append(f'{prefix}    value: {py_type} = {default}')
    else:
        # Group item - generate fields for children
        for child in children:
            child_name = child["python_name"]
            child_type = child["python_type"]
            
            # Check if child has its own children (nested group)
            if child.get("children"):
                # Will need its own dataclass
                nested_class_name = cobol_name_to_class(child["name"])
                lines.append(
                    f'{prefix}    {child_name}: {nested_class_name} = '
                    f'field(default_factory={nested_class_name})'
                )
            else:
                default = _get_default_for_type(child_type, child.get("value"))
                lines.append(f'{prefix}    {child_name}: {child_type} = {default}')
    
    # Generate nested dataclasses for children with their own children
    nested_classes = []
    for child in children:
        if child.get("children"):
            nested_classes.extend(_generate_dataclass(child, indent))
            nested_classes.append("")
    
    # Insert nested classes before the main class
    if nested_classes:
        return nested_classes + lines
    
    return lines


def _get_default_for_type(py_type: str, cobol_value: str | None) -> str:
    """Get appropriate Python default value for a type."""
    if cobol_value:
        # Try to convert COBOL value
        val = cobol_value.strip().strip("'\"")
        if py_type == "int":
            try:
                return str(int(val))
            except ValueError:
                return "0"
        elif py_type == "Decimal":
            return f'Decimal("{val}")'
        elif py_type == "str":
            return f'"{val}"'
    
    # Default defaults
    defaults = {
        "str": '""',
        "int": "0",
        "Decimal": 'Decimal("0")',
        "bool": "False",
        "Any": "None",
    }
    return defaults.get(py_type, "None")


def generate_fallback_paragraph_functions(
    structure: dict[str, Any],
    filter_paragraphs: list[str] | None = None
) -> str:
    """Generate deterministic function skeletons without LLM."""
    program_id = structure.get("program_id", "UNKNOWN")
    paragraphs = extract_paragraphs_summary(structure, filter_paragraphs)
    
    lines = [
        '"""',
        f"Python function sketches for COBOL program: {program_id}",
        "",
        "NOTE: Generated without AI – logic must be manually implemented.",
        "These are skeleton functions with TODO placeholders.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any, Protocol",
        "",
        "",
        "class ProgramContext(Protocol):",
        '    """Protocol for program execution context."""',
        "    ",
        "    def get_variable(self, name: str) -> Any:",
        '        """Get a working storage variable by COBOL name."""',
        "        ...",
        "    ",
        "    def set_variable(self, name: str, value: Any) -> None:",
        '        """Set a working storage variable by COBOL name."""',
        "        ...",
        "",
        "",
    ]
    
    if not paragraphs:
        lines.append("# No paragraphs found in PROCEDURE DIVISION")
        return "\n".join(lines)
    
    for para in paragraphs:
        lines.extend(_generate_function_stub(para))
        lines.append("")
        lines.append("")
    
    return "\n".join(lines)


def _generate_function_stub(para: dict[str, Any]) -> list[str]:
    """Generate a function stub for a paragraph."""
    func_name = para["python_name"]
    cobol_name = para["name"]
    line_num = para.get("line", "?")
    section = para.get("section")
    
    section_info = f" in section {section}" if section else ""
    
    lines = [
        f"def {func_name}(ctx: ProgramContext) -> None:",
        f'    """',
        f"    COBOL paragraph: {cobol_name} (line {line_num}){section_info}",
        f"    ",
        f"    TODO: Implement business logic based on COBOL source.",
        f"    ",
        f"    Args:",
        f"        ctx: Program execution context for variable access.",
        f'    """',
        f"    # TODO: Implement {cobol_name} logic",
        f"    pass",
    ]
    
    return lines


# =============================================================================
# LLM-Powered Code Generators
# =============================================================================

def build_data_classes_prompt(structure: dict[str, Any]) -> str:
    """Build prompt for LLM to generate dataclass definitions."""
    program_id = structure.get("program_id", "UNKNOWN")
    items = extract_data_items_summary(structure)
    
    # Format items for the prompt
    items_text = []
    for item in items[:10]:  # Limit to first 10 items
        items_text.append(_format_item_for_prompt(item))
    
    if len(items) > 10:
        items_text.append(f"... and {len(items) - 10} more items")
    
    prompt = f"""Generate Python @dataclass definitions for the following COBOL data structures from program {program_id}.

COBOL Data Items:
{chr(10).join(items_text)}

Requirements:
1. Create @dataclass classes with appropriate Python types:
   - PIC X(...) → str
   - PIC 9(...) → int  
   - PIC S9(...)V99 → Decimal
   - Group items → nested dataclasses
2. Use snake_case for field names
3. Use PascalCase for class names
4. Add docstrings explaining the COBOL origin
5. Include sensible default values
6. Add TODO comments for ambiguous fields

Output only the Python code (with imports), no explanations.
Start with the imports, then the dataclass definitions."""

    return prompt


def _format_item_for_prompt(item: dict[str, Any], indent: int = 0) -> str:
    """Format a data item for inclusion in a prompt."""
    prefix = "  " * indent
    pic_info = f" PIC {item['pic']}" if item.get("pic") else " (group)"
    value_info = f" VALUE {item['value']}" if item.get("value") else ""
    
    text = f"{prefix}- {item['name']}{pic_info}{value_info}"
    
    for child in item.get("children", [])[:5]:  # Limit children
        text += "\n" + _format_item_for_prompt(child, indent + 1)
    
    if len(item.get("children", [])) > 5:
        text += f"\n{prefix}  ... and {len(item['children']) - 5} more fields"
    
    return text


def build_paragraph_functions_prompt(
    structure: dict[str, Any],
    paragraphs: list[dict[str, Any]]
) -> str:
    """Build prompt for LLM to generate function skeletons."""
    program_id = structure.get("program_id", "UNKNOWN")
    
    # Get data item names for context
    ws_items = structure.get("working_storage_items", [])
    data_names = [item.get("name", "") for item in ws_items[:10]]
    
    # Format paragraphs
    para_text = []
    for para in paragraphs[:15]:  # Limit to 15 paragraphs
        section_info = f" (in {para['section']})" if para.get("section") else ""
        para_text.append(f"- {para['name']} at line {para.get('line', '?')}{section_info}")
    
    if len(paragraphs) > 15:
        para_text.append(f"... and {len(paragraphs) - 15} more paragraphs")
    
    prompt = f"""Generate Python function skeletons for the following COBOL paragraphs from program {program_id}.

Paragraphs to implement:
{chr(10).join(para_text)}

Available data items (for reference):
{', '.join(data_names) if data_names else 'None extracted'}

Requirements:
1. Create a function for each paragraph with snake_case name
2. Each function should accept a `ctx: ProgramContext` parameter
3. Add detailed docstrings including:
   - Original COBOL paragraph name and line number
   - Likely purpose (guess from name)
   - Data items it might use
4. Include TODO comments for implementation
5. Use type hints

Also include a ProgramContext Protocol class at the top.

Output only the Python code (with imports), no explanations."""

    return prompt


# =============================================================================
# Handler Functions
# =============================================================================

async def handle_propose_data_classes(
    arguments: dict[str, Any],
    llm_client: LLMClient | None = None
) -> list[types.TextContent]:
    """Handle the propose_data_classes tool call."""
    structure = arguments.get("structure")
    if structure is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'structure'"})
        )]
    
    fmt = arguments.get("format", "python")
    
    # Try LLM-powered generation
    if llm_client and llm_client.is_available:
        try:
            prompt = build_data_classes_prompt(structure)
            code = await llm_client.complete(prompt)
            
            # Clean up LLM response (remove markdown fences if present)
            code = _clean_code_response(code)
            
            if fmt == "markdown":
                code = f"```python\n{code}\n```"
            
            return [types.TextContent(type="text", text=code)]
        except Exception as e:
            # Fall back to deterministic on error
            code = generate_fallback_data_classes(structure)
            code += f"\n\n# LLM error: {str(e)}"
            
            if fmt == "markdown":
                code = f"```python\n{code}\n```"
            
            return [types.TextContent(type="text", text=code)]
    
    # Deterministic fallback
    code = generate_fallback_data_classes(structure)
    
    if fmt == "markdown":
        code = f"```python\n{code}\n```"
    
    return [types.TextContent(type="text", text=code)]


async def handle_propose_paragraph_functions(
    arguments: dict[str, Any],
    llm_client: LLMClient | None = None
) -> list[types.TextContent]:
    """Handle the propose_paragraph_functions tool call."""
    structure = arguments.get("structure")
    if structure is None:
        return [types.TextContent(
            type="text",
            text=json.dumps({"error": "Missing required argument: 'structure'"})
        )]
    
    filter_paragraphs = arguments.get("paragraphs")
    fmt = arguments.get("format", "python")
    
    # Get paragraph summaries
    paragraphs = extract_paragraphs_summary(structure, filter_paragraphs)
    
    # Try LLM-powered generation
    if llm_client and llm_client.is_available:
        try:
            prompt = build_paragraph_functions_prompt(structure, paragraphs)
            code = await llm_client.complete(prompt)
            
            # Clean up LLM response
            code = _clean_code_response(code)
            
            if fmt == "markdown":
                code = f"```python\n{code}\n```"
            
            return [types.TextContent(type="text", text=code)]
        except Exception as e:
            # Fall back to deterministic on error
            code = generate_fallback_paragraph_functions(structure, filter_paragraphs)
            code += f"\n\n# LLM error: {str(e)}"
            
            if fmt == "markdown":
                code = f"```python\n{code}\n```"
            
            return [types.TextContent(type="text", text=code)]
    
    # Deterministic fallback
    code = generate_fallback_paragraph_functions(structure, filter_paragraphs)
    
    if fmt == "markdown":
        code = f"```python\n{code}\n```"
    
    return [types.TextContent(type="text", text=code)]


def _clean_code_response(code: str) -> str:
    """Remove markdown code fences from LLM response if present."""
    code = code.strip()
    
    # Remove ```python ... ``` wrapper
    if code.startswith("```python"):
        code = code[9:]
    elif code.startswith("```"):
        code = code[3:]
    
    if code.endswith("```"):
        code = code[:-3]
    
    return code.strip()


# =============================================================================
# MCP Server Class
# =============================================================================

class PythonSketchAgent:
    """
    MCP agent for generating Python code sketches from COBOL structure.
    
    Uses LLM when available, falls back to deterministic templates otherwise.
    """
    
    def __init__(self) -> None:
        self.server = Server("python-sketch-agent")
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
            
            if name == "propose_data_classes":
                return await handle_propose_data_classes(arguments, self.llm_client)
            elif name == "propose_paragraph_functions":
                return await handle_propose_paragraph_functions(arguments, self.llm_client)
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
                    server_name="python-sketch-agent",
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
    agent = PythonSketchAgent()
    await agent.run()


def main() -> None:
    """Main entry point for the MCP server."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
