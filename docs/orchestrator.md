# Orchestrator

The orchestrator (`orchestrator/flow.py`) coordinates all MCP agents into a single end-to-end workflow, transforming a COBOL source file into a complete set of modernization artifacts.

## Overview

**Purpose:** Run the full 5-step modernization pipeline  
**Type:** CLI application + Python API  
**Current Implementation:** Direct Python imports (not MCP client/server)

## Main Function

### `modernize_cobol_file()`

```python
def modernize_cobol_file(
    cobol_path: str,
    out_dir: str,
    paragraphs_for_functions: list[str] | None = None,
) -> dict[str, Any]:
    """
    Run the full v2 modernization pipeline.
    
    Returns dict with paths to generated artifacts.
    """
```

**Parameters:**
- `cobol_path`: Path to COBOL source file
- `out_dir`: Output directory (artifacts saved to `<out_dir>/<PROGRAM_ID>/`)
- `paragraphs_for_functions`: Optional list of specific paragraphs to convert

**Returns:**
```python
{
    "program_id": "BANKACCT",
    "structure_path": "out/BANKACCT/structure.json",
    "summary_path": "out/BANKACCT/summary.md",
    "data_classes_path": "out/BANKACCT/data_classes.py",
    "paragraph_functions_path": "out/BANKACCT/paragraph_functions.py",
    "api_proposal_md_path": "out/BANKACCT/api_proposal.md",
    "api_proposal_json_path": "out/BANKACCT/api_proposal.json",
}
```

## Pipeline Steps

### Step 1: Extract Structure

```python
from mcp_cobol2py.core.simple_structure_extractor import extract_structure

# Read COBOL source
source = Path(cobol_path).read_text()

# Extract structure (Pydantic model)
structure_model = extract_structure(source)
structure_dict = structure_model.model_dump()

# Save as JSON
structure_path = output_path / "structure.json"
structure_path.write_text(json.dumps(structure_dict, indent=2))
```

**Output:** `structure.json` (~10KB for typical program)

### Step 2: Generate Documentation

```python
from mcp_cobol2py.agents.documentation_agent.server import (
    handle_generate_program_summary,
    LLMClient as DocLLMClient,
)

doc_llm = DocLLMClient()

summary_result = await handle_generate_program_summary(
    {"structure": structure_dict, "cobol_source": source},
    doc_llm
)

summary_md = summary_result[0].text

# Save summary
summary_path = output_path / "summary.md"
summary_path.write_text(summary_md)
```

**Output:** `summary.md` (~500-1000 bytes)

### Step 3: Propose Data Classes

```python
from mcp_cobol2py.agents.python_sketch_agent.server import (
    handle_propose_data_classes,
    LLMClient as SketchLLMClient,
)

sketch_llm = SketchLLMClient()

dataclasses_result = await handle_propose_data_classes(
    {"structure": structure_dict},
    sketch_llm
)

dataclasses_code = dataclasses_result[0].text

# Save Python code
dataclasses_path = output_path / "data_classes.py"
dataclasses_path.write_text(dataclasses_code)
```

**Output:** `data_classes.py` (~1-3KB with imports, docstrings, type hints)

### Step 4: Propose Paragraph Functions

```python
functions_args = {"structure": structure_dict}
if paragraphs_for_functions:
    functions_args["paragraph_names"] = paragraphs_for_functions

functions_result = await handle_propose_paragraph_functions(
    functions_args,
    sketch_llm
)

functions_code = functions_result[0].text

# Save function stubs
functions_path = output_path / "paragraph_functions.py"
functions_path.write_text(functions_code)
```

**Output:** `paragraph_functions.py` (~3-6KB depending on paragraph count)

### Step 5: Propose API Design

```python
from mcp_cobol2py.agents.integration_agent.server import (
    handle_propose_api,
    LLMClient as IntegrationLLMClient,
)

integration_llm = IntegrationLLMClient()

# Generate markdown proposal
api_md_result = await handle_propose_api(
    {
        "structure": structure_dict,
        "program_summary": summary_md,
        "python_data_classes": dataclasses_code,
        "python_paragraph_functions": functions_code,
        "format": "markdown",
    },
    integration_llm
)

api_md = api_md_result[0].text
api_md_path = output_path / "api_proposal.md"
api_md_path.write_text(api_md)

# Also generate JSON proposal
api_json_result = await handle_propose_api(
    {
        "structure": structure_dict,
        "program_summary": summary_md,
        "python_data_classes": dataclasses_code,
        "python_paragraph_functions": functions_code,
        "format": "json",
    },
    integration_llm
)

api_json = api_json_result[0].text
api_json_path = output_path / "api_proposal.json"
api_json_path.write_text(api_json)
```

