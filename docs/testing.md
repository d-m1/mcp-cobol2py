# Testing

MCP COBOL2Py has comprehensive test coverage across all components. All tests work **without LLM API keys** thanks to deterministic fallback implementations.

## Test Organization

```
mcp_cobol2py/tests/
├── test_simple_structure_extractor.py    # Core extractor (29 tests)
├── test_cobol_structure_agent.py         # Structure agent (23 tests)
├── test_documentation_agent.py           # Documentation agent (28 tests)
├── test_python_sketch_agent.py           # Python sketch agent (40 tests)
├── test_integration_agent.py             # Integration agent (29 tests)
└── test_orchestrator_flow.py             # End-to-end orchestrator (15 tests)
```

**Total:** 164 tests  
**Execution time:** ~0.3 seconds  
**Pass rate:** 100% (without API keys required)

## Running Tests

### All Tests

```bash
python -m pytest mcp_cobol2py/tests/ -v
```

### Specific Test File

```bash
python -m pytest mcp_cobol2py/tests/test_simple_structure_extractor.py -v
```

### Quick Summary

```bash
python -m pytest mcp_cobol2py/tests/ --tb=line -q
```

### With Coverage

```bash
python -m pytest mcp_cobol2py/tests/ --cov=mcp_cobol2py --cov-report=html
```

## Test Categories

### 1. Core Extractor Tests (29 tests)

**File:** `test_simple_structure_extractor.py`

**Coverage:**
- ✅ Division detection and boundaries
- ✅ PROGRAM-ID extraction
- ✅ AUTHOR extraction
- ✅ Hierarchical data items (1-3 levels deep)
- ✅ PIC clause parsing (X, 9, A, V, S, P patterns)
- ✅ VALUE clause extraction
- ✅ USAGE, OCCURS, REDEFINES clauses
- ✅ Paragraph detection
- ✅ Section detection
- ✅ COPY statement extraction
- ✅ Both WORKING-STORAGE and FILE SECTION

**Example test:**
```python
def test_working_storage_with_hierarchy():
    """Test nested data items."""
    source = """
    WORKING-STORAGE SECTION.
    01 WS-CUSTOMER.
       05 WS-ID    PIC 9(10).
       05 WS-NAME  PIC X(30).
    """
    
    summary = extract_structure(source)
    
    assert len(summary.working_storage_items) == 1
    ws_item = summary.working_storage_items[0]
    assert ws_item.name == "WS-CUSTOMER"
    assert len(ws_item.children) == 2
    assert ws_item.children[0].name == "WS-ID"
    assert ws_item.children[0].pic == "PIC 9(10)"
```

### 2. Agent Tests (120 tests total)

Each agent has similar test structure:

#### Tool Registration Tests
```python
def test_tools_are_registered():
    """Verify tools appear in list_tools()."""
    tools = get_tools()
    tool_names = [t.name for t in tools]
    assert "tool_name" in tool_names
```

#### Schema Validation Tests
```python
def test_tool_schema():
    """Verify input schema is correct."""
    tool = TOOL_DEFINITION
    assert "structure" in tool.inputSchema["properties"]
    assert "structure" in tool.inputSchema["required"]
```

#### Handler Logic Tests (No LLM)
```python
@pytest.mark.asyncio
async def test_handler_fallback():
    """Test handler with no LLM client."""
    result = await handle_tool(
        {"structure": test_structure},
        llm_client=None  # Force fallback
    )
    
    assert len(result) == 1
    assert result[0].type == "text"
    assert "expected content" in result[0].text.lower()
```

#### LLM Client Tests
```python
def test_llm_client_no_keys(monkeypatch):
    """Test LLM client without API keys."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    
    client = LLMClient()
    assert not client.is_available
    assert client.provider is None
```

### 3. Orchestrator Tests (15 tests)

**File:** `test_orchestrator_flow.py`

**Coverage:**
- ✅ Full pipeline execution
- ✅ All files created
- ✅ Valid JSON/Python/Markdown output
- ✅ Correct directory structure
- ✅ Program ID extraction
- ✅ Content validation
- ✅ Error handling (missing files)
- ✅ Optional paragraph selection

**Example test:**
```python
def test_all_files_created(temp_output_dir):
    """Verify all expected artifacts are created."""
    result = modernize_cobol_file(
        str(BANKACCT_PATH),
        temp_output_dir
    )
    
    # Check all paths exist and have content
    for key, path_str in result.items():
        if key.endswith("_path"):
            path = Path(path_str)
            assert path.exists(), f"File not created: {path}"
            assert path.stat().st_size > 0, f"File is empty: {path}"
```

## Test Fixtures

### Temporary Output Directory

```python
@pytest.fixture
def temp_output_dir():
    """Create a temporary directory for test outputs."""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)
```

### Sample COBOL Files

Tests use real sample files from `data/samples/legacy_cobol/`:
- `bankacct.cob` - Banking account program (167 lines)
- `calcint.cob` - Interest calculator (42 lines)

## Test Data

### Minimal COBOL Snippets

