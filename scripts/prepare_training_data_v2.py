"""
准备AFlow+ROLL在线强化学习训练数据 V2 (CORRECT VERSION)

关键区别：
- V1（错误）: 简单的XML DAG提示
- V2（正确）: 包含完整Python Workflow代码的提示

输出格式（基于new仓库和AFlow）：
- messages: 包含baseline workflow代码 + operator descriptions + problem
- Qwen3-8B需要输出：<graph>完整Python代码</graph><prompt>Python prompts</prompt>
"""

import sys
import json
import random
from pathlib import Path
from typing import List, Dict

# Add paths
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.baseline_workflows import get_baseline_workflow, get_dataset_name
from core.operator_descriptions import get_operator_description

# Data paths
ROLL_DATA_DIR = Path("/home/claude-user/ROLL/data")
OUTPUT_DIR = Path("/home/claude-user/aflow-roll-online/data_v2")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_roll_dataset(file_path: Path, max_samples: int = None) -> List[Dict]:
    """Load dataset from ROLL JSONL file."""
    samples = []

    if not file_path.exists():
        print(f"⚠️  File not found: {file_path}")
        return samples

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
                    "difficulty": data.get("difficulty", 0.0),
                }

                if not sample["problem"] or not sample["ground_truth"]:
                    continue

                samples.append(sample)

            except json.JSONDecodeError as e:
                print(f"Error parsing line {i} in {file_path}: {e}")
                continue

    print(f"Loaded {len(samples)} samples from {file_path.name}")
    return samples


def create_workflow_generation_prompt(sample: Dict) -> Dict:
    """
    创建训练样本（正确版本）

    关键：包含完整的Python Workflow baseline代码，而非简单的XML

    格式参考：
    - AFlow的WORKFLOW_OPTIMIZE_PROMPT
    - new仓库的training data
    """
    tag = sample["tag"]
    problem = sample["problem"]

    # 获取baseline workflow（完整Python代码）
    baseline_workflow = get_baseline_workflow(tag)

    # 获取operator descriptions
    operator_desc = get_operator_description(tag)

    # 获取dataset name
    dataset_name = get_dataset_name(tag)

    # System prompt（参考AFlow的WORKFLOW_OPTIMIZE_PROMPT）
    system_content = f"""You are an expert in building reasoning workflows to solve {dataset_name} problems.

Your task is to generate a Python Workflow class that solves the given problem effectively.

Key requirements:
1. The Workflow class must have __init__ and async __call__ methods
2. You can use any available operators (Custom, Programmer, ScEnsemble, etc.)
3. You can use Python control flow: for loops, while loops, if-else conditions
4. You can define custom prompts in the <prompt> section
5. The workflow complexity should not exceed 10 operator calls
6. Output format:
   <graph>
   Complete Python Workflow class code here
   </graph>

   <prompt>
   # Python prompt definitions (if needed)
   XXX_PROMPT = \"\"\"your prompt here\"\"\"
   </prompt>

Guidelines:
- For simple problems, a simple workflow is sufficient
- For complex problems, consider using loops, ensemble methods, review-revise cycles
- Custom prompts should be defined as Python variables (not placeholders)
- The workflow should return (result, cost) where cost is from self.llm.get_usage_summary()["total_cost"]
"""

    # User prompt（包含baseline + operators + problem）
    user_content = f"""Here is a baseline workflow:

<graph>
{baseline_workflow}
</graph>

<prompt>
# (no custom prompts in baseline)
</prompt>

{operator_desc}

Now, generate a workflow to solve this problem:

**Problem**: {problem}

Generate an improved workflow. You can:
- Keep the baseline simple structure
- Add loops to generate multiple solutions
- Add ensemble operators for better accuracy
- Add review-revise cycles for quality improvement
- Define custom prompts for better instructions

Output your workflow in the format:
<graph>
Complete Python Workflow class code
</graph>

<prompt>
Python prompt definitions (if any)
</prompt>
"""

    # 创建messages（ROLL格式）
    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content}
    ]

    # 返回ROLL训练数据格式
    return {
        "messages": json.dumps(messages, ensure_ascii=False),
        "ground_truth": sample["ground_truth"],
        "domain": sample["domain"],
        "tag": sample["tag"],
        "id": sample["id"],
        "difficulty": sample.get("difficulty", 0.0),
        "problem_text": problem,  # 保存原始problem文本
    }


