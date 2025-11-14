"""
WorkflowGenerator: Parse LLM output into executable workflow specifications

This module parses Qwen3-8B's text output (XML-like format) into structured
workflow specifications that can be executed by AFlow.
"""

import re
from typing import Dict, List, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class WorkflowGenerator:
    """
    Parse LLM output into workflow specifications.

    Expected LLM output format:
    ```
    <operators>
    operator1, operator2, operator3
    </operators>

    <edges>
    (0, 1), (1, 2), (2, 3)
    </edges>

    <prompts>
    operator1_0: "instruction for operator1"
    operator2_1: "instruction for operator2"
    </prompts>
    ```
    """

    def __init__(self, available_operators: Optional[List[str]] = None):
        """
        Initialize WorkflowGenerator.

        Args:
            available_operators: List of available operator names.
                                 If None, uses default AFlow operators.
        """
        if available_operators is None:
            self.available_operators = [
                "Custom",
                "AnswerGenerate",
                "CustomCodeGenerate",
                "ScEnsemble",
                "Programmer",
                "Test",
                "Format",
                "Review",
                "Revise",
                "MdEnsemble",
            ]
        else:
            self.available_operators = available_operators

        logger.info(f"WorkflowGenerator initialized with {len(self.available_operators)} operators")

    def parse(self, llm_output: str) -> Dict:
        """
        Parse LLM output into workflow specification.

        Args:
            llm_output: Text output from Qwen3-8B

        Returns:
            Dict containing:
            - operators: List[str] - List of operator names
            - edges: List[Tuple[int, int]] - List of (source, target) edges
            - prompts: Dict[str, str] - Mapping from "operator_name_idx" to prompt
            - valid: bool - Whether the workflow is valid
            - error_message: Optional[str] - Error message if invalid
        """
        try:
            # Extract operators
            operators = self._extract_operators(llm_output)
            if not operators:
                return self._invalid_workflow("No operators found in output")

            # Extract edges
            edges = self._extract_edges(llm_output)

            # Extract prompts
            prompts = self._extract_prompts(llm_output)

            # Construct workflow spec
            workflow_spec = {
                "operators": operators,
                "edges": edges,
                "prompts": prompts,
                "valid": True,
                "error_message": None,
            }

            # Validate workflow
            is_valid, error_msg = self.validate_workflow(workflow_spec)
            workflow_spec["valid"] = is_valid
            workflow_spec["error_message"] = error_msg

            return workflow_spec

        except Exception as e:
            logger.error(f"Error parsing LLM output: {e}")
            return self._invalid_workflow(f"Parse error: {str(e)}")

    def _extract_operators(self, text: str) -> List[str]:
        """
        Extract operators from <operators>...</operators> block.

        Example:
            <operators>
            AnswerGenerate, Review, Revise
            </operators>

        Returns:
            ["AnswerGenerate", "Review", "Revise"]
        """
        pattern = r"<operators>(.*?)</operators>"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)

        if not match:
            logger.warning("No <operators> block found")
            return []

        operators_text = match.group(1).strip()

        # Split by comma or newline
        operators = re.split(r"[,\n]+", operators_text)
        operators = [op.strip() for op in operators if op.strip()]

        logger.info(f"Extracted {len(operators)} operators: {operators}")
        return operators

    def _extract_edges(self, text: str) -> List[Tuple[int, int]]:
        """
        Extract edges from <edges>...</edges> block.

        Example:
            <edges>
            (0, 1), (1, 2), (2, 3)
            </edges>

        Returns:
            [(0, 1), (1, 2), (2, 3)]
        """
        pattern = r"<edges>(.*?)</edges>"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)

        if not match:
            logger.warning("No <edges> block found, assuming linear flow")
            return []

        edges_text = match.group(1).strip()

        # Extract all (x, y) patterns
        edge_pattern = r"\((\d+)\s*,\s*(\d+)\)"
        edges = []
        for match in re.finditer(edge_pattern, edges_text):
            source = int(match.group(1))
            target = int(match.group(2))
            edges.append((source, target))

        logger.info(f"Extracted {len(edges)} edges: {edges}")
        return edges

    def _extract_prompts(self, text: str) -> Dict[str, str]:
        """
        Extract prompts from <prompts>...</prompts> block.

        Example:
            <prompts>
            AnswerGenerate_0: "Solve this math problem step by step."
            Review_1: "Check if the calculation is correct."
            </prompts>

        Returns:
            {
                "AnswerGenerate_0": "Solve this math problem step by step.",
                "Review_1": "Check if the calculation is correct."
            }
        """
        pattern = r"<prompts>(.*?)</prompts>"
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)

        if not match:
            logger.warning("No <prompts> block found")
            return {}

        prompts_text = match.group(1).strip()

        # Extract key: "value" or key: 'value' patterns
        prompt_pattern = r'(\w+_\d+)\s*:\s*["\']([^"\']+)["\']'
        prompts = {}
        for match in re.finditer(prompt_pattern, prompts_text):
            key = match.group(1)
            value = match.group(2)
            prompts[key] = value

        logger.info(f"Extracted {len(prompts)} prompts")
        return prompts

    def validate_workflow(self, workflow_spec: Dict) -> Tuple[bool, Optional[str]]:
        """
        Validate workflow specification.

        Checks:
        1. All operators are in available_operators
        2. Edges form a valid DAG (no cycles, no self-loops)
        3. Edge indices are within range [0, len(operators))
        4. Prompts are provided for all operators (or none)

        Args:
            workflow_spec: Workflow specification dict

        Returns:
            (is_valid, error_message)
        """
        operators = workflow_spec["operators"]
        edges = workflow_spec["edges"]
        prompts = workflow_spec["prompts"]

        # Check 1: Valid operators
        for op in operators:
            if op not in self.available_operators:
                return False, f"Unknown operator: {op}"

        # Check 2: No self-loops
        for source, target in edges:
            if source == target:
                return False, f"Self-loop detected: ({source}, {target})"

        # Check 3: Edge indices in range
        num_operators = len(operators)
        for source, target in edges:
            if source < 0 or source >= num_operators:
                return False, f"Source index {source} out of range [0, {num_operators})"
            if target < 0 or target >= num_operators:
                return False, f"Target index {target} out of range [0, {num_operators})"

        # Check 4: No cycles (simple DFS-based cycle detection)
        if edges:
            has_cycle = self._has_cycle(num_operators, edges)
            if has_cycle:
                return False, "Cycle detected in workflow graph"

        # Check 5: Prompts format
        for i, op in enumerate(operators):
            expected_key = f"{op}_{i}"
            if expected_key not in prompts:
                logger.warning(f"Missing prompt for {expected_key}, will use default")
                # Not a hard error, just log warning

        return True, None

    def _has_cycle(self, num_nodes: int, edges: List[Tuple[int, int]]) -> bool:
        """
        Detect cycles in directed graph using DFS.

        Args:
            num_nodes: Number of nodes
            edges: List of (source, target) edges

        Returns:
            True if cycle exists, False otherwise
        """
        # Build adjacency list
        adj = [[] for _ in range(num_nodes)]
        for source, target in edges:
            adj[source].append(target)

        # DFS with color marking
        # WHITE = 0, GRAY = 1, BLACK = 2
        color = [0] * num_nodes

        def dfs(node: int) -> bool:
            if color[node] == 1:  # GRAY - back edge found
                return True
            if color[node] == 2:  # BLACK - already processed
                return False

            color[node] = 1  # Mark as GRAY
            for neighbor in adj[node]:
                if dfs(neighbor):
                    return True
            color[node] = 2  # Mark as BLACK
            return False

        # Check all nodes (for disconnected graphs)
        for i in range(num_nodes):
            if color[i] == 0:
                if dfs(i):
                    return True

        return False

    def _invalid_workflow(self, error_message: str) -> Dict:
        """
        Create an invalid workflow specification.

        Args:
            error_message: Description of the error

        Returns:
            Invalid workflow dict
        """
        return {
            "operators": [],
            "edges": [],
            "prompts": {},
            "valid": False,
            "error_message": error_message,
        }

    def generate_default_workflow(self, problem_type: str = "math") -> Dict:
        """
        Generate a simple default workflow for bootstrapping.

        Args:
            problem_type: "math", "code", or "qa"

        Returns:
            Default workflow specification
        """
        if problem_type == "code":
            return {
                "operators": ["Programmer", "Test"],
                "edges": [(0, 1)],
                "prompts": {
                    "Programmer_0": "Generate a Python solution for this problem.",
                    "Test_1": "Test the solution with the provided test cases.",
                },
                "valid": True,
                "error_message": None,
            }
        elif problem_type == "qa":
            return {
                "operators": ["AnswerGenerate", "Format"],
                "edges": [(0, 1)],
                "prompts": {
                    "AnswerGenerate_0": "Answer this question based on the given context.",
                    "Format_1": "Format the answer clearly.",
                },
                "valid": True,
                "error_message": None,
            }
        else:  # math
            return {
                "operators": ["AnswerGenerate"],
                "edges": [],
                "prompts": {
                    "AnswerGenerate_0": "Solve this math problem step by step.",
                },
                "valid": True,
                "error_message": None,
            }


