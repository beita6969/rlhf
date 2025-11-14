#!/bin/bash
# AFlow-ROLL Online Training Startup Script
#
# This script starts multi-domain online reinforcement learning training
# with automatic evaluation routing based on data tags.

set -e  # Exit on error

echo "================================================================================"
echo "🚀 AFlow-ROLL Online Training with Multi-Domain Evaluation"
echo "================================================================================"
echo ""

# Check API key
if [ -z "$OPENAI_API_KEY" ]; then
    echo "❌ ERROR: OPENAI_API_KEY not set"
    echo ""
    echo "Please set your OpenAI API key:"
    echo "  export OPENAI_API_KEY='your-api-key-here'"
    echo ""
    exit 1
fi

echo "✓ API key configured"
echo ""

# Check dependencies
echo "Checking dependencies..."

if ! python3 -c "import torch" 2>/dev/null; then
    echo "❌ PyTorch not installed"
    exit 1
fi
echo "  ✓ PyTorch"

if ! python3 -c "import openai" 2>/dev/null; then
    echo "❌ OpenAI package not installed"
    echo "  Install: pip install openai"
    exit 1
fi
echo "  ✓ OpenAI"

if ! python3 -c "import tree_sitter" 2>/dev/null; then
    echo "❌ tree-sitter not installed"
    echo "  Install: pip install tree-sitter"
    exit 1
fi
echo "  ✓ tree-sitter"

if ! python3 -c "import math_verify" 2>/dev/null; then
    echo "⚠️  math_verify not installed (optional, for 29.5% of data)"
    echo "  Install: pip install git+https://github.com/ZubinGou/math-evaluation-harness.git"
else
    echo "  ✓ math_verify"
fi

echo ""

# Get training steps from command line argument or use default
STEPS=${1:-10}

echo "Training Configuration:"
echo "  • Steps: $STEPS"
echo "  • Batch size: 4"
echo "  • Sequences per batch: 2"
echo "  • Model: Qwen3-8B-Instruct"
echo "  • Execution engine: AFlow with 4omini"
echo "  • Evaluation types: 6 (auto-selected by data tag)"
echo ""

# Estimate cost
WORKFLOWS=$((STEPS * 4 * 2))
EXECUTIONS=$((WORKFLOWS * 3))
WORKFLOW_COST=$(python3 -c "print(f'${EXECUTIONS} × \$0.015 = \${EXECUTIONS * 0.015:.2f}')")
LLM_JUDGE_COUNT=$((EXECUTIONS * 176 / 1000))  # 17.6% of data
LLM_JUDGE_COST=$(python3 -c "print(f'${LLM_JUDGE_COUNT} × \$0.01 = \${LLM_JUDGE_COUNT * 0.01:.2f}')")
TOTAL_COST=$(python3 -c "print(f'\${(EXECUTIONS * 0.015 + LLM_JUDGE_COUNT * 0.01):.2f}')")

echo "Estimated Cost:"
echo "  • Workflow execution: $WORKFLOW_COST"
echo "  • LLM Judge evaluation: $LLM_JUDGE_COST"
echo "  • Total: ~$TOTAL_COST"
echo ""

# Confirm
read -p "Start training? (y/n) " -n 1 -r
echo ""

if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Training cancelled."
    exit 0
fi

echo ""
echo "================================================================================"
echo "Starting Training..."
echo "================================================================================"
echo ""

# Start training
cd /home/claude-user/aflow-roll-online

python scripts/train_online.py \
    --config configs/online_training.yaml \
    max_steps=$STEPS

echo ""
echo "================================================================================"
echo "Training Complete!"
echo "================================================================================"
echo ""
echo "Monitor training with:"
echo "  tensorboard --logdir output/tensorboard/qwen3-8b-aflow-online-grpo"
echo ""
echo "Check logs at:"
echo "  output/logs/"
echo ""
