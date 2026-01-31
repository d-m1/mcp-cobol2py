# mcp-cobol2py

A side project for learning [Model Context Protocol (MCP)](https://modelcontextprotocol.io) using COBOL-to-Python modernization as a domain.

## What is This?

This project has been created to play around with MCP concepts through a COBOL to Python system that:
- Parses legacy COBOL programs (in a deterministic way, no LLM here)
- Uses AI agents (when available) to generate documentation and Python code
- Works even without AI (template-based fallbacks)
- Coordinates 4 MCP agents in a pipeline

This is **Not a production COBOL compiler** - it's a learning tool for understanding MCP architecture!

## Quick Start

```bash
# Virtual env setup
python -m venv venv
source venv/bin/activate

# Install
pip install -e ".[dev]"

# Run tests / try it out
pytest
python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

## Architecture

```
   ┌─────────────────────┐
   │  COBOL Source Code  │
   └──────────┬──────────┘
              │
    ┌─────────▼───────────────────────────────────┐
    │  Orchestrator (5-step pipeline)             │
    └──────┬──────────────────────────────────────┘
           │
    ┌──────▼─────────┬──────────┬─────────┬───────────────┐
    │                │          │         │               │
┌───▼─────┐  ┌───────▼─────┐ ┌───▼──┐ ┌───▼───┐  ┌──────▼─────┐
│Structure│  │Documentation│ │Python│ │Python │  │Integration │
│ Agent   │  │   Agent     │ │Sketch│ │Sketch │  │   Agent    │
│(Parser) │  │  (Summary)  │ │Agent │ │Agent  │  │  (API)     │
└─────────┘  └─────────────┘ │(Data)│ │(Code) │  └────────────┘
                             └──────┘ └───────┘
```

**4 MCP Agents:**
1. **Structure Agent** - Deterministic COBOL parser
2. **Documentation Agent** - AI-powered (or template) summaries
3. **Python Sketch Agent** - Data classes & function generation
4. **Integration Agent** - API endpoint proposals

## Documentation

- **[Usage Guide](docs/usage.md)** - how to run this
- **[Architecture](docs/architecture.md)** - design structure
- [Overview](docs/overview.md) - MCP patterns and data flow
- [Testing](docs/testing.md) - test strategy
- [Agents](docs/agents.md) - agents explanation
- [Core Extractor](docs/core_extractor.md) - parser details
- [Orchestrator](docs/orchestrator.md) - pipeline details

## Optional: LLM Support

```bash
# Install with LLM extras
pip install -e ".[llm]"

# Configure (choose one)
export ANTHROPIC_API_KEY="your-key"
# or
export OPENAI_API_KEY="your-key"
# or
export AZURE_OPENAI_API_KEY="your-key"
export AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com"
export AZURE_OPENAI_DEPLOYMENT_NAME="gpt-X"
```


## Project Structure

```
mcp-cobol2py-project/
├── docs/              # project docs
├── src/               # pkg source code (PEP 517)
│   └── mcp_cobol2py/
│       ├── core/      # COBOL parser
│       ├── agents/    # 4 MCP agents
│       └── orchestrator/  # CLI pipeline
├── tests/             # unit tests
├── examples/          # sample COBOL programs
└── pyproject.toml     # project config
```