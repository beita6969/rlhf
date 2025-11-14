"""
Baseline Workflows - Starting point for Qwen3-8B

These are the simplest workflows for each problem type, directly from AFlow.
Qwen3-8B will learn to improve upon these baselines through GRPO training.

All baselines follow AFlow's exact structure and use AFlow's operators.
"""

# Generic baseline (suitable for most problems)
GENERIC_BASELINE = """from typing import Literal
import operator
import prompt as prompt_custom
from scripts.async_llm import create_llm_instance

DatasetType = Literal["HumanEval", "MBPP", "GSM8K", "MATH", "HotpotQA", "DROP"]

class Workflow:
    def __init__(
        self,
        name: str,
        llm_config,
        dataset: DatasetType,
    ) -> None:
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], self.llm.get_usage_summary()["total_cost"]
"""

# Math-specific baseline (for MATH, GSM8K, etc.)
MATH_BASELINE = """from typing import Literal
import operator
import prompt as prompt_custom
from scripts.async_llm import create_llm_instance

DatasetType = Literal["HumanEval", "MBPP", "GSM8K", "MATH", "HotpotQA", "DROP"]

class Workflow:
    def __init__(
        self,
        name: str,
        llm_config,
        dataset: DatasetType,
    ) -> None:
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        \"\"\"
        Simple baseline for math problems
        \"\"\"
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], self.llm.get_usage_summary()["total_cost"]
"""

# Code-specific baseline (for HumanEval, MBPP, KodCode)
CODE_BASELINE = """from typing import Literal
import operator
import prompt as prompt_custom
from scripts.async_llm import create_llm_instance

DatasetType = Literal["HumanEval", "MBPP", "GSM8K", "MATH", "HotpotQA", "DROP"]

class Workflow:
    def __init__(
        self,
        name: str,
        llm_config,
        dataset: DatasetType,
    ) -> None:
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)
        self.custom_code_generate = operator.CustomCodeGenerate(self.llm)

    async def __call__(self, problem: str, entry_point: str = "solve"):
        \"\"\"
        Simple baseline for code problems
        Uses CustomCodeGenerate for standard code generation
        \"\"\"
        solution = await self.custom_code_generate(
            problem=problem,
            entry_point=entry_point,
            instruction=""
        )
        return solution['response'], self.llm.get_usage_summary()["total_cost"]
"""

# QA-specific baseline (for HotpotQA, DROP, CrossThinkQA, etc.)
QA_BASELINE = """from typing import Literal
import operator
import prompt as prompt_custom
from scripts.async_llm import create_llm_instance

DatasetType = Literal["HumanEval", "MBPP", "GSM8K", "MATH", "HotpotQA", "DROP"]

class Workflow:
    def __init__(
        self,
        name: str,
        llm_config,
        dataset: DatasetType,
    ) -> None:
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        \"\"\"
        Simple baseline for QA problems
        \"\"\"
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], self.llm.get_usage_summary()["total_cost"]
"""


def get_baseline_workflow(tag: str) -> str:
    """
    Get appropriate baseline workflow based on data tag.

    Args:
        tag: Data tag (e.g., "deepmath_103k", "KodCode", "crossthinkqa")

    Returns:
        Baseline workflow code string
    """
    # Math tags
    if tag in ['deepmath_103k', 'MATH-500', 'OlympiadBench', 'aime2024', 'aime2025', 'GSM8K']:
        return MATH_BASELINE

    # Code tags
    elif tag in ['KodCode', 'HumanEval', 'MBPP']:
        return CODE_BASELINE

    # QA tags
    elif tag in ['crossthinkqa', 'HotpotQA', 'DROP', 'RLVR', 'ifeval', 'gpqa_diamond_boxed']:
        return QA_BASELINE

    # Default
    else:
        return GENERIC_BASELINE


def get_dataset_name(tag: str) -> str:
    """
    Infer AFlow dataset name from tag.

    Args:
        tag: Data tag

    Returns:
        Dataset name (MATH, HumanEval, HotpotQA, etc.)
    """
    if tag in ['deepmath_103k', 'MATH-500', 'OlympiadBench', 'aime2024', 'aime2025']:
        return "MATH"
    elif tag == 'GSM8K':
        return "GSM8K"
    elif tag in ['KodCode', 'HumanEval']:
        return "HumanEval"
    elif tag == 'MBPP':
        return "MBPP"
    elif tag in ['crossthinkqa', 'HotpotQA']:
        return "HotpotQA"
    elif tag == 'DROP':
        return "DROP"
    else:
        return "MATH"  # Default


# Testing
if __name__ == "__main__":
    print("="*80)
    print("Baseline Workflows Test")
    print("="*80)

    test_tags = [
        "deepmath_103k",
        "KodCode",
        "crossthinkqa",
        "ifeval"
    ]

    for tag in test_tags:
        baseline = get_baseline_workflow(tag)
        dataset = get_dataset_name(tag)

        print(f"\nTag: {tag}")
        print(f"Dataset: {dataset}")
        print(f"Baseline length: {len(baseline)} chars")
        print(f"Has Workflow class: {'class Workflow:' in baseline}")
        print(f"Has async __call__: {'async def __call__' in baseline}")

    print("\n" + "="*80)
    print("✓ All baselines validated")
    print("="*80)
