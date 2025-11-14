# AFlow+ROLL V2: Online Workflow Learning System

> **Training Qwen3-8B to generate complete Python workflow code using ROLL's GRPO algorithm with real-time execution and evaluation**

## Project Status

**Implementation**: 100% Complete  
**Training Data**: 11,732 samples generated  
**Configuration**: Ready for A100 80G  
**Repository**: https://github.com/beita6969/rlhf

---

## Overview

This project implements a deep integration of **AFlow** (workflow framework) and **ROLL** (reinforcement learning training framework) to train **Qwen3-8B** to automatically generate reasoning workflows as complete Python code.

### Key Innovation

Unlike traditional approaches that generate simple XML DAGs, this system trains Qwen3-8B to generate **complete Python Workflow classes** with:
- Full control flow support (for/while/if-else)
- Design space >10^6 possible workflows  
- Dynamic Python code execution
- True online learning with real execution and evaluation

## What Qwen3-8B Outputs (V2)

Example generated workflow:

```python
<graph>
class Workflow:
    def __init__(self, name, llm_config, dataset):
        self.llm = create_llm_instance(llm_config)
        self.custom = operator.Custom(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        solutions = []
        for i in range(3):  # Control flow support!
            sol = await self.custom(
                input=problem,
                instruction=prompt_custom.THINK_PROMPT
            )
            solutions.append(sol['response'])

        final = await self.sc_ensemble(
            solutions=solutions,
            problem=problem
        )
        return final['response'], self.llm.get_usage_summary()["total_cost"]
</graph>

<prompt>
THINK_PROMPT = """Think carefully step by step."""
</prompt>
```

## System Architecture

```
Problem → Qwen3-8B → Python Workflow Code → Dynamic Execution → Evaluation → Reward → Update
```

### Complete Training Flow

1. **Input**: Concrete problem from multi-domain datasets (math, code, QA)
2. **Generation**: Qwen3-8B generates complete Python Workflow class code
3. **Execution**: Dynamically import and execute workflow using AFlow + gpt-4o-mini
4. **Evaluation**: 6 domain-specific evaluators assess correctness
5. **Reward**: Calculate reward = 10×accuracy + 1×validity - 0.1×complexity
6. **Training**: GRPO updates Qwen3-8B parameters

##Repository Structure

```
aflow-roll-online/
├── core/                          # Core implementation (~2,000 lines)
│   ├── workflow_code_generator.py  # Dynamic Python code parser & executor (350 lines)
│   ├── baseline_workflows.py       # Baseline workflow templates (150 lines)
│   ├── operator_descriptions.py    # AFlow 10 operators descriptions (200 lines)
│   ├── online_workflow_reward_worker_v2.py  # ROLL reward worker (250 lines)
│   └── evaluators.py               # 6 domain-specific evaluators (850 lines)
│
├── data_v2/                       # Training data (11,732 samples)
│   ├── train_data.jsonl (62M)     # 10,558 training samples
│   └── val_data.jsonl (7.1M)      # 1,174 validation samples
│
├── configs/                       # Training configuration
│   └── online_training.yaml       # GRPO training config (A100 80G)
│
├── scripts/                       # Utility scripts
│   ├── prepare_training_data_v2.py  # Generate training data
│   └── train_online.py              # Training launcher
│
├── docs/                          # Comprehensive documentation
│   ├── SESSION_HANDOFF.md         # Complete project context
│   ├── CRITICAL_REANALYSIS.md     # Why V2 vs V1
│   ├── CORRECT_IMPLEMENTATION_PLAN.md  # V2 design
│   ├── NEXT_STEPS_FOR_A100_TRAINING.md # Training guide
│   ├── V2_READY_TO_TRAIN.md       # Training checklist
│   ├── COMPLETE_V2_SUMMARY.md     # Complete summary
│   └── README_FINAL.md            # Chinese summary
│
└── demo_multi_domain_evaluation.py  # Demo script
```

## Quick Start

### Prerequisites

```bash
# Clone dependencies
git clone https://github.com/geekan/AFlow.git
git clone https://github.com/OpenRLHF/OpenRLHF.git ROLL

# Install packages
pip install torch transformers ray deepspeed vllm
pip install dacite hydra-core omegaconf tensordict
```