# Example usage and testing
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    generator = WorkflowGenerator()

    # Test case 1: Valid workflow
    llm_output_1 = """
    <operators>
    AnswerGenerate, Review, Revise
    </operators>

    <edges>
    (0, 1), (1, 2)
    </edges>

    <prompts>
    AnswerGenerate_0: "Solve this math problem step by step."
    Review_1: "Check if the calculation is correct."
    Revise_2: "Fix any errors."
    </prompts>
    """

    result_1 = generator.parse(llm_output_1)
    print("\nTest 1 - Valid workflow:")
    print(f"Valid: {result_1['valid']}")
    print(f"Operators: {result_1['operators']}")
    print(f"Edges: {result_1['edges']}")
    print(f"Prompts: {result_1['prompts']}")

    # Test case 2: Invalid workflow with cycle
    llm_output_2 = """
    <operators>
    AnswerGenerate, Review, Revise
    </operators>

    <edges>
    (0, 1), (1, 2), (2, 1)
    </edges>

    <prompts>
    AnswerGenerate_0: "Solve this math problem step by step."
    Review_1: "Check if the calculation is correct."
    Revise_2: "Fix any errors."
    </prompts>
    """

    result_2 = generator.parse(llm_output_2)
    print("\nTest 2 - Invalid workflow with cycle:")
    print(f"Valid: {result_2['valid']}")
    print(f"Error: {result_2['error_message']}")

    # Test case 3: Default workflow
    default_workflow = generator.generate_default_workflow("math")
    print("\nTest 3 - Default math workflow:")
    print(f"Operators: {default_workflow['operators']}")
    print(f"Prompts: {default_workflow['prompts']}")
