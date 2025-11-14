"""
AFlow-ROLL Online: Core Components

This package contains the core components for online reinforcement learning
of workflow generation:

- WorkflowGenerator: Parse LLM output into workflow specifications
- AFlowExecutor: Execute workflows using AFlow framework
- WorkflowEvaluator: Evaluate workflow performance on benchmarks
- OnlineWorkflowRewardWorker: Compute rewards for ROLL training
"""

from .workflow_generator import WorkflowGenerator
from .aflow_executor import AFlowExecutor
from .workflow_evaluator import WorkflowEvaluator, load_eval_samples_from_jsonl

try:
    from .online_workflow_reward_worker import OnlineWorkflowRewardWorker
    HAS_ROLL = True
except ImportError:
    OnlineWorkflowRewardWorker = None
    HAS_ROLL = False

__all__ = [
    "WorkflowGenerator",
    "AFlowExecutor",
    "WorkflowEvaluator",
    "load_eval_samples_from_jsonl",
    "OnlineWorkflowRewardWorker",
    "HAS_ROLL",
]
