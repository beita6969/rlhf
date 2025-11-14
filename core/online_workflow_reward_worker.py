"""
OnlineWorkflowRewardWorker: Multi-domain ROLL reward worker for online workflow evaluation

This module implements a ROLL-compatible reward worker that:
1. Parses workflow specifications from Qwen3-8B
2. Executes workflows using AFlow with 4omini
3. Evaluates results using 6 different evaluators (based on data tag)
4. Computes rewards for GRPO training

Supported evaluation types:
- Math (29.5%): math_verify library
- CrossThinkQA (21.3%): Multiple choice with boxed format
- LLM Judge (17.6%): OpenAI API judge
- Code (16.9%): Local code execution
- IFEval (14.5%): Instruction following (26 constraints)
- GPQA (1.7%): Multiple choice boxed
"""

import sys
import os
import json
import logging
import asyncio
from typing import Optional, Union, Dict, List, Any
from pathlib import Path

# Add paths
sys.path.insert(0, str(Path("/home/claude-user/ROLL")))
sys.path.insert(0, str(Path("/home/claude-user/aflow-roll-online")))

import torch
from tensordict import TensorDict

from roll.configs.worker_config import WorkerConfig
from roll.distributed.executor.worker import Worker
from roll.distributed.scheduler.decorator import Dispatch, register
from roll.distributed.scheduler.protocol import DataProto
from roll.models.model_providers import default_tokenizer_provider

from core.workflow_generator import WorkflowGenerator
from core.aflow_executor import AFlowExecutor
from core.evaluators import EvaluatorFactory

logger = logging.getLogger(__name__)


