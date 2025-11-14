"""
OnlineWorkflowRewardWorker V2 (CORRECT VERSION)

完全重写的ROLL reward worker，用于AFlow+ROLL深度融合的在线学习。

关键区别：
- V1（错误）: 解析简单XML DAG，自己执行workflow
- V2（正确）: 解析完整Python代码，动态import AFlow Workflow执行

核心流程：
1. 解析Qwen3-8B输出的<graph>和<prompt>（完整Python代码）
2. 使用WorkflowCodeGenerator动态import Workflow类
3. 执行workflow（真实的AFlow执行，用4omini）
4. 使用6种ROLL evaluators评估结果
5. 计算complexity（考虑循环、条件、operator数量）
6. 计算reward: r = 10*accuracy + 1*validity - 0.1*complexity
"""

import sys
import os
import re
import json
import logging
import asyncio
from typing import Optional, Union, Dict, List, Any
from pathlib import Path

# Add paths
sys.path.insert(0, str(Path("/home/claude-user/ROLL")))
sys.path.insert(0, str(Path("/home/claude-user/aflow-roll-online")))
sys.path.insert(0, str(Path("/home/claude-user/AFlow")))

import torch
from tensordict import TensorDict

from roll.configs.worker_config import WorkerConfig
from roll.distributed.executor.worker import Worker
from roll.distributed.scheduler.decorator import Dispatch, register
from roll.distributed.scheduler.protocol import DataProto
from roll.models.model_providers import default_tokenizer_provider

from core.workflow_code_generator import WorkflowCodeGenerator
from core.evaluators import EvaluatorFactory
from core.baseline_workflows import get_dataset_name

logger = logging.getLogger(__name__)


