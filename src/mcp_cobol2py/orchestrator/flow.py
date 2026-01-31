"""
Orchestrator Flow - End-to-end COBOL modernization pipeline.

This module orchestrates the v2 multi-agent workflow:
1. Extract COBOL structure (structure agent)
2. Generate documentation (documentation agent)
3. Propose Python data classes (python_sketch agent)
4. Propose Python functions (python_sketch agent)
5. Propose API design (integration agent)

All results are saved to an output directory.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

# Import core structure extractor
from mcp_cobol2py.core.simple_structure_extractor import extract_structure

# Import agent handlers (direct Python calls, not MCP transport)
from mcp_cobol2py.agents.documentation_agent.server import (
    handle_generate_program_summary,
    LLMClient as DocLLMClient,
)
from mcp_cobol2py.agents.python_sketch_agent.server import (
    handle_propose_data_classes,
    handle_propose_paragraph_functions,
    LLMClient as SketchLLMClient,
)
from mcp_cobol2py.agents.integration_agent.server import (
    handle_propose_api,
    LLMClient as IntegrationLLMClient,
)


# =============================================================================
# Main Orchestration Function
# =============================================================================

def modernize_cobol_file(
    cobol_path: str,
    out_dir: str,
    paragraphs_for_functions: list[str] | None = None,
) -> dict[str, Any]:
    """
    Run the full v2 modernization pipeline on a COBOL file.
    
    This orchestrates all four agents in sequence:
    1. Structure agent: Extract program structure
    2. Documentation agent: Generate summary
    3. Python sketch agent: Propose dataclasses and functions
    4. Integration agent: Propose API design
    
    Args:
        cobol_path: Path to COBOL source file
        out_dir: Output directory for generated artifacts
        paragraphs_for_functions: Optional list of paragraph names to convert
    
    Returns:
        Dict mapping artifact names to file paths
    """
    # Read COBOL source
    cobol_file = Path(cobol_path)
    if not cobol_file.exists():
        raise FileNotFoundError(f"COBOL file not found: {cobol_path}")
    
    source = cobol_file.read_text()
    
    # Derive program ID from filename as fallback
    fallback_program_id = cobol_file.stem.upper()
    
    # Initialize LLM clients (shared across agents)
    doc_llm = DocLLMClient()
    sketch_llm = SketchLLMClient()
    integration_llm = IntegrationLLMClient()
    
    # =========================================================================
    # Step 1: Extract structure
    # =========================================================================
    print(f"[1/5] Extracting structure from {cobol_file.name}...")
    
    structure_model = extract_structure(source)
    structure_dict = structure_model.model_dump()
    
    # Use extracted program_id or fallback
    program_id = structure_dict.get("program_id") or fallback_program_id
    
    # Create output directory
    output_path = Path(out_dir) / program_id
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Save structure JSON
    structure_path = output_path / "structure.json"
    structure_path.write_text(json.dumps(structure_dict, indent=2))
    print(f"  ✓ Saved structure to {structure_path}")
    
    # =========================================================================
    # Step 2: Generate documentation
    # =========================================================================
    print(f"[2/5] Generating program summary...")
    
    import asyncio
    
    summary_result = asyncio.run(
        handle_generate_program_summary(
            {"structure": structure_dict, "cobol_source": source},
            doc_llm
        )
    )
    
    summary_md = summary_result[0].text
    
    # Save summary
    summary_path = output_path / "summary.md"
    summary_path.write_text(summary_md)
    print(f"  ✓ Saved summary to {summary_path}")
    
    # =========================================================================
    # Step 3: Propose Python data classes
    # =========================================================================
    print(f"[3/5] Proposing Python data classes...")
    
    dataclasses_result = asyncio.run(
        handle_propose_data_classes(
            {"structure": structure_dict},
            sketch_llm
        )
    )
    
    dataclasses_code = dataclasses_result[0].text
    
    # Save data classes
    dataclasses_path = output_path / "data_classes.py"
    dataclasses_path.write_text(dataclasses_code)
    print(f"  ✓ Saved data classes to {dataclasses_path}")
    
    # =========================================================================
    # Step 4: Propose Python paragraph functions
    # =========================================================================
    print(f"[4/5] Proposing Python paragraph functions...")
    
    functions_args: dict[str, Any] = {"structure": structure_dict}
    if paragraphs_for_functions:
        functions_args["paragraph_names"] = paragraphs_for_functions
    
    functions_result = asyncio.run(
        handle_propose_paragraph_functions(
            functions_args,
            sketch_llm
        )
    )
    
    functions_code = functions_result[0].text
    
    # Save paragraph functions
    functions_path = output_path / "paragraph_functions.py"
    functions_path.write_text(functions_code)
    print(f"  ✓ Saved paragraph functions to {functions_path}")
    
    # =========================================================================
    # Step 5: Propose API design
    # =========================================================================
    print(f"[5/5] Proposing API design...")
    
    # Generate both Markdown and JSON proposals
    api_md_result = asyncio.run(
        handle_propose_api(
            {
                "structure": structure_dict,
                "program_summary": summary_md,
                "python_data_classes": dataclasses_code,
                "python_paragraph_functions": functions_code,
                "format": "markdown",
            },
            integration_llm
        )
    )
    
    api_md = api_md_result[0].text
    api_md_path = output_path / "api_proposal.md"
    api_md_path.write_text(api_md)
    print(f"  ✓ Saved API proposal (markdown) to {api_md_path}")
    
    # Also generate JSON format
    api_json_result = asyncio.run(
        handle_propose_api(
            {
                "structure": structure_dict,
                "program_summary": summary_md,
                "python_data_classes": dataclasses_code,
                "python_paragraph_functions": functions_code,
                "format": "json",
            },
            integration_llm
        )
    )
    
    api_json = api_json_result[0].text
    api_json_path = output_path / "api_proposal.json"
    api_json_path.write_text(api_json)
    print(f"  ✓ Saved API proposal (json) to {api_json_path}")
    
    # =========================================================================
    # Return summary of generated artifacts
    # =========================================================================
    
    result = {
        "program_id": program_id,
        "structure_path": str(structure_path),
        "summary_path": str(summary_path),
        "data_classes_path": str(dataclasses_path),
        "paragraph_functions_path": str(functions_path),
        "api_proposal_md_path": str(api_md_path),
        "api_proposal_json_path": str(api_json_path),
    }
    
    print(f"\n✅ Modernization pipeline complete for {program_id}")
    print(f"   Output directory: {output_path}")
    
    return result


# =============================================================================
# CLI Entry Point
# =============================================================================

def main() -> None:
    """CLI entry point for COBOL modernization orchestrator."""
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
    
    try:
        result = modernize_cobol_file(
            args.cobol_path,
            args.out_dir,
            paragraphs_for_functions=args.paragraphs
        )
        
        print("\n" + "=" * 60)
        print("MODERNIZATION COMPLETED")
        print("=" * 60)
        
        for key, path in result.items():
            if key.endswith("_path"):
                # Format key nicely
                label = key.replace("_path", "").replace("_", " ").title()
                print(f"  {label:25s}: {path}")
        
        print("=" * 60)
        
    except Exception as e:
        print(f"ERROR: {e}")
        import sys
        sys.exit(1)


if __name__ == "__main__":
    main()