```python
MINIMAL_COBOL = """
IDENTIFICATION DIVISION.
PROGRAM-ID. TEST.
DATA DIVISION.
WORKING-STORAGE SECTION.
01 WS-ITEM PIC X(10).
PROCEDURE DIVISION.
MAIN-PARA.
    STOP RUN.
"""
```

### Structured Test Data

```python
BANKING_STRUCTURE = {
    "program_id": "BANKACCT",
    "working_storage_items": [
        {
            "level": 1,
            "name": "WS-ACCOUNT-RECORD",
            "children": [
                {"level": 5, "name": "WS-ACCOUNT-ID", "pic": "PIC 9(10)"},
                {"level": 5, "name": "WS-BALANCE", "pic": "PIC S9(9)V99"},
            ]
        }
    ],
    "procedure": {
        "paragraphs": [
            {"name": "MAIN-PARA", "location": {"line": 60}},
        ]
    }
}
```

## Testing Without LLM

All tests pass without API keys because:

1. **LLM clients detect missing keys:**
   ```python
   if not os.environ.get("ANTHROPIC_API_KEY"):
       self.provider = None  # No LLM available
   ```

2. **Handlers check availability:**
   ```python
   if llm_client and llm_client.is_available:
       # Use LLM
   else:
       # Use fallback
   ```

3. **Tests explicitly use fallback:**
   ```python
   result = await handle_tool(args, llm_client=None)
   ```

4. **Fallbacks are deterministic:**
   - Template-based text generation
   - Heuristic-based suggestions
   - Predictable output for assertions

## Continuous Integration

Example GitHub Actions workflow:

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.12'
      - name: Install dependencies
        run: |
          pip install -e .
          pip install pytest pytest-asyncio
      - name: Run tests
        run: pytest mcp_cobol2py/tests/ -v
        env:
          # No API keys needed!
          PYTHONPATH: .
```

## Test Best Practices

### 1. Async Test Marking

```python
@pytest.mark.asyncio
async def test_async_handler():
    result = await async_function()
    assert result is not None
```

### 2. Environment Isolation

```python
def test_with_env_vars(monkeypatch):
    monkeypatch.setenv("SOME_VAR", "value")
    monkeypatch.delenv("OTHER_VAR", raising=False)
    # Test code
```

### 3. File Cleanup

```python
@pytest.fixture
def temp_file():
    path = "test.txt"
    yield path
    if os.path.exists(path):
        os.remove(path)
```

### 4. Skipping Tests Conditionally

```python
def test_with_sample_file():
    if not SAMPLE_PATH.exists():
        pytest.skip("Sample file not found")
    # Test code
```

## Coverage Goals

Current coverage (estimated):
- Core extractor: ~95%
- Agents: ~85% (handler logic fully covered, MCP transport partially covered)
- Orchestrator: ~90%

**Not covered:**
- MCP server `run()` methods (require integration testing)
- Some edge cases in LLM prompt building (hard to test deterministically)
- Network errors in LLM calls (mocked in real scenarios)

## Adding New Tests

### For a New Tool

1. **Test tool registration:**
   ```python
   def test_new_tool_registered():
       tools = get_tools()
       assert any(t.name == "new_tool" for t in tools)
   ```

2. **Test input schema:**
   ```python
   def test_new_tool_schema():
       tool = find_tool("new_tool")
       assert "required_param" in tool.inputSchema["required"]
   ```

3. **Test handler (fallback):**
   ```python
   @pytest.mark.asyncio
   async def test_new_tool_fallback():
       result = await handle_new_tool({"param": "value"}, None)
       assert "expected" in result[0].text
   ```

4. **Test error cases:**
   ```python
   @pytest.mark.asyncio
   async def test_new_tool_missing_param():
       result = await handle_new_tool({}, None)
       assert "error" in result[0].text.lower()
   ```

## Running Specific Test Classes

```bash
# Run only one test class
pytest mcp_cobol2py/tests/test_integration_agent.py::TestToolRegistration -v

# Run only tests matching a pattern
pytest mcp_cobol2py/tests/ -k "fallback" -v
```

## Debugging Tests

```bash
# Show print statements
pytest mcp_cobol2py/tests/test_orchestrator_flow.py -v -s

# Drop into debugger on failure
pytest mcp_cobol2py/tests/ --pdb

# Show full traceback
pytest mcp_cobol2py/tests/ --tb=long
```

## Performance Testing

```bash
# Time each test
pytest mcp_cobol2py/tests/ --durations=10

# Parallel execution (requires pytest-xdist)
pytest mcp_cobol2py/tests/ -n auto
```

## Summary

✅ **164 tests** covering all components  
✅ **0.3 second** execution time  
✅ **No LLM required** - all tests use fallbacks  
✅ **100% pass rate** in CI/CD  
✅ **Good coverage** of core functionality  

The testing strategy prioritizes:
1. **Fast feedback** - tests run quickly
2. **No external dependencies** - no API keys needed
3. **Clear failures** - specific assertions, good error messages
4. **Easy to extend** - consistent patterns across test files
