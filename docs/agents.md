# MCP Agents

This document details the four MCP agents in the system, their tools, input/output schemas, and implementation patterns.

## Agent Architecture Pattern

All agents follow a consistent architecture:

```python
class AgentClass:
    def __init__(self):
        self.server = Server("agent-name")
        self.llm_client = LLMClient()
        self._setup_handlers()
    
    def _setup_handlers(self):
        @self.server.list_tools()
        async def list_tools() -> list[types.Tool]:
            return [TOOL1, TOOL2, ...]
        
        @self.server.call_tool()
        async def call_tool(name: str, arguments: dict):
            if name == "tool1":
                return await handle_tool1(arguments, self.llm_client)
            # ...
    
    async def run(self):
        # MCP stdio server setup
        pass
```

**Key principles:**
- Handler functions separated from MCP transport (testable without server)
- LLM clients abstracted (supports Anthropic/OpenAI, detects via env vars)
- Graceful fallback when no LLM available
- Proper MCP tool schemas with descriptions and validation

---

## 1. Structure Agent (`cobol_structure_agent`)

**Location:** `agents/cobol_structure_agent/server.py`  
**Type:** Deterministic (no LLM)  
**Purpose:** Expose core COBOL structure extractor via MCP

### Tools

#### `extract_structure`

Extracts complete program structure from COBOL source.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "source": {
            "type": "string",
            "description": "COBOL source code as a string"
        }
    },
    "required": ["source"]
}
```

**Output:** JSON representation of `CobolProgramSummary`
```json
{
  "program_id": "BANKACCT",
  "author": "LEGACY-SYSTEMS",
  "divisions": [...],
  "working_storage_items": [...],
  "procedure": {...},
  "copybooks": [...]
}
```

**Implementation:**
```python
async def handle_extract_structure(arguments: dict):
    source = arguments["source"]
    summary = core_extract_structure(source)
    return [types.TextContent(
        type="text",
        text=summary.model_dump_json(indent=2)
    )]
```

#### `list_copybooks`

Returns just the copybook references (lighter than full structure).

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "source": {
            "type": "string",
            "description": "COBOL source code"
        }
    },
    "required": ["source"]
}
```

**Output:** JSON array of copybook references
```json
{
  "copybooks": [
    {"name": "CUSTMAST", "line": 35},
    {"name": "ERRCODE", "line": 42}
  ]
}
```

### Testing

23 tests covering:
- Tool registration and schema validation
- Handler logic (both tools)
- JSON serialization
- Error handling (invalid input)

---

## 2. Documentation Agent (`documentation_agent`)

**Location:** `agents/documentation_agent/server.py`  
**Type:** LLM-powered with fallback  
**Purpose:** Generate human-readable documentation from COBOL structure

### LLM Integration

```python
class LLMClient:
    def __init__(self):
        # Try Anthropic first
        if os.environ.get("ANTHROPIC_API_KEY"):
            self.provider = "anthropic"
            self.model = "claude-sonnet-4-20250514"
        # Fall back to OpenAI
        elif os.environ.get("OPENAI_API_KEY"):
            self.provider = "openai"
            self.model = "gpt-4o-mini"
        else:
            self.provider = None  # Use fallback
```

### Tools

#### `generate_program_summary`

Creates a markdown summary of the entire COBOL program.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "structure": {
            "type": "object",
            "description": "CobolProgramSummary JSON from structure agent"
        },
        "cobol_source": {
            "type": "string",
            "description": "Optional: original COBOL source for context"
        }
    },
    "required": ["structure"]
}
```

**Output (LLM mode):** Rich markdown with analysis
```markdown
# BANKACCT Program Analysis

This program manages banking account transactions...

## Architecture
- Uses indexed file organization for ACCOUNT-FILE
- Transaction validation in VALIDATE-TRANSACTION paragraph
- ...
```

**Output (Fallback mode):** Template-based summary
```markdown
# Program Summary: BANKACCT

**Author:** LEGACY-SYSTEMS
**Divisions:** IDENTIFICATION, DATA, PROCEDURE

## Structure Overview
- Working Storage Items: 7
- Paragraphs: 17

---
*Note: AI-powered summary not available (no API key configured).*
```

#### `explain_paragraph`

Explains what a specific paragraph does.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "structure": {"type": "object"},
        "paragraph_name": {"type": "string"},
        "cobol_source": {"type": "string"}  # Optional
    },
    "required": ["structure", "paragraph_name"]
}
```

**Output:** Markdown explanation of paragraph logic

### Prompt Design (LLM Mode)

