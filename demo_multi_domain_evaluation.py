"""
Multi-Domain Evaluation Demo

This script demonstrates the core functionality:
1. Parse workflow specification
2. Execute workflow with AFlow and 4omini
3. Evaluate using appropriate evaluator based on tag
4. Compute reward

This is the CORE of what OnlineWorkflowRewardWorker does during training.
"""

import sys
import os
import asyncio
from pathlib import Path

# Setup paths
sys.path.insert(0, str(Path("/home/claude-user/aflow-roll-online")))
sys.path.insert(0, str(Path("/home/claude-user/ROLL")))
sys.path.insert(0, str(Path("/home/claude-user/AFlow")))

from core.workflow_generator import WorkflowGenerator
from core.aflow_executor import AFlowExecutor
from core.evaluators import EvaluatorFactory

# Set API key
os.environ["OPENAI_API_KEY"] = ""YOUR_OPENAI_API_KEY_HERE""

print("="*80)
print("🚀 Multi-Domain Online Evaluation Demo")
print("="*80)
print()

# Test workflow specification (from Qwen3-8B)
test_workflow_spec_text = """
<operators>
AnswerGenerate, Review
</operators>

<edges>
(0, 1)
</edges>

<prompts>
AnswerGenerate_0: "Solve this step by step and box your final answer."
Review_1: "Check if the answer is correct."
</prompts>
"""

# Test problem and answer
test_problem = "What is 25 * 4?"
test_ground_truth = "100"
test_tag = "deepmath_103k"  # Math evaluator

print(f"Test Problem: {test_problem}")
print(f"Ground Truth: {test_ground_truth}")
print(f"Tag: {test_tag} (will use Math evaluator)")
print()

async def run_demo():
    print("-" * 80)
    print("Step 1: Parse workflow specification")
    print("-" * 80)

    generator = WorkflowGenerator()
    workflow_spec = generator.parse(test_workflow_spec_text)

    print(f"✓ Parsed workflow:")
    print(f"  Operators: {workflow_spec['operators']}")
    print(f"  Edges: {workflow_spec['edges']}")
    print(f"  Valid: {workflow_spec['valid']}")
    print()

    print("-" * 80)
    print("Step 2: Execute workflow with AFlow (using gpt-4o-mini)")
    print("-" * 80)

    llm_config = {
        "model": "gpt-4o-mini",
        "api_key": os.getenv("OPENAI_API_KEY"),
        "base_url": "https://api.openai.com/v1",
        "temperature": 0.7,
        "top_p": 0.9,
    }

    executor = AFlowExecutor(llm_config=llm_config)

    exec_result = await executor.execute_workflow(workflow_spec, test_problem)

    print(f"✓ Workflow executed:")
    print(f"  Success: {exec_result['success']}")
    print(f"  Result: {exec_result['result'][:200]}...")
    print(f"  Cost: ${exec_result['cost']:.4f}")
    print(f"  Time: {exec_result['execution_time']:.2f}s")
    print()

    print("-" * 80)
    print("Step 3: Evaluate using tag-specific evaluator")
    print("-" * 80)

    evaluator_factory = EvaluatorFactory(llm_config=llm_config)

    eval_result = evaluator_factory.evaluate(
        tag=test_tag,
        response=exec_result['result'],
        ground_truth=test_ground_truth,
        problem=test_problem
    )

    print(f"✓ Evaluation result:")
    print(f"  Correct: {eval_result.get('correct', False)}")
    print(f"  Score: {eval_result.get('score', 0.0):.3f}")
    print()

    print("-" * 80)
    print("Step 4: Compute reward")
    print("-" * 80)

    # Reward formula from OnlineWorkflowRewardWorker
    alpha = 10.0  # accuracy weight
    beta = 1.0    # validity weight
    gamma = 0.1   # complexity penalty

    accuracy = eval_result.get('score', 0.0)
    validity = 1.0 if exec_result['success'] else 0.0
    complexity = 0.1 * len(workflow_spec['operators']) + 0.05 * len(workflow_spec['edges'])

    reward = alpha * accuracy + beta * validity - gamma * complexity

    print(f"✓ Reward computed:")
    print(f"  Accuracy: {accuracy:.3f} × {alpha} = {alpha * accuracy:.3f}")
    print(f"  Validity: {validity:.3f} × {beta} = {beta * validity:.3f}")
    print(f"  Complexity: {complexity:.3f} × {gamma} = -{gamma * complexity:.3f}")
    print(f"  Final Reward: {reward:.3f}")
    print()

    print("="*80)
    print("✅ Demo Complete!")
    print("="*80)
    print()
    print("This is exactly what happens during GRPO training:")
    print("1. Qwen3-8B generates workflow spec")
    print("2. AFlow executes it with gpt-4o-mini")
    print("3. Tag-specific evaluator checks correctness")
    print("4. Reward is computed and used to update Qwen3-8B")
    print()
    print("During real training:")
    print(f"  • 10 steps × 4 batch × 2 sequences = 80 workflows")
    print(f"  • Estimated cost: ~$4")
    print(f"  • Multi-domain: 6 evaluators automatically selected by tag")
    print()

# Run demo
asyncio.run(run_demo())