**Output:** `api_proposal.md` (~500-800 bytes), `api_proposal.json` (~400-600 bytes)

## CLI Usage

### Via Python Module

```bash
python -m mcp_cobol2py.orchestrator.flow <cobol_file> --out <output_dir>
```

**Examples:**

```bash
# Basic usage
python -m mcp_cobol2py.orchestrator.flow bankacct.cob

# Custom output directory
python -m mcp_cobol2py.orchestrator.flow bankacct.cob --out modernization_results/

# Specify particular paragraphs to convert
python -m mcp_cobol2py.orchestrator.flow bankacct.cob --paragraphs MAIN-PARA PROCESS-TRANSACTION
```

### Via Console Script (After Installation)

If you install the package with `pip install -e .`, you can use:

```bash
mcp-cobol2py-modernize bankacct.cob --out results/
```

## Output Directory Structure

After running the orchestrator on `BANKACCT` program:

```
out/
└── BANKACCT/
    ├── structure.json              # Full program structure (JSON)
    ├── summary.md                  # Program documentation (Markdown)
    ├── data_classes.py             # Python dataclasses (executable Python)
    ├── paragraph_functions.py      # Python function stubs (executable Python)
    ├── api_proposal.md             # API design proposal (Markdown)
    └── api_proposal.json           # API design proposal (JSON)
```

**Typical file sizes:**
- `structure.json`: 5-15 KB
- `summary.md`: 500-1500 bytes
- `data_classes.py`: 1-3 KB
- `paragraph_functions.py`: 2-8 KB
- `api_proposal.md`: 500-1000 bytes
- `api_proposal.json`: 300-600 bytes

## CLI Implementation

```python
def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Modernize a COBOL program using mcp_cobol2py pipeline.",
        epilog="Example: python -m mcp_cobol2py.orchestrator.flow bankacct.cob --out out/",
    )
    
    parser.add_argument(
        "cobol_path",
        help="Path to the COBOL source file"
    )
    
    parser.add_argument(
        "--out",
        dest="out_dir",
        default="out",
        help="Output directory (default: ./out)"
    )
    
    parser.add_argument(
        "--paragraphs",
        nargs="+",
        help="Specific paragraph names to convert to Python functions"
    )
    
    args = parser.parse_args()
    
    result = modernize_cobol_file(
        args.cobol_path,
        args.out_dir,
        paragraphs_for_functions=args.paragraphs
    )
    
    # Print summary
    print("\n" + "=" * 60)
    print("MODERNIZATION COMPLETED")
    print("=" * 60)
    for key, path in result.items():
        if key.endswith("_path"):
            label = key.replace("_path", "").replace("_", " ").title()
            print(f"  {label:25s}: {path}")
    print("=" * 60)
```

## Progress Output

The orchestrator prints progress as it runs:

```
[1/5] Extracting structure from bankacct.cob...
  ✓ Saved structure to out/BANKACCT/structure.json
[2/5] Generating program summary...
  ✓ Saved summary to out/BANKACCT/summary.md
[3/5] Proposing Python data classes...
  ✓ Saved data classes to out/BANKACCT/data_classes.py
[4/5] Proposing Python paragraph functions...
  ✓ Saved paragraph functions to out/BANKACCT/paragraph_functions.py
[5/5] Proposing API design...
  ✓ Saved API proposal (markdown) to out/BANKACCT/api_proposal.md
  ✓ Saved API proposal (json) to out/BANKACCT/api_proposal.json

✅ Modernization pipeline complete for BANKACCT
   Output directory: out/BANKACCT

============================================================
MODERNIZATION COMPLETED
============================================================
  Structure                : out/BANKACCT/structure.json
  Summary                  : out/BANKACCT/summary.md
  Data Classes             : out/BANKACCT/data_classes.py
  Paragraph Functions      : out/BANKACCT/paragraph_functions.py
  Api Proposal Md          : out/BANKACCT/api_proposal.md
  Api Proposal Json        : out/BANKACCT/api_proposal.json
============================================================
```