```python
def build_summary_prompt(structure: dict, source: str | None) -> str:
    program_id = structure.get("program_id")
    ws_count = len(structure.get("working_storage_items", []))
    
    prompt = f"""Analyze this COBOL program: {program_id}

Structure:
- Working storage items: {ws_count}
- Paragraphs: {len(paragraphs)}

Key data items: {item_names[:10]}

Task: Write a 2-3 paragraph summary explaining:
1. What this program does (business purpose)
2. Key data structures and their meaning
3. Main procedural flow

Format: Markdown with clear sections.
"""
    return prompt
```

### Testing

28 tests covering:
- Tool registration
- LLM detection logic
- Fallback summary generation
- Prompt building
- Handler integration

---

## 3. Python Sketch Agent (`python_sketch_agent`)

**Location:** `agents/python_sketch_agent/server.py`  
**Type:** LLM-powered with fallback  
**Purpose:** Propose Python code equivalents for COBOL constructs

### Type Inference

Maps COBOL PIC clauses to Python types:

```python
def infer_python_type(pic_clause: str | None) -> str:
    if not pic_clause:
        return "Any"
    
    pic_upper = pic_clause.upper()
    
    # Alphabetic → string
    if "X" in pic_upper or "A" in pic_upper:
        return "str"
    
    # Numeric with decimal → Decimal
    if "V" in pic_upper or "P" in pic_upper:
        return "Decimal"
    
    # Integer
    if "9" in pic_upper:
        return "int"
    
    return "Any"
```

### Tools

#### `propose_data_classes`

Generates Python dataclasses from COBOL 01-level records.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "structure": {
            "type": "object",
            "description": "CobolProgramSummary JSON"
        }
    },
    "required": ["structure"]
}
```

**Output (Fallback mode):** Valid Python code
```python
from dataclasses import dataclass
from decimal import Decimal

@dataclass
class WsCustomerRecord:
    """COBOL record: WS-CUSTOMER-RECORD"""
    ws_cust_id: int = 0  # PIC 9(10)
    ws_cust_name: str = ""  # PIC X(30)
    ws_balance: Decimal = Decimal("0")  # PIC S9(9)V99

# NOTE: Generated without AI – types are guesses. Review before use.
```

**Output (LLM mode):** Enhanced with better names, validation, business context

#### `propose_paragraph_functions`

Generates Python function stubs from COBOL paragraphs.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "structure": {"type": "object"},
        "paragraph_names": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Optional: specific paragraphs to convert"
        },
        "max_functions": {
            "type": "integer",
            "default": 10,
            "description": "Max number of functions to generate"
        }
    },
    "required": ["structure"]
}
```

**Output (Fallback mode):**
```python
from typing import Any

class ProgramContext:
    """Context for COBOL program execution."""
    pass

def main_para(ctx: ProgramContext) -> None:
    """
    COBOL paragraph: MAIN-PARA (line 64)
    
    TODO: Implement COBOL logic from MAIN-PARA
    """
    pass

def process_transaction(ctx: ProgramContext) -> None:
    """COBOL paragraph: PROCESS-TRANSACTION (line 80)"""
    pass
```

### Name Transformation

```python
def cobol_to_python_name(cobol_name: str) -> str:
    """
    WS-CUSTOMER-NAME → ws_customer_name
    MAIN-PARA → main_para
    """
    return cobol_name.lower().replace("-", "_")
```

### Testing

40 tests covering:
- Type inference for various PIC patterns
- Dataclass generation (hierarchy, field types, defaults)
- Function generation (signatures, docstrings)
- Name transformations
- LLM vs fallback behavior

---

## 4. Integration Agent (`integration_agent`)

**Location:** `agents/integration_agent/server.py`  
**Type:** LLM-powered with heuristic fallback  
**Purpose:** Propose REST API designs from COBOL business logic

### Business Logic Detection

```python
def extract_business_hints(structure: dict) -> dict:
    """Detect business entities from field names."""
    hints = {
        "has_account": False,
        "has_balance": False,
        "has_amount": False,
        "has_transaction": False,
        "has_customer": False,
    }
    
    for item in ws_items:
        name = item["name"].upper()
        if "ACCOUNT" in name or "ACCT" in name:
            hints["has_account"] = True
        if "BALANCE" in name:
            hints["has_balance"] = True
        # ... etc
    
    return hints
```

### Tools

#### `propose_api`

Suggests REST API design for the modernized program.

**Input Schema:**
```python
{
    "type": "object",
    "properties": {
        "structure": {"type": "object", "description": "Program structure"},
        "program_summary": {"type": "string", "description": "Optional markdown summary"},
        "python_data_classes": {"type": "string", "description": "Optional Python code"},
        "python_paragraph_functions": {"type": "string", "description": "Optional Python code"},
        "format": {
            "type": "string",
            "enum": ["markdown", "json"],
            "default": "markdown"
        }
    },
    "required": ["structure"]
}
```

