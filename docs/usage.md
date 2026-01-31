# Usage Guide

Complete guide to using the MCP COBOL2PY modernization pipeline.

## Installation

### Standard Installation

```bash
# Clone the repository
git clone <your-repo-url>
cd mcp-cobol2py-project

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install package
pip install -e ".[dev]"
```

### With LLM Support

```bash
# Install with LLM dependencies (Anthropic + OpenAI)
pip install -e ".[llm]"

# Or install only what you need
pip install -e "."
pip install anthropic  # For Claude
# or
pip install openai     # For OpenAI/Azure OpenAI
```

## Basic Usage

### Running the Pipeline

The main command runs the full 5-step modernization pipeline:

```bash
python -m mcp_cobol2py.orchestrator.flow INPUT_FILE --out OUTPUT_DIR
```

**Example:**

```bash
python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/bankacct.cob --out modernized
```

**Output Structure:**

```
modernized/
└── BANKACCT/
    ├── structure.json           # Parsed COBOL structure
    ├── summary.md               # Program documentation
    ├── data_classes.py          # Python data models
    ├── paragraph_functions.py   # Python business logic
    ├── api_proposal.md          # API design (markdown)
    └── api_proposal.json        # API design (JSON)
```

### Command-Line Options

```bash
python -m mcp_cobol2py.orchestrator.flow --help
```

**Options:**

- `INPUT_FILE` - Path to COBOL source file (.cob, .cbl)
- `--out OUTPUT_DIR` - Output directory (default: `output/`)
- `--paragraphs P1,P2,P3` - Only modernize specific paragraphs

**Example with specific paragraphs:**

```bash
python -m mcp_cobol2py.orchestrator.flow \
  examples/legacy_cobol/bankacct.cob \
  --out selective \
  --paragraphs OPEN-FILES,READ-TRANSACTION,CLOSE-FILES
```

## The 5-Step Pipeline

### Step 1: Structure Extraction

**Agent:** Structure Agent (deterministic, no LLM)

Parses COBOL into structured JSON with:
- Program metadata (ID, author, divisions)
- Data items (WORKING-STORAGE, FILE SECTION)
- Procedures (sections, paragraphs)
- COPY statements

**Output:** `structure.json`

### Step 2: Documentation Generation

**Agent:** Documentation Agent (LLM-powered or template)

Creates human-readable summary:
- Program purpose and statistics
- Division breakdown
- Data item descriptions
- Paragraph explanations

**Output:** `summary.md`

### Step 3: Data Class Generation

**Agent:** Python Sketch Agent (LLM-powered or template)

Maps COBOL data structures to Python:
- `@dataclass` definitions
- Type hints (str, int, Decimal)
- Hierarchical structure preserved

**Output:** `data_classes.py`

### Step 4: Function Generation

**Agent:** Python Sketch Agent (LLM-powered or template)

Converts COBOL paragraphs to Python functions:
- Function signatures with context
- Docstrings with TODO comments
- Skeleton implementations

**Output:** `paragraph_functions.py`

### Step 5: API Proposal

**Agent:** Integration Agent (LLM-powered or template)

Suggests REST API endpoints:
- HTTP methods (GET, POST, PUT)
- Request/response schemas
- FastAPI code examples

**Output:** `api_proposal.md` + `api_proposal.json`

## LLM Configuration

### Anthropic Claude (Recommended)

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export ANTHROPIC_MODEL="claude-sonnet-4-20250514"  # Optional

python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

### OpenAI

```bash
export OPENAI_API_KEY="sk-..."
export OPENAI_MODEL="gpt-4o-mini"  # Optional

python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

### Azure OpenAI

See [AZURE_SETUP.md](../AZURE_SETUP.md) for detailed configuration.

```bash
export AZURE_OPENAI_API_KEY="your-key"
export AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com"
export AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4"

python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

### Fallback Mode (No LLM)

Simply don't set any API keys! The system will use template-based generation:

```bash
# Unset all LLM keys
unset ANTHROPIC_API_KEY OPENAI_API_KEY AZURE_OPENAI_API_KEY

# Run pipeline - uses templates instead of AI
python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

**Fallback output is still useful:**
- Structure extraction is identical (deterministic)
- Summaries contain all structural information
- Data classes have correct types
- Functions have proper signatures with TODOs
- API proposals suggest reasonable endpoints

## Testing

### Run All Tests

```bash
# Quick run
pytest

# With verbose output
pytest -v

# With coverage
pytest --cov=src --cov-report=html

