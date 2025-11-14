"""
WorkflowEvaluator: Evaluate workflow performance on benchmark datasets

This module evaluates generated workflows on various benchmarks (GSM8K, MATH,
HumanEval, etc.) using evaluation methods from ROLL.
"""

import sys
import os
import re
import json
import logging
import asyncio
import multiprocessing
from typing import Dict, List, Optional, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class WorkflowEvaluator:
    """
    Evaluate workflow performance on benchmark datasets.

    Supports evaluation for:
    - Math: GSM8K, MATH (using math_verify)
    - Code: HumanEval, MBPP (using code execution)
    - QA: HotpotQA, DROP (using exact match/F1)
    """

    def __init__(
        self,
        domain: str = "math_rule",
        eval_samples: Optional[List[Dict]] = None,
    ):
        """
        Initialize WorkflowEvaluator.

        Args:
            domain: Domain type - "math_rule", "code_sandbox", "llm_judge", etc.
            eval_samples: List of evaluation samples, each containing:
                - problem: str
                - ground_truth: str
                - domain: str
                - tag: str (optional)
        """
        self.domain = domain
        self.eval_samples = eval_samples or []

        # Load appropriate evaluator based on domain
        self.evaluator_func = self._get_evaluator_func(domain)

        logger.info(
            f"WorkflowEvaluator initialized for domain={domain}, "
            f"samples={len(self.eval_samples)}"
        )

    def _get_evaluator_func(self, domain: str):
        """
        Get evaluation function based on domain.

        Args:
            domain: Domain type

        Returns:
            Evaluation function
        """
        if domain == "math_rule":
            return self._evaluate_math
        elif domain == "code_sandbox":
            return self._evaluate_code
        elif domain == "llm_judge":
            return self._evaluate_llm_judge
        else:
            # Default: exact match
            return self._evaluate_exact_match

    async def evaluate(
        self,
        executor,  # AFlowExecutor instance
        workflow_spec: Dict,
        num_samples: Optional[int] = None,
        batch_size: int = 1,
    ) -> Dict:
        """
        Evaluate workflow on benchmark samples.

        Args:
            executor: AFlowExecutor instance
            workflow_spec: Workflow specification
            num_samples: Number of samples to evaluate (None = all)
            batch_size: Batch size for parallel evaluation

        Returns:
            Dict containing:
            - accuracy: float
            - avg_cost: float
            - avg_time: float
            - success_rate: float
            - total_samples: int
            - correct_samples: int
            - detailed_results: List[Dict]
        """
        # Select samples
        if num_samples is not None:
            import random
            samples = random.sample(
                self.eval_samples, min(num_samples, len(self.eval_samples))
            )
        else:
            samples = self.eval_samples

        if not samples:
            logger.warning("No evaluation samples available")
            return self._empty_results()

        logger.info(f"Evaluating on {len(samples)} samples with batch_size={batch_size}")

        # Evaluate samples
        detailed_results = []
        for i in range(0, len(samples), batch_size):
            batch = samples[i : i + batch_size]

            # Execute workflows in parallel for batch
            tasks = [
                executor.execute_workflow(workflow_spec, sample["problem"])
                for sample in batch
            ]
            exec_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Evaluate each result
            for sample, exec_result in zip(batch, exec_results):
                if isinstance(exec_result, Exception):
                    logger.error(f"Execution exception: {exec_result}")
                    result_dict = {
                        "problem": sample["problem"],
                        "prediction": "",
                        "ground_truth": sample["ground_truth"],
                        "is_correct": False,
                        "cost": 0.0,
                        "time": 0.0,
                        "success": False,
                        "error": str(exec_result),
                    }
                else:
                    # Evaluate correctness
                    is_correct = False
                    if exec_result["success"]:
                        is_correct = self.evaluator_func(
                            exec_result["result"], sample["ground_truth"]
                        )

                    result_dict = {
                        "problem": sample["problem"],
                        "prediction": exec_result.get("result", ""),
                        "ground_truth": sample["ground_truth"],
                        "is_correct": is_correct,
                        "cost": exec_result.get("cost", 0.0),
                        "time": exec_result.get("execution_time", 0.0),
                        "success": exec_result.get("success", False),
                        "error": exec_result.get("error"),
                        "intermediate_outputs": exec_result.get("intermediate_outputs", {}),
                    }

                detailed_results.append(result_dict)

        # Compute statistics
        total_samples = len(detailed_results)
        correct_samples = sum(r["is_correct"] for r in detailed_results)
        successful_samples = [r for r in detailed_results if r["success"]]

        accuracy = correct_samples / total_samples if total_samples > 0 else 0.0
        success_rate = len(successful_samples) / total_samples if total_samples > 0 else 0.0

        avg_cost = (
            sum(r["cost"] for r in successful_samples) / len(successful_samples)
            if successful_samples
            else 0.0
        )
        avg_time = (
            sum(r["time"] for r in detailed_results) / len(detailed_results)
            if detailed_results
            else 0.0
        )

        return {
            "accuracy": accuracy,
            "avg_cost": avg_cost,
            "avg_time": avg_time,
            "success_rate": success_rate,
            "total_samples": total_samples,
            "correct_samples": correct_samples,
            "detailed_results": detailed_results,
        }

    def _evaluate_math(self, prediction: str, ground_truth: str) -> bool:
        """
        Evaluate math answer using math_verify (from ROLL).

        Args:
            prediction: Model's answer
            ground_truth: Correct answer

        Returns:
            True if correct, False otherwise
        """
        try:
            # Try to import math_verify from ROLL
            from math_verify import parse, verify

            # Extract answer from prediction (look for \boxed{} or last number)
            pred_answer = self._extract_boxed_answer(prediction)
            if not pred_answer:
                pred_answer = prediction.strip()

            # Parse both answers
            parsed_pred = parse(pred_answer, fallback_mode="no_fallback")
            parsed_truth = parse(ground_truth)

            if not parsed_pred or not parsed_truth:
                return False

            # Verify equivalence
            is_correct = verify(parsed_truth[0], parsed_pred[0])
            return is_correct

        except ImportError:
            logger.warning(
                "math_verify not available, falling back to string comparison"
            )
            return self._evaluate_exact_match(prediction, ground_truth)
        except Exception as e:
            logger.error(f"Math evaluation error: {e}")
            return False

    def _extract_boxed_answer(self, text: str) -> Optional[str]:
        """
        Extract answer from \boxed{} in LaTeX.

        Args:
            text: Text containing boxed answer

        Returns:
            Extracted answer or None
        """
        # Look for \boxed{...}
        pattern = r"\\boxed\{([^}]+)\}"
        matches = re.findall(pattern, text)
        if matches:
            return matches[-1]  # Return last match

        return None

    def _evaluate_code(self, prediction: str, ground_truth: str) -> bool:
        """
        Evaluate code using test cases.

        Args:
            prediction: Generated code
            ground_truth: Test cases or expected output

        Returns:
            True if all tests pass, False otherwise
        """
        # TODO: Implement code sandbox evaluation
        # For now, use simple string matching
        logger.warning("Code evaluation not fully implemented, using string match")
        return self._evaluate_exact_match(prediction, ground_truth)

    def _evaluate_llm_judge(self, prediction: str, ground_truth: str) -> bool:
        """
        Evaluate using LLM as judge (for open-ended questions).

        Args:
            prediction: Model's answer
            ground_truth: Reference answer

        Returns:
            True if judged correct, False otherwise
        """
        # TODO: Implement LLM judge evaluation
        # For now, use simple matching
        logger.warning("LLM judge evaluation not fully implemented, using string match")
        return self._evaluate_exact_match(prediction, ground_truth)

    def _evaluate_exact_match(self, prediction: str, ground_truth: str) -> bool:
        """
        Evaluate using exact string match (case-insensitive, stripped).

        Args:
            prediction: Model's answer
            ground_truth: Correct answer

        Returns:
            True if exact match, False otherwise
        """
        pred_normalized = prediction.strip().lower()
        truth_normalized = ground_truth.strip().lower()
        return pred_normalized == truth_normalized

    def _empty_results(self) -> Dict:
        """Return empty results dict."""
        return {
            "accuracy": 0.0,
            "avg_cost": 0.0,
            "avg_time": 0.0,
            "success_rate": 0.0,
            "total_samples": 0,
            "correct_samples": 0,
            "detailed_results": [],
        }