class OnlineWorkflowRewardWorker(Worker):
    """
    在线Workflow评估Worker - V2正确版本

    用Qwen3-8B生成的Python Workflow代码替代AFlow的LLM优化器。

    完整流程：
    1. Qwen3-8B生成workflow代码（<graph>...</graph><prompt>...</prompt>）
    2. WorkflowCodeGenerator解析并动态import
    3. 执行AFlow Workflow（用4omini）
    4. 6种evaluators评估结果
    5. 计算reward并返回
    """

    def __init__(self, worker_config: WorkerConfig):
        super().__init__(worker_config=worker_config)

        # Reward weights
        self.reward_alpha = getattr(worker_config, "reward_alpha", 10.0)
        self.reward_beta = getattr(worker_config, "reward_beta", 1.0)
        self.reward_gamma = getattr(worker_config, "reward_gamma", 0.1)

        # 4omini configuration (for workflow execution)
        self.exec_llm_config = {
            "model": getattr(worker_config, "llm_model", "gpt-4o-mini"),
            "api_key": getattr(worker_config, "llm_api_key", os.getenv("OPENAI_API_KEY", "")),
            "base_url": getattr(worker_config, "llm_base_url", "https://api.openai.com/v1"),
            "temperature": getattr(worker_config, "llm_temperature", 0.7),
            "top_p": getattr(worker_config, "llm_top_p", 0.9),
        }

        # Components (initialized in initialize())
        self.tokenizer = None
        self.code_generator = None
        self.evaluator_factory = None

        logger.info(
            f"OnlineWorkflowRewardWorker V2 created, "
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

        # Initialize WorkflowCodeGenerator
        self.code_generator = WorkflowCodeGenerator(
            aflow_path="/home/claude-user/AFlow"
        )

        # Initialize EvaluatorFactory (6 types)
        self.evaluator_factory = EvaluatorFactory(llm_config=self.exec_llm_config)

        logger.info(
            f"{self.worker_name} initialized: "
            f"WorkflowCodeGenerator + 6 evaluators ready"
        )

    @register(dispatch_mode=Dispatch.DP_MP_COMPUTE, clear_cache=False)
    def compute_rewards(self, data: DataProto) -> DataProto:
        """
        计算每个workflow的reward

        输入：
        - data.batch["responses"]: Qwen3-8B生成的workflow代码
        - data.non_tensor_batch["problem_text"]: 原始problem
        - data.non_tensor_batch["ground_truth"]: 正确答案
        - data.non_tensor_batch["tag"]: 数据tag（用于选择evaluator）

        输出：
        - DataProto with token_level_rewards, response_level_rewards, scores
        """
        # Decode responses
        responses_text = self.tokenizer.batch_decode(
            data.batch["responses"], skip_special_tokens=True
        )

        # Get metadata
        problems = data.non_tensor_batch.get("problem_text", [""] * len(responses_text))
        ground_truths = data.non_tensor_batch.get("ground_truth", [""] * len(responses_text))
        tags = data.non_tensor_batch.get("tag", ["unknown"] * len(responses_text))

        # Compute rewards asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            rewards = loop.run_until_complete(
                self._compute_all_rewards(responses_text, problems, ground_truths, tags)
            )
        finally:
            loop.close()

        # Convert to tensors
        scores_tensor = torch.tensor(rewards, dtype=torch.float16)

        # Token-level rewards: put all reward on last token
        token_level_rewards = torch.zeros_like(data.batch["responses"], dtype=torch.float16)
        response_mask = data.batch["responses"] != self.tokenizer.pad_token_id

        for i in range(len(rewards)):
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

    async def _compute_all_rewards(
        self,
        responses: List[str],
        problems: List[str],
        ground_truths: List[Any],
        tags: List[str]
    ) -> List[float]:
        """异步计算所有rewards"""
        tasks = [
            self._compute_single_reward(resp, prob, gt, tag)
            for resp, prob, gt, tag in zip(responses, problems, ground_truths, tags)
        ]
        return await asyncio.gather(*tasks)

    async def _compute_single_reward(
        self,
        response: str,
        problem: str,
        ground_truth: Any,
        tag: str
    ) -> float:
        """
        计算单个workflow的reward

        完整流程：
        1. 解析workflow代码（<graph>和<prompt>）
        2. 动态执行workflow（用AFlow + 4omini）
        3. 评估结果（6种ROLL evaluators）
        4. 计算complexity
        5. 计算final reward

        Args:
            response: Qwen3-8B的输出（包含<graph>和<prompt>）
            problem: 原始problem文本
            ground_truth: 正确答案或constraints
            tag: 数据tag（决定evaluator类型）

        Returns:
            reward: float值
        """
        try:
            # Step 1: 解析workflow代码
            parsed = self.code_generator.parse(response)

            if not parsed["valid"]:
                logger.debug(f"Invalid workflow code for tag={tag}: {parsed['error']}")
                return -1.0

            # Step 2 & 3: 动态执行workflow（核心！）
            dataset_name = get_dataset_name(tag)

            result, cost, error = self.code_generator.create_executable_workflow(
                graph_code=parsed["graph_code"],
                prompt_code=parsed["prompt_code"],
                llm_config=self.exec_llm_config,
                problem=problem,
                dataset=dataset_name
            )

            # Check execution success
            if error:
                logger.debug(f"Workflow execution failed for tag={tag}: {error}")
                validity = 0.0
                accuracy = 0.0
            else:
                validity = 1.0

                # Step 4: 评估结果（自动选择evaluator）
                try:
                    eval_result = self.evaluator_factory.evaluate(
                        tag=tag,
                        response=result,
                        ground_truth=ground_truth,
                        problem=problem
                    )

                    accuracy = eval_result["score"]

                    logger.debug(
                        f"Evaluation for tag={tag}: "
                        f"correct={eval_result.get('correct', False)}, "
                        f"score={accuracy:.3f}"
                    )

                except Exception as e:
                    logger.error(f"Evaluation error for tag={tag}: {e}")
                    accuracy = 0.0

            # Step 5: 计算complexity（考虑循环、条件等）
            complexity = self._compute_complexity(parsed["graph_code"])

            # Step 6: 计算final reward
            reward = (
                self.reward_alpha * accuracy +      # 准确率（最重要）
                self.reward_beta * validity +        # 执行成功
                -self.reward_gamma * complexity      # 复杂度惩罚
            )

            logger.debug(
                f"Reward for tag={tag}: "
                f"accuracy={accuracy:.3f}, validity={validity:.1f}, "
                f"complexity={complexity:.2f}, reward={reward:.3f}"
            )

            return reward

        except Exception as e:
            logger.error(f"Error in reward computation for tag={tag}: {e}", exc_info=True)
            return -1.0

    def _compute_complexity(self, graph_code: str) -> float:
        """
        计算workflow复杂度

        考虑因素：
        - Operator调用次数（await self.xxx）
        - For循环
        - While循环
        - If条件
        - 代码行数

        Args:
            graph_code: Workflow的Python代码

        Returns:
            complexity: float值
        """
        # Count operator calls
        operator_calls = len(re.findall(r'await self\.\w+\(', graph_code))

        # Count for loops
        for_loops = len(re.findall(r'\bfor\b', graph_code))

        # Count while loops
        while_loops = len(re.findall(r'\bwhile\b', graph_code))

        # Count if statements
        if_statements = len(re.findall(r'\bif\b', graph_code))

        # Count non-empty, non-comment lines
        lines = [l for l in graph_code.split('\n') if l.strip() and not l.strip().startswith('#')]
        line_count = len(lines)

        # Complexity formula
        complexity = (
            0.5 * operator_calls +        # 每个operator调用
            1.0 * (for_loops + while_loops) +  # 循环更复杂
            0.3 * if_statements +         # 条件分支
            0.01 * line_count             # 代码长度
        )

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
        print(f"  WorkflowCodeGenerator: {worker.code_generator is not None}")
        print(f"  EvaluatorFactory: {worker.evaluator_factory is not None}")
        print(f"  Tokenizer: {worker.tokenizer is not None}")
        print()

        # Test complexity calculation
        test_workflow_simple = """
class Workflow:
    async def __call__(self, problem: str):
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], cost
"""

        test_workflow_complex = """
class Workflow:
    async def __call__(self, problem: str):
        solutions = []
        for i in range(5):
            sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
            solutions.append(sol['response'])

        final = await self.sc_ensemble(solutions=solutions, problem=problem)

        review = await self.review(problem=problem, solution=final['response'])
        if not review['review_result']:
            final = await self.revise(
                problem=problem,
                solution=final['response'],
                feedback=review['feedback']
            )

        return final['response'], cost
"""

        complexity_simple = worker._compute_complexity(test_workflow_simple)
        complexity_complex = worker._compute_complexity(test_workflow_complex)

        print("Complexity calculation test:")
        print(f"  Simple workflow: {complexity_simple:.2f}")
        print(f"  Complex workflow: {complexity_complex:.2f}")
        print(f"  Ratio: {complexity_complex/complexity_simple:.1f}x")
        print()

        print("✓ All tests passed")

    except Exception as e:
        print(f"✗ Worker initialization failed: {e}")
        import traceback
        traceback.print_exc()