# Specific test file
pytest tests/test_cobol_structure_agent.py
```

### Test Organization

- **Core Tests** (29) - Parser and models
- **Structure Agent** (23) - COBOL extraction
- **Documentation Agent** (28) - Summary generation
- **Python Sketch Agent** (40) - Code generation
- **Integration Agent** (29) - API proposals
- **Orchestrator** (15) - End-to-end pipeline

### Running Without LLM

All tests run without API keys! They test fallback implementations:

```bash
unset ANTHROPIC_API_KEY OPENAI_API_KEY AZURE_OPENAI_API_KEY
pytest  # All 164 tests pass
```

## Examples

### Example 1: Simple Interest Calculator

```bash
python -m mcp_cobol2py.orchestrator.flow \
  examples/legacy_cobol/calcint.cob \
  --out calc_output
```

**COBOL Input (42 lines):**
- WORKING-STORAGE: PRINCIPAL, RATE, TIME, INTEREST
- PROCEDURE: CALCULATE-INTEREST paragraph

**Python Output:**
- Data class with Decimal fields
- `calculate_interest()` function
- API: `POST /calculate-interest` endpoint

### Example 2: Banking Account System

```bash
python -m mcp_cobol2py.orchestizer.flow \
  examples/legacy_cobol/bankacct.cob \
  --out banking_output
```

**COBOL Input (167 lines):**
- FILE SECTION: Transaction and account files
- Multiple paragraphs: OPEN-FILES, READ-TRANSACTION, PROCESS-DEBIT, etc.

**Python Output:**
- Multiple data classes (Account, Transaction, Balance)
- 8+ paragraph functions
- API: Multiple endpoints for account operations

## Development Workflow

### 1. Add New COBOL Sample

```bash
# Add your COBOL file
cp my_program.cob examples/legacy_cobol/

# Test it
python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/my_program.cob --out test
```

### 2. Modify an Agent

Agents are in `src/mcp_cobol2py/agents/`:
- `cobol_structure_agent/` - Parser
- `documentation_agent/` - Summary generator
- `python_sketch_agent/` - Code generator
- `integration_agent/` - API proposer

After changes, run tests:

```bash
# Test specific agent
pytest tests/test_documentation_agent.py -v

# Or all tests
pytest
```

### 3. Extend the Pipeline

The orchestrator is in `src/mcp_cobol2py/orchestrator/flow.py`.

To add a new step:
1. Create new agent in `src/mcp_cobol2py/agents/`
2. Add agent call in `modernize_cobol_program()` function
3. Add tests in `tests/`

## Troubleshooting

### "Module not found: mcp_cobol2py"

```bash
# Reinstall in editable mode
pip install -e .
```

### "No module named 'anthropic'" (or 'openai')

```bash
# Install LLM dependencies
pip install -e ".[llm]"
```

### Tests Fail After Moving Files

```bash
# Clean pytest cache
rm -rf .pytest_cache __pycache__ src/mcp_cobol2py/__pycache__

# Reinstall and retest
pip install -e ".[dev]"
pytest
```

### "ERROR: Cannot find structure.json"

Make sure input file exists and is valid COBOL:

```bash
# Check file exists
ls -la examples/legacy_cobol/

# Try with absolute path
python -m mcp_cobol2py.orchestrator.flow \
  /full/path/to/your/file.cob \
  --out output
```

## Performance

**Typical execution times** (without LLM):

- **calcint.cob** (42 lines): ~0.1 seconds
- **bankacct.cob** (167 lines): ~0.3 seconds
- **Tests** (164 tests): ~0.7 seconds

**With LLM** (Anthropic Claude):

- Add ~2-5 seconds per LLM call
- 3 LLM calls per program (documentation, data, API)
- Total: ~5-15 seconds extra

## Advanced Usage

### Using Agents Programmatically

```python
from mcp_cobol2py.agents.cobol_structure_agent import CobolStructureAgent
from mcp_cobol2py.orchestrator.flow import modernize_cobol_program

# Extract structure only
agent = CobolStructureAgent()
structure = await agent.call_tool("extract_structure", {
    "cobol_source": cobol_code
})

# Or run full pipeline
result = modernize_cobol_program(
    cobol_path="examples/legacy_cobol/calcint.cob",
    output_dir="output",
    specific_paragraphs=["CALCULATE-INTEREST"]
)
```

### Custom LLM Prompts

Edit prompt templates in each agent's `server.py`:

- Documentation Agent: `_fallback_generate_summary()`
- Python Sketch Agent: `_fallback_propose_data_classes()`
- Integration Agent: `_fallback_propose_api()`

### Environment Files

Create `.env` for convenience:

```bash
# .env
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-sonnet-4-20250514
```

Load before running:

```bash
export $(cat .env | xargs)
python -m mcp_cobol2py.orchestrator.flow examples/legacy_cobol/calcint.cob --out output
```

⚠️ **Never commit `.env` to git!** Add to `.gitignore`.

## Next Steps

- Read [Architecture Overview](overview.md) for design patterns
- Check [Testing Strategy](testing.md) for test details
- See [DESIGN.md](DESIGN.md) for original v2 philosophy
- Experiment with different LLM providers
- Try modernizing your own COBOL code!
