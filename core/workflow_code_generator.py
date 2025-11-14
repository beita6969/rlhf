"""
WorkflowCodeGenerator: Parse and dynamically execute Python workflow code

This module handles the core task of:
1. Parsing Qwen3-8B's output (<graph> and <prompt> XML tags)
2. Extracting Python code
3. Fixing import paths
4. Dynamically importing and returning Workflow class

Key difference from previous implementation:
- OLD: Parsed simple XML DAG (operators, edges, prompts)
- NEW: Parses complete Python Workflow class code with full control flow
"""

import re
import os
import sys
import shutil
import importlib.util
import tempfile
import logging
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

logger = logging.getLogger(__name__)


class WorkflowCodeGenerator:
    """
    Generator for dynamically loading Qwen-generated workflow code.

    The workflow code is complete Python with:
    - Full Workflow class definition
    - Async __call__ method
    - For/while loops, if-else conditions
    - Custom prompts definitions

    Example input (from Qwen3-8B):
    ```
    <graph>
    class Workflow:
        def __init__(self, name, llm_config, dataset):
            self.custom = operator.Custom(self.llm)
        async def __call__(self, problem: str):
            solution = await self.custom(input=problem, instruction="")
            return solution['response'], self.llm.cost_manager.total_cost
    </graph>

    <prompt>
    SOLVE_PROMPT = \"\"\"Think step by step.\"\"\"
    </prompt>
    ```
    """

    def __init__(self, aflow_path: str = "/home/claude-user/AFlow"):
        """
        Initialize the code generator.

        Args:
            aflow_path: Path to AFlow repository (for operators.py, prompts, etc.)
        """
        self.aflow_path = Path(aflow_path)
        self.operators_path = self.aflow_path / "scripts" / "operators.py"
        self.prompts_path = self.aflow_path / "scripts" / "prompts" / "prompt.py"

        if not self.operators_path.exists():
            raise FileNotFoundError(f"AFlow operators not found: {self.operators_path}")

    def parse(self, llm_output: str) -> Dict[str, Any]:
        """
        Parse Qwen3-8B's output to extract workflow code.

        Args:
            llm_output: Raw output from Qwen3-8B containing XML tags

        Returns:
            {
                "valid": bool,
                "graph_code": str,  # Python Workflow class code
                "prompt_code": str,  # Python prompt definitions
                "modification": str,  # Modification description (optional)
                "error": str  # Error message if invalid
            }
        """
        # Extract <graph> tag
        graph_match = re.search(r'<graph>(.*?)</graph>', llm_output, re.DOTALL | re.IGNORECASE)
        if not graph_match:
            return {
                "valid": False,
                "error": "No <graph> tag found in output",
                "graph_code": "",
                "prompt_code": "",
                "modification": ""
            }

        graph_code = graph_match.group(1).strip()

        # Extract <prompt> tag (optional)
        prompt_match = re.search(r'<prompt>(.*?)</prompt>', llm_output, re.DOTALL | re.IGNORECASE)
        prompt_code = prompt_match.group(1).strip() if prompt_match else ""

        # Extract <modification> tag (optional)
        mod_match = re.search(r'<modification>(.*?)</modification>', llm_output, re.DOTALL | re.IGNORECASE)
        modification = mod_match.group(1).strip() if mod_match else ""

        # Validate graph code
        if "class Workflow:" not in graph_code and "class Workflow(" not in graph_code:
            return {
                "valid": False,
                "error": "No Workflow class definition found",
                "graph_code": graph_code,
                "prompt_code": prompt_code,
                "modification": modification
            }

        if "async def __call__" not in graph_code:
            return {
                "valid": False,
                "error": "No async __call__ method found in Workflow",
                "graph_code": graph_code,
                "prompt_code": prompt_code,
                "modification": modification
            }

        return {
            "valid": True,
            "graph_code": graph_code,
            "prompt_code": prompt_code,
            "modification": modification,
            "error": None
        }

    def create_executable_workflow(
        self,
        graph_code: str,
        prompt_code: str,
        llm_config: Dict,
        problem: str,
        dataset: str = "MATH"
    ) -> Tuple[Optional[Any], Optional[float], str]:
        """
        Create and execute a workflow from generated code.

        This is the core function that:
        1. Creates temporary directory
        2. Writes graph.py and prompt.py
        3. Copies AFlow operators
        4. Dynamically imports Workflow class
        5. Instantiates and executes it

        Args:
            graph_code: Python code for Workflow class
            prompt_code: Python code for prompts
            llm_config: LLM configuration for execution
            problem: Problem to solve
            dataset: Dataset name (MATH, HumanEval, etc.)

        Returns:
            (result, cost, error_message)
            - result: Workflow output (or None if failed)
            - cost: Execution cost (or None if failed)
            - error_message: Error description (or "" if success)
        """
        temp_dir = None
        try:
            # Create temporary directory
            temp_dir = tempfile.mkdtemp(prefix="rl_workflow_")

            # Fix import paths in graph code
            graph_code_fixed = self._fix_imports(graph_code, dataset, temp_dir)

            # Write graph.py
            graph_file = Path(temp_dir) / "graph.py"
            with open(graph_file, 'w', encoding='utf-8') as f:
                f.write(graph_code_fixed)

            # Write prompt.py
            prompt_file = Path(temp_dir) / "prompt.py"
            with open(prompt_file, 'w', encoding='utf-8') as f:
                if prompt_code:
                    f.write(prompt_code)
                else:
                    f.write("# No custom prompts\n")

            # Copy AFlow operators to temp directory
            self._setup_aflow_environment(temp_dir, dataset)

            # Dynamically import Workflow class
            workflow_class = self._import_workflow(graph_file)

            # Instantiate Workflow
            workflow = workflow_class(
                name="rl_generated",
                llm_config=llm_config,
                dataset=dataset
            )

            # Execute workflow (async)
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result, cost = loop.run_until_complete(workflow(problem))
            finally:
                loop.close()

            return result, cost, ""

        except SyntaxError as e:
            error_msg = f"Syntax error in generated code: {str(e)}"
            logger.error(error_msg)
            return None, None, error_msg

        except ImportError as e:
            error_msg = f"Import error: {str(e)}"
            logger.error(error_msg)
            return None, None, error_msg

        except Exception as e:
            error_msg = f"Execution error: {str(e)}"
            logger.error(error_msg)
            return None, None, error_msg

        finally:
            # Cleanup temp directory
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    def _fix_imports(self, graph_code: str, dataset: str, temp_dir: str) -> str:
        """
        Fix import paths in generated code.

        Changes:
        - workspace.MATH.workflows.template.operator → operator
        - workspace.MATH.workflows.round_X.prompt → prompt
        - Add necessary imports at the top

        Args:
            graph_code: Original graph code from Qwen
            dataset: Dataset name
            temp_dir: Temporary directory path

        Returns:
            Fixed graph code
        """
        # Replace workspace imports
        graph_code = re.sub(
            r'import workspace\.\w+\.workflows\.template\.operator as operator',
            'import operator',
            graph_code
        )

        graph_code = re.sub(
            r'import workspace\.\w+\.workflows\.round_\d+\.prompt as prompt_custom',
            'import prompt as prompt_custom',
            graph_code
        )

        # Replace metagpt imports (from new repo)
        graph_code = re.sub(
            r'import metagpt\.ext\.aflow\.scripts\.optimized\.\w+\.graphs\.template\.operator as operator',
            'import operator',
            graph_code
        )

        graph_code = re.sub(
            r'import metagpt\.ext\.aflow\.scripts\.optimized\.\w+\.graphs\.round_\d+\.prompt as prompt_custom',
            'import prompt as prompt_custom',
            graph_code
        )

        # Add sys.path for imports
        imports_header = f'''import sys
sys.path.insert(0, "{temp_dir}")
sys.path.insert(0, "{self.aflow_path}/scripts")

'''

        # Check if imports header is needed
        if "import sys" not in graph_code:
            graph_code = imports_header + graph_code

        return graph_code

    def _setup_aflow_environment(self, temp_dir: str, dataset: str):
        """
        Setup AFlow execution environment in temp directory.

        Copies:
        - operators.py (all 10 operators)
        - prompts/prompt.py (fixed prompts)
        - async_llm.py (LLM interface)
        - Other necessary files

        Args:
            temp_dir: Temporary directory
            dataset: Dataset name
        """
        temp_path = Path(temp_dir)

        # Copy operators.py
        shutil.copy(
            self.operators_path,
            temp_path / "operators.py"
        )

        # Create operator.py (wrapper)
        operator_wrapper = """from operators import *

__all__ = ['Custom', 'AnswerGenerate', 'Programmer', 'ScEnsemble',
           'Review', 'Revise', 'Format', 'Test', 'MdEnsemble', 'CustomCodeGenerate']
"""
        with open(temp_path / "operator.py", 'w') as f:
            f.write(operator_wrapper)

        # Copy prompts
        prompts_dir = temp_path / "prompts"
        prompts_dir.mkdir(exist_ok=True)
        shutil.copy(
            self.prompts_path,
            prompts_dir / "prompt.py"
        )

        # Copy async_llm.py and dependencies
        aflow_scripts = self.aflow_path / "scripts"
        essential_files = [
            "async_llm.py",
            "formatter.py",
            "logs.py",
        ]

        for filename in essential_files:
            src = aflow_scripts / filename
            if src.exists():
                shutil.copy(src, temp_path / filename)

        # Copy utils directory
        utils_src = aflow_scripts / "utils"
        if utils_src.exists():
            shutil.copytree(utils_src, temp_path / "utils", dirs_exist_ok=True)

        # Create __init__.py
        (temp_path / "__init__.py").touch()

    def _import_workflow(self, graph_file: Path) -> Any:
        """
        Dynamically import Workflow class from Python file.

        Args:
            graph_file: Path to graph.py

        Returns:
            Workflow class

        Raises:
            ImportError: If import fails
            AttributeError: If Workflow class not found
        """
        spec = importlib.util.spec_from_file_location("temp_graph", str(graph_file))
        if spec is None or spec.loader is None:
            raise ImportError(f"Failed to load spec from {graph_file}")

        module = importlib.util.module_from_spec(spec)
        sys.modules["temp_graph"] = module

        spec.loader.exec_module(module)

        if not hasattr(module, "Workflow"):
            raise AttributeError("No Workflow class found in generated code")

        return module.Workflow