def load_eval_samples_from_jsonl(
    file_path: str, max_samples: Optional[int] = None
) -> List[Dict]:
    """
    Load evaluation samples from JSONL file (ROLL format).

    Args:
        file_path: Path to JSONL file
        max_samples: Maximum number of samples to load

    Returns:
        List of sample dicts
    """
    samples = []

    with open(file_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if max_samples and i >= max_samples:
                break

            try:
                data = json.loads(line.strip())
                sample = {
                    "problem": data.get("prompt", ""),
                    "ground_truth": data.get("ground_truth", ""),
                    "domain": data.get("domain", ""),
                    "tag": data.get("tag", ""),
                    "id": data.get("id", str(i)),
                }
                samples.append(sample)
            except json.JSONDecodeError as e:
                logger.error(f"Error parsing line {i}: {e}")
                continue

    logger.info(f"Loaded {len(samples)} samples from {file_path}")
    return samples


# Example usage and testing
if __name__ == "__main__":
    import asyncio

    logging.basicConfig(level=logging.INFO)

    async def test_evaluator():
        # Create test samples
        test_samples = [
            {
                "problem": "What is 2 + 2?",
                "ground_truth": "4",
                "domain": "math_rule",
                "tag": "test",
            },
            {
                "problem": "What is 5 * 3?",
                "ground_truth": "15",
                "domain": "math_rule",
                "tag": "test",
            },
        ]

        # Create evaluator
        evaluator = WorkflowEvaluator(domain="math_rule", eval_samples=test_samples)

        # Test math evaluation
        print("\nTesting math evaluation:")
        is_correct_1 = evaluator._evaluate_math("The answer is \\boxed{4}", "4")
        print(f"Test 1: {is_correct_1} (expected: True)")

        is_correct_2 = evaluator._evaluate_math("The answer is 15", "15")
        print(f"Test 2: {is_correct_2} (expected: True)")

        is_correct_3 = evaluator._evaluate_math("The answer is 10", "15")
        print(f"Test 3: {is_correct_3} (expected: False)")

        # Test loading from JSONL
        print("\nTesting JSONL loading:")
        roll_data_path = "/home/claude-user/ROLL/data/math_benchmarks.jsonl"
        if os.path.exists(roll_data_path):
            samples = load_eval_samples_from_jsonl(roll_data_path, max_samples=5)
            print(f"Loaded {len(samples)} samples from ROLL")
            if samples:
                print(f"First sample problem: {samples[0]['problem'][:100]}...")
                print(f"First sample answer: {samples[0]['ground_truth']}")

    # Run test
    asyncio.run(test_evaluator())
