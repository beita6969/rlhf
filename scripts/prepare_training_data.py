"""
准备在线强化学习训练数据

从ROLL的原始数据集中提取问题，创建训练数据。
与new仓库不同：不使用预计算的workflow，而是让Qwen3-8B实时生成workflow。
"""

import json
import random
from pathlib import Path
from typing import List, Dict
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Data paths
ROLL_DATA_DIR = Path("/home/claude-user/ROLL/data")
OUTPUT_DIR = Path("/home/claude-user/aflow-roll-online/data")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Workflow generation prompt template
WORKFLOW_GENERATION_PROMPT = """You are an expert in designing reasoning workflows to solve complex problems.

Given a problem, design a workflow using available operators to solve it.

Available Operators:
1. Custom(input, instruction) - Custom operation with any instruction
2. AnswerGenerate(input) - Generate step-by-step answer
3. CustomCodeGenerate(input, instruction) - Generate code with custom instruction
4. ScEnsemble(responses, num_samples) - Self-consistency ensemble
5. Programmer(problem) - Generate code solution
6. Test(code, test_cases) - Test code with test cases
7. Format(input) - Format the output
8. Review(input) - Review and critique a solution
9. Revise(input, review) - Revise based on review
10. MdEnsemble(responses) - Markdown-based ensemble

Design a workflow to solve this problem. Output in the following format:

<operators>
operator1, operator2, operator3
</operators>

<edges>
(source_idx, target_idx), (source_idx, target_idx)
</edges>

<prompts>
operator_name_idx: "instruction for this operator"
</prompts>

Problem:
{problem}

Now, design your workflow:"""