# Testing
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    generator = WorkflowCodeGenerator()

    # Test 1: Parse simple workflow
    test_output_simple = """
<graph>
class Workflow:
    def __init__(self, name: str, llm_config, dataset):
        self.name = name
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], 0.001
</graph>

<prompt>
# No custom prompts
</prompt>
"""

    print("="*80)
    print("Test 1: Parse simple workflow")
    print("="*80)

    parsed = generator.parse(test_output_simple)
    print(f"Valid: {parsed['valid']}")
    print(f"Graph code length: {len(parsed['graph_code'])}")
    print(f"Prompt code length: {len(parsed['prompt_code'])}")
    print(f"Error: {parsed['error']}")
    print()

    # Test 2: Parse complex workflow with loops
    test_output_complex = """
<modification>Add for loop to generate 3 solutions</modification>

<graph>
class Workflow:
    def __init__(self, name: str, llm_config, dataset):
        self.name = name
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        solutions = []
        for i in range(3):
            sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
            solutions.append(sol['response'])

        final = await self.sc_ensemble(solutions=solutions, problem=problem)
        return final['response'], self.llm.cost_manager.total_cost
</graph>

<prompt>
THINK_PROMPT = \"\"\"Think carefully step by step.\"\"\"
</prompt>
"""

    print("="*80)
    print("Test 2: Parse complex workflow")
    print("="*80)

    parsed2 = generator.parse(test_output_complex)
    print(f"Valid: {parsed2['valid']}")
    print(f"Modification: {parsed2['modification']}")
    print(f"Has for loop: {'for i in range' in parsed2['graph_code']}")
    print(f"Has custom prompt: {'THINK_PROMPT' in parsed2['prompt_code']}")
    print()

    # Test 3: Invalid output
    test_output_invalid = """
Some random text without proper tags.
<graph>
def some_function():
    pass
</graph>
"""

    print("="*80)
    print("Test 3: Invalid workflow")
    print("="*80)

    parsed3 = generator.parse(test_output_invalid)
    print(f"Valid: {parsed3['valid']}")
    print(f"Error: {parsed3['error']}")
    print()

    print("="*80)
    print("✓ All parsing tests completed")
    print("="*80)
