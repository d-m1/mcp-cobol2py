## Introduction

MCP COBOL2Py is a multi-agent system built on the Model Context Protocol (MCP) that demonstrates how to coordinate specialized AI and deterministic tools to analyze and modernize legacy COBOL programs.

**Primary Goal:** Learn MCP patterns and multi-agent orchestration  
**Secondary Goal:** Provide useful COBOL modernization insights

## High-Level Architecture

```
COBOL Source File
       ↓
[Core Extractor] ──────→ Program Structure (JSON)
       ↓
[Structure Agent] ──────→ MCP Tool: extract_structure, list_copybooks
       ↓
[Documentation Agent] ──→ MCP Tools: generate_program_summary, explain_paragraph
       ↓                   (Uses: Structure + LLM or Fallback)
[Python Sketch Agent] ──→ MCP Tools: propose_data_classes, propose_paragraph_functions
       ↓                   (Uses: Structure + LLM or Fallback)
[Integration Agent] ────→ MCP Tool: propose_api
       ↓                   (Uses: Structure + Summaries + Sketches + LLM or Fallback)
[Orchestrator] ─────────→ Coordinates all agents, generates artifacts
       ↓
Output Directory:
  - structure.json
  - summary.md
  - data_classes.py
  - paragraph_functions.py
  - api_proposal.md
  - api_proposal.json
```

## Major Components

### 1. Core Structure Extractor

**Location:** `core/simple_structure_extractor.py`  
**Type:** Deterministic, pure Python

Parses COBOL source using line-based scanning and regex patterns to extract:
- Program metadata (PROGRAM-ID, AUTHOR, divisions)
- Data items with hierarchy (WORKING-STORAGE, FILE SECTION)
- Procedure division structure (sections, paragraphs)
- COPY statements (copybook references)

**Output:** Pydantic models (`CobolProgramSummary`) that serialize to JSON

**Philosophy:** Intentionally limited scope - extracts structure without full semantic analysis. Good enough for MCP learning without building a full compiler.

### 2. MCP Agents

Four specialized agents expose tools via the Model Context Protocol:

#### Structure Agent (`cobol_structure_agent`)
- **Tools:** `extract_structure`, `list_copybooks`
- **Type:** Deterministic wrapper around core extractor
- **Use Case:** Provides programmatic access to COBOL structure via MCP

#### Documentation Agent (`documentation_agent`)
- **Tools:** `generate_program_summary`, `explain_paragraph`
- **Type:** LLM-powered with deterministic fallback
- **Use Case:** Generates human-readable documentation from structure
- **LLM Support:** Anthropic Claude or OpenAI GPT (auto-detected via API keys)
- **Fallback:** Template-based summaries when no LLM available

#### Python Sketch Agent (`python_sketch_agent`)
- **Tools:** `propose_data_classes`, `propose_paragraph_functions`
- **Type:** LLM-powered with deterministic fallback
- **Use Case:** Proposes Python equivalents for COBOL constructs
- **Features:** 
  - Converts COBOL records → Python `@dataclass`
  - Maps PIC clauses to Python types (X→str, 9→int, V→Decimal)
  - Generates function stubs with proper signatures

#### Integration Agent (`integration_agent`)
- **Tools:** `propose_api`
- **Type:** LLM-powered with heuristic fallback
- **Use Case:** Suggests REST API design from COBOL business logic
- **Features:**
  - Detects business entities (accounts, transactions, customers)
  - Proposes FastAPI endpoints with HTTP methods
  - Generates OpenAPI-like schemas
  - Outputs in Markdown or JSON format

### 3. Orchestrator

**Location:** `orchestrator/flow.py`  
**Type:** CLI application and coordination layer

Runs the full modernization pipeline:
1. Extract structure (core)
2. Generate documentation (agent 2)
3. Propose dataclasses (agent 3)
4. Propose functions (agent 3)
5. Propose API (agent 4)

**Usage:**
```bash
python -m mcp_cobol2py.orchestrator.flow path/to/program.cob --out output_dir/
```

**Current Implementation:** Direct Python imports (not MCP client/server)  
**Future Enhancement:** Could use MCP client library for true service-oriented architecture

## Data Flow

```
1. User provides COBOL file path
   ↓
2. Orchestrator reads source, calls core extractor
   ↓
3. Structure (Pydantic model) → JSON → saved
   ↓
4. Structure passed to documentation agent
   ↓
5. Summary (Markdown) → saved
   ↓
6. Structure passed to Python sketch agent (2 tools)
   ↓
7. Dataclasses (Python code) → saved
   Functions (Python code) → saved
   ↓
8. All artifacts passed to integration agent
   ↓
9. API proposal (Markdown + JSON) → saved
   ↓
10. Orchestrator returns summary dict with all file paths
```

## MCP Usage Patterns Demonstrated

### Tool Contracts
- Proper `inputSchema` definitions with required/optional fields
- Enum types for controlled choices (e.g., `format: ["markdown", "json"]`)
- Rich descriptions for discoverability

### Handler Separation
- Tool handlers separated from MCP transport layer
- Testable functions that work without MCP server running
- Easy to switch between direct calls and MCP protocol

### LLM Integration
- Abstracted `LLMClient` supporting multiple providers
- Environment variable detection (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`)
- Graceful fallback to deterministic templates
- All tests pass without API keys

### Multi-Agent Coordination
- Sequential workflow (each agent builds on previous results)
- Type-safe data passing (Pydantic models, JSON schemas)
- Clear separation of concerns (structure → docs → code → integration)

## Testing Strategy

**Location:** `tests/`  
**Total Tests:** 164 (as of Phase 6)

- **Unit Tests:** Each agent's tools and helpers tested independently
- **Integration Tests:** Orchestrator end-to-end workflow
- **No LLM Required:** All tests work via fallback mode
- **Fast Execution:** ~0.3 seconds for full suite

See [testing.md](testing.md) for details.

## Design Philosophy

**MCP First:** Built to demonstrate MCP patterns, not to be a perfect COBOL parser  
**Learning Focus:** Code is documented and structured for clarity  
**Practical Domain:** COBOL modernization provides realistic complexity  
**Graceful Degradation:** Works without LLM keys, with sensible defaults  
**Incremental Complexity:** 6-phase development from simple to sophisticated

## Next Steps for Learners

After understanding this architecture:
1. Try running the orchestrator on sample COBOL files
2. Examine how each agent's `list_tools()` and `call_tool()` work
3. Add a new MCP tool to an existing agent
4. Create a new agent for a different analysis task
5. Replace direct imports with MCP client/server architecture
6. Experiment with different LLM prompts in agents

For detailed component documentation, see:
- [core_extractor.md](core_extractor.md)
- [agents.md](agents.md)
- [orchestrator.md](orchestrator.md)