def load_roll_dataset(file_path: Path, max_samples: int = None) -> List[Dict]:
    """Load dataset from ROLL JSONL file."""
    samples = []

    if not file_path.exists():
        logger.warning(f"File not found: {file_path}")
        return samples

    with open(file_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if max_samples and i >= max_samples:
                break

            try:
                data = json.loads(line.strip())
                # Extract key fields
                sample = {
                    "problem": data.get("prompt", ""),
                    "ground_truth": data.get("ground_truth", ""),
                    "domain": data.get("domain", ""),
                    "tag": data.get("tag", ""),
                    "id": data.get("id", str(i)),
                    "difficulty": data.get("difficulty", 0.0),
                }

                # Skip if no problem or ground truth
                if not sample["problem"] or not sample["ground_truth"]:
                    continue

                samples.append(sample)

            except json.JSONDecodeError as e:
                logger.error(f"Error parsing line {i} in {file_path}: {e}")
                continue

    logger.info(f"Loaded {len(samples)} samples from {file_path.name}")
    return samples


def create_training_message(sample: Dict) -> Dict:
    """
    Create training message in ROLL format for online learning.

    Different from new repo (static):
    - new repo: has pre-generated workflow in assistant response
    - ours: only has the user prompt, model generates workflow on-the-fly
    """
    # Format the prompt with workflow generation instructions
    user_content = WORKFLOW_GENERATION_PROMPT.format(problem=sample["problem"])

    # Create messages in ROLL format
    messages = [{"role": "user", "content": user_content}]

    # For training, we need a minimal assistant response as template
    # But the actual workflow will be generated during training
    assistant_content = """<operators>
AnswerGenerate
</operators>

<edges>
</edges>

<prompts>
AnswerGenerate_0: "Solve this problem step by step."
</prompts>"""

    messages.append({"role": "assistant", "content": assistant_content})

    return {
        "messages": json.dumps(messages, ensure_ascii=False),
        "ground_truth": sample["ground_truth"],
        "domain": sample["domain"],
        "tag": sample["tag"],
        "id": sample["id"],
        "difficulty": sample.get("difficulty", 0.0),
    }


def prepare_dataset():
    """
    Prepare mixed dataset (70% ROLL + 30% AFlow).

    Based on the analysis:
    - ROLL: 34K samples, better format
    - AFlow: 180K samples, more QA data

    Strategy: Use ROLL data directly (already in good format)
    """

    all_samples = []

    # 1. Math data (ROLL)
    logger.info("=" * 60)
    logger.info("Loading Math datasets from ROLL")
    logger.info("=" * 60)

    math_files = [
        ("math_benchmarks.jsonl", None),  # All samples
        ("math_benchmarks_0710.jsonl", None),
        ("math_deepmath_deal.jsonl", 2000),  # Limit large dataset
    ]

    math_samples = []
    for filename, max_samples in math_files:
        samples = load_roll_dataset(ROLL_DATA_DIR / filename, max_samples)
        math_samples.extend(samples)

    logger.info(f"Total math samples: {len(math_samples)}")

    # 2. Code data (ROLL)
    logger.info("=" * 60)
    logger.info("Loading Code datasets from ROLL")
    logger.info("=" * 60)

    code_samples = load_roll_dataset(ROLL_DATA_DIR / "code_KodCode_data.jsonl")
    logger.info(f"Total code samples: {len(code_samples)}")

    # 3. QA and reasoning data (ROLL)
    logger.info("=" * 60)
    logger.info("Loading QA/Reasoning datasets from ROLL")
    logger.info("=" * 60)

    qa_files = [
        ("general_CrossThink-QA_deal.jsonl", 2500),  # Sample from large dataset
        ("general_ifeval_train_deal.jsonl", 1700),  # Sample from large dataset
        ("llm_judge_Multi-subject-RLVR_deal_new.jsonl", None),  # All
        ("gpqa_diamond_boxed.jsonl", None),  # All
    ]

    qa_samples = []
    for filename, max_samples in qa_files:
        samples = load_roll_dataset(ROLL_DATA_DIR / filename, max_samples)
        qa_samples.extend(samples)

    logger.info(f"Total QA/reasoning samples: {len(qa_samples)}")

    # Combine all samples
    all_samples = math_samples + code_samples + qa_samples
    logger.info("=" * 60)
    logger.info(f"Total samples before shuffling: {len(all_samples)}")
    logger.info("=" * 60)

    # Shuffle
    random.seed(42)
    random.shuffle(all_samples)

    # Convert to training format
    logger.info("Converting to training format...")
    training_data = [create_training_message(sample) for sample in all_samples]

    # Split train/val (90/10)
    split_idx = int(len(training_data) * 0.9)
    train_data = training_data[:split_idx]
    val_data = training_data[split_idx:]

    # Save to JSONL
    train_file = OUTPUT_DIR / "train_data.jsonl"
    val_file = OUTPUT_DIR / "val_data.jsonl"

    with open(train_file, "w", encoding="utf-8") as f:
        for item in train_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    with open(val_file, "w", encoding="utf-8") as f:
        for item in val_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    logger.info("=" * 60)
    logger.info("Data preparation complete!")
    logger.info("=" * 60)
    logger.info(f"Train samples: {len(train_data)} -> {train_file}")
    logger.info(f"Val samples: {len(val_data)} -> {val_file}")
    logger.info("=" * 60)

    # Print statistics
    logger.info("\nDataset statistics:")
    logger.info(f"  Math: {len(math_samples)} samples")
    logger.info(f"  Code: {len(code_samples)} samples")
    logger.info(f"  QA/Reasoning: {len(qa_samples)} samples")
    logger.info(f"  Total: {len(all_samples)} samples")

    # Print domain distribution
    domain_counts = {}
    for sample in all_samples:
        domain = sample["domain"]
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

    logger.info("\nDomain distribution:")
    for domain, count in sorted(domain_counts.items(), key=lambda x: -x[1]):
        percentage = count / len(all_samples) * 100
        logger.info(f"  {domain}: {count} ({percentage:.1f}%)")

    # Print sample example
    logger.info("\n" + "=" * 60)
    logger.info("Example training sample:")
    logger.info("=" * 60)
    example = train_data[0]
    logger.info(f"Messages: {example['messages'][:200]}...")
    logger.info(f"Ground truth: {example['ground_truth']}")
    logger.info(f"Domain: {example['domain']}")
    logger.info(f"Tag: {example['tag']}")
    logger.info("=" * 60)

    return train_file, val_file


if __name__ == "__main__":
    prepare_dataset()
