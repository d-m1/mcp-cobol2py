# Architecture

Quick reference for the project structure and design decisions.

## Project Goal

**Primary:** Learn Model Context Protocol (MCP) patterns  
**Secondary:** Demonstrate practical COBOL modernization

This is a learning project, not a production COBOL compiler!

## Directory Structure

```
mcp-cobol2py-project/
├── src/mcp_cobol2py/       # Main package
│   ├── core/               # Deterministic COBOL parser
│   ├── agents/             # 4 MCP agents
│   └── orchestrator/       # Pipeline coordinator
├── tests/                  # 164 tests (no LLM needed)
├── examples/               # Sample COBOL files
└── docs/                   # You are here!
```

## The 4 Agents

| Agent | Type | Purpose |
|-------|------|---------|
| **Structure Agent** | Deterministic | Extract COBOL structure → JSON |
| **Documentation Agent** | LLM or Template | Generate summaries & explanations |
| **Python Sketch Agent** | LLM or Template | Propose Python code equivalents |
| **Integration Agent** | LLM or Template | Suggest REST API design |

## Pipeline Flow

```
COBOL File
    ↓
[1] Extract Structure → structure.json
    ↓
[2] Generate Docs → summary.md
    ↓
[3] Create Data Classes → data_classes.py
    ↓
[4] Create Functions → paragraph_functions.py
    ↓
[5] Propose API → api_proposal.md + .json
```

## Key Design Decisions

### Why MCP?
- Demonstrates tool-based architecture
- Clean separation between agents
- Easy to test without full protocol
- Can scale to real client/server setup

### Why Fallback Mode?
- Works without API keys
- Fast testing (no network calls)
- Template outputs still useful
- Reduces cost during development

### Why Not a Full Parser?
- Learning MCP, not building a compiler
- "Good enough" structure extraction
- Focuses on architecture, not language semantics
- 95% case works fine for learning

## File Organization

**Each component has its own doc:**
- [overview.md](overview.md) - High-level view
- [core_extractor.md](core_extractor.md) - Parser internals
- [agents.md](agents.md) - All 4 agents in detail
- [orchestrator.md](orchestrator.md) - Pipeline mechanics
- [testing.md](testing.md) - Test strategy
- [usage.md](usage.md) - How to use it

## Technology Stack

- **Python 3.11+** - Modern type hints
- **Pydantic** - Data validation & models
- **MCP** - Model Context Protocol library
- **pytest** - Testing framework
- **setuptools** - Package management (src/ layout)

## LLM Support

**Supported providers:**
1. Anthropic Claude (recommended)
2. OpenAI GPT
3. Azure OpenAI
4. None (template fallback)

Auto-detects via environment variables.

## What's Missing (Intentionally)

❌ Full COBOL semantic analysis  
❌ Real MCP client/server transport  
❌ Production-grade code generation  
❌ Complete COBOL-to-Python transpilation  

✅ Learning MCP patterns  
✅ Multi-agent coordination  
✅ LLM integration examples  
✅ Testable tool architecture  

## Next Steps

Want to understand more? Read the docs in this order:

1. **[usage.md](usage.md)** - Get it running
2. **[overview.md](overview.md)** - Understand the big picture
3. **[agents.md](agents.md)** - See how agents work
4. **[testing.md](testing.md)** - Run tests
5. **[core_extractor.md](core_extractor.md)** - Parser deep-dive
6. **[orchestrator.md](orchestrator.md)** - Pipeline details

## Contributing Ideas

- Add a new agent (e.g., test generator)
- Implement real MCP stdio transport
- Add more COBOL constructs to parser
- Try different LLM prompts
- Add TypeScript code generation
- Create visualization of structure