class OnlineWorkflowRewardWorker(Worker):
    """
    Multi-domain online workflow reward worker for ROLL training.

    This worker automatically selects the appropriate evaluator based on the data tag:
    - deepmath_103k, MATH-500, OlympiadBench, aime2024/2025 → Math evaluator
    - crossthinkqa → CrossThinkQA evaluator
    - RLVR → LLM Judge evaluator
    - KodCode → Code Sandbox evaluator
    - ifeval → IFEval evaluator
    - gpqa_diamond_boxed → GPQA evaluator
    """

    def __init__(self, worker_config: WorkerConfig):
        super().__init__(worker_config=worker_config)

        # Reward weights
        self.reward_alpha = getattr(worker_config, "reward_alpha", 10.0)
        self.reward_beta = getattr(worker_config, "reward_beta", 1.0)
        self.reward_gamma = getattr(worker_config, "reward_gamma", 0.1)

        # LLM config for 4omini (used by AFlow execution and LLM judge)
        self.llm_config = {
            "model": getattr(worker_config, "llm_model", "gpt-4o-mini"),
            "api_key": getattr(worker_config, "llm_api_key", os.getenv("OPENAI_API_KEY", "")),
            "base_url": getattr(worker_config, "llm_base_url", "https://api.openai.com/v1"),
            "temperature": getattr(worker_config, "llm_temperature", 0.7),
            "top_p": getattr(worker_config, "llm_top_p", 0.9),
        }

        # Components (initialized in initialize())
        self.tokenizer = None
        self.workflow_generator = None
        self.aflow_executor = None
        self.evaluator_factory = None

        logger.info(
            f"OnlineWorkflowRewardWorker created with multi-domain support, "
            f"reward_weights=(α={self.reward_alpha}, β={self.reward_beta}, γ={self.reward_gamma})"
        )

    @register(dispatch_mode=Dispatch.ONE_TO_ALL)
    def initialize(self, pipeline_config):
        """Initialize worker components."""
        super().initialize(pipeline_config)

        # Initialize tokenizer
        self.tokenizer = default_tokenizer_provider(
            model_args=self.worker_config.model_args
        )

        # Initialize WorkflowGenerator
        self.workflow_generator = WorkflowGenerator()

        # Initialize AFlowExecutor
        self.aflow_executor = AFlowExecutor(llm_config=self.llm_config)

        # Initialize EvaluatorFactory (supports all 6 evaluation types)
        self.evaluator_factory = EvaluatorFactory(llm_config=self.llm_config)

        logger.info(
            f"{self.worker_name} initialized with 6 evaluation types: "
            f"math, crossthinkqa, llm_judge, code, ifeval, gpqa"
        )

    @register(dispatch_mode=Dispatch.DP_MP_COMPUTE, clear_cache=False)
    def compute_rewards(self, data: DataProto) -> DataProto:
        """
        Compute rewards for workflow specifications.

        Args:
            data: DataProto containing:
                - batch["prompts"]: Tensor of prompt token ids
                - batch["responses"]: Tensor of response token ids
                - non_tensor_batch["ground_truth"]: List of ground truth answers
                - non_tensor_batch["tag"]: List of data tags (determines evaluator type)
                - non_tensor_batch["prompt"]: List of original problem texts

        Returns:
            DataProto containing:
                - token_level_rewards: Tensor shape (bs, response_len)
                - response_level_rewards: Tensor shape (bs,)
                - scores: Tensor shape (bs,)
        """
        # Decode prompts and responses
        prompts_text = self.tokenizer.batch_decode(
            data.batch["prompts"], skip_special_tokens=True
        )
        responses_text = self.tokenizer.batch_decode(
            data.batch["responses"], skip_special_tokens=True
        )

        # Get metadata
        ground_truths = data.non_tensor_batch.get("ground_truth", [""] * len(prompts_text))
        tags = data.non_tensor_batch.get("tag", ["unknown"] * len(prompts_text))
        problems = data.non_tensor_batch.get("prompt", [""] * len(prompts_text))

        # Process each response asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            rewards = loop.run_until_complete(
                self._compute_rewards_async(
                    prompts_text, responses_text, ground_truths, tags, problems
                )
            )
        finally:
            loop.close()

        # Convert to tensors
        scores_tensor = torch.tensor(rewards, dtype=torch.float16)

        # Token-level rewards: put all reward on last token
        token_level_rewards = torch.zeros_like(data.batch["responses"], dtype=torch.float16)
        response_mask = data.batch["responses"] != self.tokenizer.pad_token_id

        for i in range(len(rewards)):
            # Find last non-pad token
            last_token_idx = response_mask[i].sum() - 1
            if last_token_idx >= 0:
                token_level_rewards[i, last_token_idx] = scores_tensor[i]

        # Create output
        output = DataProto.from_dict(
            tensors={
                "token_level_rewards": token_level_rewards,
                "response_level_rewards": scores_tensor,
                "scores": scores_tensor,
            }
        )

        # Add metrics
        output.meta_info = {
            "metrics": {
                f"{self.cluster_name}/reward_mean": scores_tensor.mean().item(),
                f"{self.cluster_name}/reward_std": scores_tensor.std().item(),
                f"{self.cluster_name}/reward_max": scores_tensor.max().item(),
                f"{self.cluster_name}/reward_min": scores_tensor.min().item(),
            }
        }

        return output

    async def _compute_rewards_async(
        self,
        prompts: List[str],
        responses: List[str],
        ground_truths: List[Any],
        tags: List[str],
        problems: List[str],
    ) -> List[float]:
        """
        Compute rewards asynchronously for all samples.

        Args:
            prompts: List of full prompt texts (with instructions)
            responses: List of workflow specifications
            ground_truths: List of ground truth answers/constraints
            tags: List of data tags (determines evaluator type)
            problems: List of original problem texts

        Returns:
            List of reward values
        """
        rewards = []

        for prompt, response, ground_truth, tag, problem in zip(
            prompts, responses, ground_truths, tags, problems
        ):
            reward = await self._compute_single_reward(
                prompt, response, ground_truth, tag, problem
            )
            rewards.append(reward)

        return rewards

    async def _compute_single_reward(
        self, prompt: str, response: str, ground_truth: Any, tag: str, problem: str
    ) -> float:
        """
        Compute reward for a single workflow.

        Process:
        1. Parse workflow specification from Qwen3-8B output
        2. Execute workflow using AFlow with 4omini
        3. Evaluate result using tag-specific evaluator
        4. Compute final reward: r = α·accuracy + β·validity - γ·complexity

        Args:
            prompt: Full prompt text (with instructions)
            response: Workflow specification from Qwen3-8B
            ground_truth: Correct answer or constraints
            tag: Data tag (determines evaluation type)
            problem: Original problem text

        Returns:
            Reward value
        """
        try:
            # 1. Parse workflow specification
            workflow_spec = self.workflow_generator.parse(response)

            # 2. Check validity
            if not workflow_spec["valid"]:
                # Invalid workflow: negative reward
                logger.debug(f"Invalid workflow for tag={tag}: {workflow_spec['error_message']}")
                return -1.0

            # 3. Extract problem from prompt (if not provided)
            if not problem:
                problem = self._extract_problem_from_prompt(prompt)

            # 4. Execute workflow using AFlow
            try:
                exec_result = await self.aflow_executor.execute_workflow(
                    workflow_spec, problem
                )

                if not exec_result["success"]:
                    # Execution failed
                    logger.debug(f"Workflow execution failed for tag={tag}")
                    validity = 0.0
                    accuracy = 0.0
                else:
                    validity = 1.0
                    workflow_output = exec_result["result"]

                    # 5. Evaluate using tag-specific evaluator
                    eval_result = self.evaluator_factory.evaluate(
                        tag=tag,
                        response=workflow_output,
                        ground_truth=ground_truth,
                        problem=problem,
                    )

                    accuracy = eval_result["score"]

                    logger.debug(
                        f"Evaluation for tag={tag}: "
                        f"correct={eval_result.get('correct', False)}, "
                        f"score={accuracy:.3f}"
                    )

            except Exception as e:
                logger.error(f"Execution/evaluation error for tag={tag}: {e}")
                validity = 0.0
                accuracy = 0.0

            # 6. Compute complexity penalty
            complexity = self._compute_complexity(workflow_spec)

            # 7. Compute final reward
            reward = (
                self.reward_alpha * accuracy
                + self.reward_beta * validity
                - self.reward_gamma * complexity
            )

            logger.debug(
                f"Reward computed for tag={tag}: "
                f"accuracy={accuracy:.3f}, validity={validity:.1f}, "
                f"complexity={complexity:.2f}, reward={reward:.3f}"
            )

            return reward

        except Exception as e:
            logger.error(f"Error computing reward for tag={tag}: {e}", exc_info=True)
            return -1.0

    def _extract_problem_from_prompt(self, prompt: str) -> str:
        """
        Extract actual problem from the full prompt.

        The prompt contains instructions + problem, we need to extract just the problem.

        Args:
            prompt: Full prompt text

        Returns:
            Problem text
        """
        # Look for "Problem:" marker
        if "Problem:" in prompt:
            parts = prompt.split("Problem:", 1)
            if len(parts) > 1:
                problem_part = parts[1]
                # Take until next section or end
                if "Now, design your workflow:" in problem_part:
                    problem = problem_part.split("Now, design your workflow:")[0].strip()
                elif "Available Operators:" in problem_part:
                    problem = problem_part.split("Available Operators:")[0].strip()
                else:
                    problem = problem_part.strip()
                return problem

        # Fallback: return the whole prompt
        return prompt

    def _compute_complexity(self, workflow_spec: Dict) -> float:
        """
        Compute workflow complexity.

        Complexity is based on:
        - Number of operators
        - Number of edges
        - Length of prompts

        Args:
            workflow_spec: Workflow specification

        Returns:
            Complexity score
        """
        num_operators = len(workflow_spec["operators"])
        num_edges = len(workflow_spec["edges"])
        prompts_len = sum(len(p) for p in workflow_spec["prompts"].values())

        complexity = 0.1 * num_operators + 0.05 * num_edges + 0.0001 * prompts_len

        return complexity