**Output (Markdown format, Fallback mode):**
```markdown
# API Proposal for BANKACCT

## Proposed Endpoints

### GET /accounts/{account_id}
**Summary:** Retrieve account details and balance  
**Request:** None (path parameters only)  
**Response:** `Account`

### POST /accounts/{account_id}/transactions
**Summary:** Process a transaction (deposit/withdrawal)  
**Request:** `TransactionRequest`  
**Response:** `TransactionResponse`

## Notes
- NOTE: Generated without AI - template based on data field names
- Review and refine based on actual business requirements

## Example FastAPI Implementation
```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/accounts/{account_id}")
async def get_account(account_id: str):
    # TODO: Implement
    pass
```
```

**Output (JSON format):**
```json
{
  "program_id": "BANKACCT",
  "endpoints": [
    {
      "method": "GET",
      "path": "/accounts/{account_id}",
      "summary": "Retrieve account details",
      "request_model": null,
      "response_model": "Account"
    }
  ],
  "notes": [
    "NOTE: Generated without AI - template based on field names"
  ]
}
```

**Output (LLM mode):** Richer analysis with:
- Endpoint rationale based on detected business operations
- Request/response schemas using dataclass names
- Security considerations (auth, idempotency)
- Design patterns (REST best practices)

### Prompt Design (LLM Mode)

```python
def build_api_proposal_prompt(
    structure: dict,
    summary: str | None,
    dataclasses: str | None
) -> str:
    hints = extract_business_hints(structure)
    class_names = extract_class_names(dataclasses)
    
    prompt = f"""Design a REST API for COBOL program: {program_id}

Detected entities:
- Data items: {hints['data_fields'][:10]}
- Python classes: {class_names}

Propose 3-5 REST endpoints:
1. HTTP method + path
2. Summary of functionality
3. Request/response models

Also suggest:
- Authentication needs
- Idempotency for transactions
- Error handling

Output: Markdown with sections for endpoints, models, notes.
"""
    return prompt
```

### Testing

29 tests covering:
- Business hint extraction (recursive)
- Endpoint suggestion heuristics
- Markdown vs JSON output
- LLM integration
- Class name extraction from Python code

---

## Common Patterns Across Agents

### 1. Fallback Generation

All LLM-powered agents have deterministic fallbacks:

```python
async def handle_tool(arguments: dict, llm_client: LLMClient):
    if llm_client and llm_client.is_available:
        try:
            prompt = build_prompt(arguments)
            result = await llm_client.complete(prompt)
            return [types.TextContent(type="text", text=result)]
        except Exception as e:
            # Fall back on LLM error
            pass
    
    # Deterministic fallback
    fallback_result = generate_fallback(arguments)
    return [types.TextContent(type="text", text=fallback_result)]
```

### 2. Environment Variable Detection

```python
def __init__(self):
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")
    
    if anthropic_key:
        # Use Anthropic
    elif openai_key:
        # Use OpenAI
    else:
        # No LLM available
```

### 3. Async Handler Wrapper

```python
import asyncio

async def handle_tool(args, llm):
    # Async logic here
    pass

# When calling from orchestrator:
result = asyncio.run(handle_tool(args, llm))
```

### 4. MCP Tool Schema

```python
TOOL = types.Tool(
    name="tool_name",
    description="Clear description of what this tool does",
    inputSchema={
        "type": "object",
        "properties": {
            "required_param": {
                "type": "string",
                "description": "What this parameter means"
            },
            "optional_param": {
                "type": "string",
                "description": "Optional parameter with default",
                "default": "value"
            }
        },
        "required": ["required_param"]
    }
)
```

## Agent Coordination

Currently, the orchestrator calls agents sequentially with direct imports:

```python
# 1. Structure
structure = extract_structure(source)

# 2. Documentation (uses structure)
summary = await handle_generate_program_summary(
    {"structure": structure.model_dump()}
)

# 3. Python sketches (uses structure)
dataclasses = await handle_propose_data_classes(
    {"structure": structure.model_dump()}
)

# 4. Integration (uses all previous outputs)
api_proposal = await handle_propose_api({
    "structure": structure.model_dump(),
    "program_summary": summary[0].text,
    "python_data_classes": dataclasses[0].text,
})
```

**Future:** Replace with MCP client calls to running servers for true microservices architecture.

## Next Steps

To extend the agents:

1. **Add more tools**: Each agent can expose multiple tools
2. **Streaming responses**: Use MCP streaming for long-running operations
3. **Caching**: Cache expensive LLM calls
4. **Retries**: Add retry logic for transient LLM failures
5. **Metrics**: Track tool usage, latency, success rates
6. **Validation**: Add Pydantic models for tool inputs/outputs
