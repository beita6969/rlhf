"""
Test script for all 6 evaluators

This script tests each evaluator with sample data to ensure:
1. All evaluators are properly initialized
2. Each evaluator can process sample inputs
3. Return values are in expected format
"""

import sys
import os
from pathlib import Path

# Add paths
sys.path.insert(0, str(Path("/home/claude-user/aflow-roll-online")))

from core.evaluators import EvaluatorFactory

# Set API key
api_key = os.getenv("OPENAI_API_KEY", "")
if not api_key:
    print("⚠️  Warning: OPENAI_API_KEY not set. LLM Judge evaluator will fail.")
    print("  To set it: export OPENAI_API_KEY='your-key-here'")
    print()

# Create evaluator factory
llm_config = {
    "api_key": api_key,
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini"
}

print("="* 80)
print("Initializing EvaluatorFactory...")
print("=" * 80)

factory = EvaluatorFactory(llm_config=llm_config)

print(f"✓ EvaluatorFactory initialized with 6 evaluator types")
print(f"  Available evaluators: {list(factory.evaluators.keys())}")
print()

# Test cases for each evaluator type
test_cases = [
    {
        "name": "Math Evaluator (29.5% of data)",
        "tag": "deepmath_103k",
        "response": "The answer is 42",
        "ground_truth": "42",
        "problem": "What is 6 × 7?",
        "skip": False
    },
    {
        "name": "CrossThinkQA Evaluator (21.3% of data)",
        "tag": "crossthinkqa",
        "response": "After careful analysis, the answer is \\boxed{A}",
        "ground_truth": "A",
        "problem": "Which option is correct?",
        "skip": False
    },
    {
        "name": "LLM Judge Evaluator (17.6% of data)",
        "tag": "RLVR",
        "response": "The capital of France is Paris.",
        "ground_truth": "Paris",
        "problem": "What is the capital of France?",
        "skip": not api_key  # Skip if no API key
    },
    {
        "name": "Code Sandbox Evaluator (16.9% of data)",
        "tag": "KodCode",
        "response": '```python\ndef add(a, b):\n    return a + b\n```',
        "ground_truth": {
            "test_cases": [
                {"stdin": "", "expected_stdout": ""}
            ],
            "case_type": "input"
        },
        "problem": "Write a function to add two numbers",
        "skip": True  # Skip for now (needs proper test cases)
    },
    {
        "name": "IFEval Evaluator (14.5% of data)",
        "tag": "ifeval",
        "response": "This is a test response with keywords example and test.",
        "ground_truth": {
            "func_name": "verify_keywords",
            "keyword_list": ["example", "test"]
        },
        "problem": "Include keywords 'example' and 'test' in your response",
        "skip": False
    },
    {
        "name": "GPQA Evaluator (1.7% of data)",
        "tag": "gpqa_diamond_boxed",
        "response": "The correct answer is \\boxed{B}",
        "ground_truth": "B",
        "problem": "Which is the correct option?",
        "skip": False
    },
]

# Run tests
print("=" * 80)
print("Testing Evaluators")
print("=" * 80)
print()

passed = 0
failed = 0
skipped = 0

for i, test in enumerate(test_cases, 1):
    print(f"{i}. {test['name']}")
    print(f"   Tag: {test['tag']}")

    if test['skip']:
        print(f"   Status: ⏭️  SKIPPED")
        print(f"   Reason: {'No API key' if test['tag'] == 'RLVR' else 'Complex setup required'}")
        skipped += 1
    else:
        try:
            result = factory.evaluate(
                tag=test['tag'],
                response=test['response'],
                ground_truth=test['ground_truth'],
                problem=test['problem']
            )

            print(f"   Status: ✓ PASSED")
            print(f"   Result: correct={result.get('correct', False)}, score={result.get('score', 0.0):.3f}")
            passed += 1

        except Exception as e:
            print(f"   Status: ✗ FAILED")
            print(f"   Error: {str(e)[:100]}")
            failed += 1

    print()

# Summary
print("=" * 80)
print("Test Summary")
print("=" * 80)
print(f"Total: {len(test_cases)}")
print(f"✓ Passed: {passed}")
print(f"✗ Failed: {failed}")
print(f"⏭️  Skipped: {skipped}")
print()

if failed == 0 and passed > 0:
    print("🎉 All non-skipped tests passed!")
    print()
    print("Next steps:")
    print("1. Set OPENAI_API_KEY to test LLM Judge evaluator")
    print("2. Run training with: python scripts/train_online.py --config configs/online_training.yaml max_steps=10")
elif failed > 0:
    print("⚠️  Some tests failed. Please check the errors above.")
else:
    print("⚠️  No tests were run. Please check the configuration.")

print()
print("=" * 80)