# Testing
if __name__ == "__main__":
    from dataclasses import dataclass

    logging.basicConfig(level=logging.INFO)

    @dataclass
    class TestWorkerConfig:
        """Test config"""

        reward_alpha: float = 10.0
        reward_beta: float = 1.0
        reward_gamma: float = 0.1
        llm_model: str = "gpt-4o-mini"
        llm_api_key: str = os.getenv("OPENAI_API_KEY", "test_key")
        llm_base_url: str = "https://api.openai.com/v1"
        llm_temperature: float = 0.7
        llm_top_p: float = 0.9

        @dataclass
        class ModelArgs:
            pretrain: str = "Qwen/Qwen3-8B-Instruct"

        model_args: ModelArgs = ModelArgs()

    # Create worker
    config = TestWorkerConfig()
    worker = OnlineWorkflowRewardWorker(config)

    # Test initialization
    @dataclass
    class MockPipelineConfig:
        pass

    pipeline_config = MockPipelineConfig()

    try:
        worker.initialize(pipeline_config)
        print(f"✓ Worker initialized successfully")
        print(f"  Workflow generator available: {worker.workflow_generator is not None}")
        print(f"  AFlow executor available: {worker.aflow_executor is not None}")
        print(f"  Evaluator factory available: {worker.evaluator_factory is not None}")
        print(f"  Supported evaluation types: 6 (math, crossthinkqa, llm_judge, code, ifeval, gpqa)")
    except Exception as e:
        print(f"✗ Worker initialization failed: {e}")