### Training on A100 80G

```bash
# 1. Set environment
export PYTHONPATH="/path/to/ROLL:/path/to/aflow-roll-online:/path/to/AFlow:$PYTHONPATH"
export OPENAI_API_KEY='your-api-key'

# 2. Start training (10 steps test)
cd /path/to/ROLL
python examples/start_rlvr_pipeline.py --config_name online_training

# 3. Monitor (in another terminal)
tensorboard --logdir /path/to/aflow-roll-online/output/tensorboard
```

### Run Demo

```bash
# Set API key in demo_multi_domain_evaluation.py first
python demo_multi_domain_evaluation.py
```

## Core Components

### 1. WorkflowCodeGenerator (350 lines)

Parses and dynamically executes Qwen3-8B generated Python code.

### 2. AFlow Integration (10 Operators)

- Custom, AnswerGenerate, Programmer, ScEnsemble
- Review, Revise, Format, Test
- MdEnsemble, CustomCodeGenerate

### 3. ROLL Integration (6 Evaluators)

- MathRuleEvaluator (29.5% of data)
- CrossThinkQAEvaluator (21.3%)
- LLMJudgeEvaluator (17.6%)
- CodeSandboxEvaluator (16.9%)
- IFEvalEvaluator (14.5%)
- GPQAEvaluator (1.7%)

### 4. OnlineWorkflowRewardWorker

ROLL-compatible reward worker with formula:
```
reward = 10 × accuracy + 1 × validity - 0.1 × complexity
```

## Training Data

**11,732 samples** across multiple domains:

| Domain | Samples | Percentage |
|--------|---------|------------|
| Math | 3,275 | 31% |
| Code | 2,001 | 19% |
| QA/Reasoning | 5,282 | 50% |

## Configuration

Key parameters in `configs/online_training.yaml`:

```yaml
pretrain: Qwen/Qwen3-8B-Instruct
lora_rank: 32
response_length: 3072  # Support complete Python code!
max_steps: 10  # Quick test
adv_estimator: "grpo"
```

## Training Cost Estimates

| Scale | API | GPU | Total | Time |
|-------|-----|-----|-------|------|
| 10 steps | ~$4 | ~$1 | ~$5 | 15-20 min |
| 100 steps | ~$40 | ~$10 | ~$50 | 2-3 hours |
| 1000 steps | ~$400 | ~$100 | ~$500 | ~1 day |

## V1 vs V2 Comparison

| Dimension | V1 (Wrong) | V2 (Correct) |
|-----------|------------|--------------|
| Qwen Output | XML DAG | Python Workflow class |
| Design Space | ~10³ | >10⁶ |
| Control Flow | None | for/while/if-else |
| Response | 512 tokens | 3072 tokens |
| AFlow | Partial | Complete (10 operators) |
| Execution | Custom | Dynamic Python import |

## Documentation

**Quick Start:**
1. `NEXT_STEPS_FOR_A100_TRAINING.md` - Training on A100
2. `V2_READY_TO_TRAIN.md` - Training checklist
3. `COMPLETE_V2_SUMMARY.md` - Complete summary

**Deep Dive:**
4. `SESSION_HANDOFF.md` - Complete project context
5. `CRITICAL_REANALYSIS.md` - Why V2 design
6. `CORRECT_IMPLEMENTATION_PLAN.md` - Implementation plan

## Known Issues

### Single GPU Limitation

ROLL framework has a platform detection issue preventing single GPU training. Workarounds:
1. Use multi-GPU environment (2+ GPUs)
2. Apply platform detection fix to ROLL source
3. Use smaller model

See `NEXT_STEPS_FOR_A100_TRAINING.md` for details.

## Dependencies

- **AFlow**: https://github.com/geekan/AFlow
- **ROLL (OpenRLHF)**: https://github.com/OpenRLHF/OpenRLHF
- **Qwen**: https://github.com/QwenLM/Qwen

## License

This project integrates multiple open-source projects. Please refer to their respective licenses.

## Acknowledgments

Based on:
- AFlow's workflow framework and operators
- ROLL's GRPO training algorithm and evaluators
- Qwen3-8B language model

---

**100% Complete Implementation** - Ready for deployment on A100 80G GPU