def prepare_dataset():
    """
    准备混合数据集（从ROLL）

    数据来源：
    - Math: math_benchmarks, math_deepmath, etc.
    - Code: code_KodCode
    - QA: crossthinkqa, ifeval, etc.

    总计：10,558个样本
    """

    all_samples = []

    print("="*80)
    print("加载ROLL数据集")
    print("="*80)

    # 1. Math data
    print("\n加载Math数据...")
    math_files = [
        ("math_benchmarks.jsonl", None),
        ("math_benchmarks_0710.jsonl", None),
        ("math_deepmath_deal.jsonl", 2000),
    ]

    math_samples = []
    for filename, max_samples in math_files:
        samples = load_roll_dataset(ROLL_DATA_DIR / filename, max_samples)
        math_samples.extend(samples)

    print(f"Math总数: {len(math_samples)}")

    # 2. Code data
    print("\n加载Code数据...")
    code_samples = load_roll_dataset(ROLL_DATA_DIR / "code_KodCode_data.jsonl")
    print(f"Code总数: {len(code_samples)}")

    # 3. QA/Reasoning data
    print("\n加载QA/Reasoning数据...")
    qa_files = [
        ("general_CrossThink-QA_deal.jsonl", 2500),
        ("general_ifeval_train_deal.jsonl", 1700),
        ("llm_judge_Multi-subject-RLVR_deal_new.jsonl", None),
        ("gpqa_diamond_boxed.jsonl", None),
    ]

    qa_samples = []
    for filename, max_samples in qa_files:
        samples = load_roll_dataset(ROLL_DATA_DIR / filename, max_samples)
        qa_samples.extend(samples)

    print(f"QA/Reasoning总数: {len(qa_samples)}")

    # 合并所有样本
    all_samples = math_samples + code_samples + qa_samples
    print(f"\n总样本数: {len(all_samples)}")

    # Shuffle
    random.seed(42)
    random.shuffle(all_samples)

    # 转换为训练格式（V2正确格式）
    print("\n="*80)
    print("转换为训练格式（V2 - 包含完整Python Workflow代码）")
    print("="*80)

    training_data = []
    for i, sample in enumerate(all_samples):
        if i % 1000 == 0:
            print(f"处理中... {i}/{len(all_samples)}")

        train_sample = create_workflow_generation_prompt(sample)
        training_data.append(train_sample)

    # Split train/val (90/10)
    split_idx = int(len(training_data) * 0.9)
    train_data = training_data[:split_idx]
    val_data = training_data[split_idx:]

    # Save to JSONL
    train_file = OUTPUT_DIR / "train_data.jsonl"
    val_file = OUTPUT_DIR / "val_data.jsonl"

    print(f"\n保存数据...")
    with open(train_file, "w", encoding="utf-8") as f:
        for item in train_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    with open(val_file, "w", encoding="utf-8") as f:
        for item in val_data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    print("\n="*80)
    print("数据准备完成！")
    print("="*80)
    print(f"训练集: {len(train_data)} -> {train_file}")
    print(f"验证集: {len(val_data)} -> {val_file}")

    # 打印示例
    print("\n="*80)
    print("训练样本示例:")
    print("="*80)

    example = train_data[0]
    messages = json.loads(example['messages'])

    print(f"\nTag: {example['tag']}")
    print(f"Problem: {example['problem_text'][:100]}...")
    print(f"Ground truth: {example['ground_truth']}")
    print(f"\nSystem prompt length: {len(messages[0]['content'])} chars")
    print(f"User prompt length: {len(messages[1]['content'])} chars")
    print(f"\nUser prompt包含:")
    print(f"  - Baseline workflow: {'<graph>' in messages[1]['content']}")
    print(f"  - Operator descriptions: {'Available operators' in messages[1]['content']}")
    print(f"  - Problem: {'Problem' in messages[1]['content']}")

    # 打印数据集统计
    print("\n="*80)
    print("数据集统计:")
    print("="*80)

    tag_counts = {}
    for sample in all_samples:
        tag = sample["tag"]
        tag_counts[tag] = tag_counts.get(tag, 0) + 1

    for tag, count in sorted(tag_counts.items(), key=lambda x: -x[1]):
        percentage = count / len(all_samples) * 100
        print(f"  {tag}: {count} ({percentage:.1f}%)")

    print("\n=" * 80)

    return train_file, val_file


if __name__ == "__main__":
    prepare_dataset()