## Error Handling

The orchestrator handles common errors:

```python
try:
    result = modernize_cobol_file(args.cobol_path, args.out_dir)
except FileNotFoundError as e:
    print(f"ERROR: COBOL file not found: {args.cobol_path}")
    sys.exit(1)
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)
```

**Common errors:**
- File not found
- Invalid COBOL syntax (may produce incomplete structure)
- I/O errors (permissions, disk space)

## Current Architecture: Direct Imports

The orchestrator currently uses **direct Python imports** to call agent handlers:

```python
# Direct import - simple but tightly coupled
from mcp_cobol2py.agents.documentation_agent.server import handle_generate_program_summary

result = await handle_generate_program_summary(args, llm_client)
```

**Advantages:**
- ✅ Simple to understand and debug
- ✅ Fast (no network overhead)
- ✅ Easy to test
- ✅ No server management needed

**Disadvantages:**
- ❌ Tight coupling (all agents must be in same process)
- ❌ Can't use different languages for agents
- ❌ No horizontal scaling
- ❌ Not "true" MCP client/server

## Future: MCP Client/Server Architecture

A more sophisticated approach would use MCP client library:

```python
from mcp import ClientSession

async def call_documentation_agent(structure: dict) -> str:
    async with ClientSession() as session:
        # Connect to running documentation agent server
        await session.initialize()
        
        # Call the tool via MCP protocol
        result = await session.call_tool(
            "generate_program_summary",
            {"structure": structure}
        )
        
        return result.content[0].text
```

**Benefits:**
- Agents can run as separate processes or services
- Horizontal scaling (multiple agent instances)
- Language independence (agents in Python, Rust, Go, etc.)
- Better fault isolation
- Can swap agent implementations without changing orchestrator

**Trade-offs:**
- More complex setup (need to start agent servers)
- Network/transport overhead
- Requires service discovery mechanism

## Performance

On a typical COBOL program (150-200 lines):

- **With LLM:** ~5-10 seconds (depends on API latency)
- **Without LLM (fallback):** ~0.3-0.5 seconds

**Breakdown (fallback mode):**
1. Structure extraction: ~50ms
2. Documentation: ~50ms (template generation)
3. Data classes: ~50ms
4. Functions: ~100ms
5. API proposal: ~50ms
6. File I/O: ~50ms

**Total:** ~350ms

## Testing

See [testing.md](testing.md) for details on orchestrator tests.

End-to-end tests verify:
- Full pipeline executes without errors
- All expected files are created
- File contents are valid (JSON parseable, Python syntax valid)
- Works without LLM API keys

## Extending the Orchestrator

### Adding a New Agent

1. Import the new agent's handler:
   ```python
   from mcp_cobol2py.agents.new_agent.server import handle_new_tool
   ```

2. Call it in the pipeline:
   ```python
   new_result = await handle_new_tool({"structure": structure_dict})
   ```

3. Save the output:
   ```python
   new_path = output_path / "new_artifact.txt"
   new_path.write_text(new_result[0].text)
   ```

4. Add to result dict:
   ```python
   result["new_artifact_path"] = str(new_path)
   ```

### Parallel Execution

Since steps 2-4 all depend only on step 1, they could run in parallel:

```python
# Sequential (current)
summary = await generate_summary(structure)
dataclasses = await generate_dataclasses(structure)
functions = await generate_functions(structure)

# Parallel (future)
summary, dataclasses, functions = await asyncio.gather(
    generate_summary(structure),
    generate_dataclasses(structure),
    generate_functions(structure),
)
```

This could cut execution time by ~50% for LLM-powered mode.

## Best Practices

1. **Check COBOL file exists** before starting pipeline
2. **Create output directory** with `mkdir -p` semantics
3. **Use absolute paths** in result dict for clarity
4. **Print progress** at each step for user feedback
5. **Handle errors gracefully** with informative messages
6. **Return structured data** (dict) not just side effects
7. **Make CLI user-friendly** with clear help text and examples
