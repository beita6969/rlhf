# 数据集分析报告

## 概览

训练数据集总计 **10,558 samples**，来自ROLL的8个不同数据源，覆盖6种不同的评估类型。

## 数据集组成

### 按Tag分布

| Tag | 样本数 | 占比 | 评估类型 | Reward Worker |
|-----|--------|------|----------|---------------|
| crossthinkqa | 2,251 | 21.3% | 多选题(boxed格式) | CrossThinkQARuleRewardWorker |
| RLVR | 1,858 | 17.6% | LLM评判 | LLMJudgeRewardWorker |
| deepmath_103k | 1,808 | 17.1% | 数学验证 | MathRuleRewardWorker |
| KodCode | 1,780 | 16.9% | 代码沙箱 | CodeSandboxRewardWorker |
| ifeval | 1,533 | 14.5% | 指令遵循 | GeneralRuleRewardWorker |
| MATH-500 | 910 | 8.6% | 数学验证 | MathRuleRewardWorker |
| gpqa_diamond_boxed | 180 | 1.7% | 多选题(boxed格式) | MultipleChoiceBoxedRuleRewardWorker |
| OlympiadBench | 145 | 1.4% | 数学验证 | MathRuleRewardWorker |
| aime2024 | 55 | 0.5% | 数学验证 | MathRuleRewardWorker |
| aime2025 | 38 | 0.4% | 数学验证 | MathRuleRewardWorker |

### 按Domain分布

| Domain | 样本数 | 占比 |
|--------|--------|------|
| (empty) | 9,410 | 89.1% |
| math_rule | 1,148 | 10.9% |

**注意**：Domain字段在ROLL配置中用于数据采样权重（`domain_interleave_probs`），实际评估类型由Tag字段决定。

## 评估函数详解

### 1. **MathRuleRewardWorker** (29.5% of data)

**适用Tag**：deepmath_103k, MATH-500, OlympiadBench, aime2024, aime2025

**评估函数**：`hf_verify_math_sample()`

**核心依赖**：
```python
from math_verify import parse, verify
```

**评估流程**：
1. 提取 `</think>` 后的内容
2. 使用 `parse()` 从response中提取数学答案
3. 解析ground truth
4. 使用 `verify()` 比较两个答案是否数学等价

**返回值**：
- `verify_answer`: 0 或 1 (答案正确性)
- `repetition_penalty_rewards`: 重复惩罚
- `format_rewards`: 格式奖励
- `long_block_penalty_rewards`: 长块惩罚
- `response_length_rewards`: 长度奖励

**关键参数**：
- `fallback_mode="no_fallback"`: 解析失败返回空列表
- `timeout=5`: 超时保护

### 2. **CodeSandboxRewardWorker** (16.9% of data)

**适用Tag**：KodCode

**评估函数**：`cal_local_test()` 或 `cal_http_sandbox()`

**测试类型**：
- `input/output`: 标准I/O测试
- `assert`: Assert语句测试
- `pytest`: Pytest风格测试
- `check_based`: 函数检查测试
- `text`: 文本验证测试

**评估流程**：
1. 从response中提取代码块
2. 根据case_type格式化测试用例
3. 执行沙箱测试（本地或HTTP）
4. 计算pass_test_ratio

**返回值**：
- `pass_test_ratio`: 0.0-1.0 (通过率)
- `validation`: 0 或 1 (是否成功执行)
- `error_info`: 错误类型列表

**关键依赖**：
```python
from roll.utils.local_code.evaluator import codegen_check_correctness
from roll.utils.local_code.extract_utils import extract_code_generation
```

### 3. **CrossThinkQARuleRewardWorker** (21.3% of data)

**适用Tag**：crossthinkqa

**评估函数**：`crossthinkqa_reward_fn()`

**评估流程**：
1. 查找 `\boxed{}` 中的答案
2. 如果没有boxed，查找"answer is"后的内容
3. 提取第一个大写字母与ground truth比较

**奖励类型**（可配置）：

| 情况 | Loose | Soft | Strict |
|------|-------|------|--------|
| 正确 + 格式正确 | 1.0 | 1.0 | 1.0 |
| 正确 + 无格式 | 1.0 | 0.5 | -1.0 |
| 错误 + 格式正确 | -1.0 | -0.5 | -1.0 |
| 错误 + 无格式 | -1.0 | -1.0 | -1.0 |

**额外奖励**：
- `repetition_penalty_reward` (ngram=3, max_penalty=-0.5)
- `response_length_reward` (min_len=100, max_len=400)

### 4. **GeneralRuleRewardWorker (IFEval)** (14.5% of data)

**适用Tag**：ifeval

**评估函数**：26种指令遵循验证函数

**验证类型**：
1. 关键词约束 (`verify_keywords`)
2. 禁止词约束 (`validate_forbidden_words`)
3. 字母频率 (`verify_letter_frequency`)
4. 语言约束 (`validate_response_language`)
5. 段落数量 (`verify_paragraph_count`)
6. 单词数量 (`validate_word_constraint`)
7. 句子数量 (`verify_sentence_constraint`)
8. JSON格式 (`validate_json_format`)
9. 大小写约束 (`validate_uppercase`, `validate_lowercase`)
10. 格式约束（引号、附言、标题等）
... 共26种

**数据格式**：
```json
{
  "ground_truth": {
    "func_name": "verify_keywords",
    "keyword_list": ["example", "test"]
  }
}
```

**返回值**：0 或 1

### 5. **LLMJudgeRewardWorker** (17.6% of data)

**适用Tag**：RLVR

**评估方式**：使用大模型作为评判

**两种模式**：
1. **API模式**：调用外部API（OpenAI格式）
2. **Inference模式**：本地模型推理

**评分提取**：
- V1: 从"Score: X"提取0-10分，归一化到0-1
- V2: 提取"yes"(1分)或"no"(0分)

**配置参数**：
```yaml
judge_model_type: "api"  # 或 "inference"
judge_model_name: "gpt-4"
judge_api_url: "https://api.openai.com/v1"
judge_api_key: "${OPENAI_API_KEY}"
judge_prompt: "prompt_name"  # 从prompt_maps中选择
```

### 6. **MultipleChoiceBoxedRuleRewardWorker** (1.7% of data)

**适用Tag**：gpqa_diamond_boxed

**评估函数**：`multiple_choice_boxed_reward_fn()`

**评估流程**：
1. 查找 `\boxed{X}` 格式
2. 提取第一个大写字母
3. 与ground truth比较

**返回值**：
- 正确 + 格式正确: 1.0
- 其他: 0.0

## 当前实现的问题

### ❌ 问题：OnlineWorkflowRewardWorker只支持单一评估类型

当前的 `OnlineWorkflowRewardWorker` (line 235 in online_training.yaml):
```yaml
rewards:
  workflow_online:
    worker_cls: "core.online_workflow_reward_worker.OnlineWorkflowRewardWorker"
    domain: "math_rule"  # 只配置了math_rule
    eval_num_samples: 3
```

**局限性**：
- 只实现了 `_evaluate_math()` 函数
- 无法处理code、crossthinkqa、ifeval、llm_judge、gpqa等类型
- 会导致16.9% + 21.3% + 14.5% + 17.6% + 1.7% = **72% 的数据评估失败**！

## 解决方案

### ✅ 方案1：多域OnlineWorkflowRewardWorker（推荐）

在 `OnlineWorkflowRewardWorker` 中根据 `tag` 字段动态选择评估函数：

```python
class OnlineWorkflowRewardWorker(Worker):
    def __init__(self, worker_config: WorkerConfig):
        # ... 初始化所有评估函数
        self.math_evaluator = self._create_math_evaluator()
        self.code_evaluator = self._create_code_evaluator()
        self.crossthinkqa_evaluator = self._create_crossthinkqa_evaluator()
        self.ifeval_evaluator = self._create_ifeval_evaluator()
        self.llm_judge_evaluator = self._create_llm_judge_evaluator()
        self.gpqa_evaluator = self._create_gpqa_evaluator()

    def _select_evaluator(self, tag: str):
        """根据tag选择评估函数"""
        if tag in ['deepmath_103k', 'MATH-500', 'OlympiadBench', 'aime2024', 'aime2025']:
            return self.math_evaluator
        elif tag == 'KodCode':
            return self.code_evaluator
        elif tag == 'crossthinkqa':
            return self.crossthinkqa_evaluator
        elif tag == 'ifeval':
            return self.ifeval_evaluator
        elif tag == 'RLVR':
            return self.llm_judge_evaluator
        elif tag == 'gpqa_diamond_boxed':
            return self.gpqa_evaluator
        else:
            self.logger.warning(f"Unknown tag: {tag}, defaulting to math")
            return self.math_evaluator
```

### ✅ 方案2：多个Reward Workers（ROLL标准方式）

配置多个reward workers，让ROLL自动路由：

```yaml
rewards:
  math_online:
    worker_cls: "core.online_workflow_reward_worker.OnlineMathRewardWorker"
    domain: "math_rule"

  code_online:
    worker_cls: "core.online_workflow_reward_worker.OnlineCodeRewardWorker"
    domain: "code_sandbox"

  crossthinkqa_online:
    worker_cls: "core.online_workflow_reward_worker.OnlineCrossThinkQARewardWorker"
    domain: "crossthinkqa"

  # ... 更多workers
```

**优点**：
- 符合ROLL设计模式
- 更好的模块化
- 可以为不同类型设置不同的配置

**缺点**：
- 需要创建多个worker类
- 配置更复杂

## 建议

### 立即行动：

1. **选择方案1（多域Worker）**：更简单，更适合我们的在线学习场景
2. **集成ROLL的评估函数**：直接复用ROLL已有的6种评估函数
3. **更新配置文件**：明确各类数据的评估方式
4. **端到端测试**：使用提供的API key测试所有评估类型

### 评估优先级：

根据数据占比，建议实现顺序：
1. **MathRuleEvaluator** (29.5%) - 已实现
2. **CrossThinkQAEvaluator** (21.3%) - 高优先级
3. **LLMJudgeEvaluator** (17.6%) - 高优先级
4. **CodeSandboxEvaluator** (16.9%) - 高优先级
5. **IFEvalEvaluator** (14.5%) - 中优先级
6. **GPQAEvaluator** (1.7%) - 低优先级

### 成本估算（使用4omini）：

假设训练100 steps，rollout_batch_size=4，num_return_sequences=2：

- **总workflow执行次数**: 100 × 4 × 2 = 800
- **每个workflow评估**: eval_num_samples=3，需要执行3次
- **总执行次数**: 800 × 3 = 2,400次
- **每次成本**: ~$0.01-0.02
- **总成本**: $24-48

**注意**：LLM Judge类型(17.6%)需要额外的LLM调用，成本会更高。

## 数据样本示例

### Math (deepmath_103k)
```json
{
  "messages": "[{\"role\": \"user\", \"content\": \"...workflow prompt...\"}]",
  "ground_truth": "42",
  "domain": "math_rule",
  "tag": "deepmath_103k"
}
```

### Code (KodCode)
```json
{
  "messages": "...",
  "ground_truth": {
    "test_cases": [...],
    "case_type": "assert"
  },
  "domain": "",
  "tag": "KodCode"
}
```

### CrossThinkQA
```json
{
  "messages": "...",
  "ground_truth": "A",
  "domain": "",
  "tag": "crossthinkqa"
}
```

### IFEval
```json
{
  "messages": "...",
  "ground_truth": {
    "func_name": "verify_keywords",
    "keyword_list": ["example", "test"]
  },
  "domain": "",
  "tag": "ifeval"
}
```

## 总结

我们的数据集是一个**混合多任务数据集**，需要**6种不同的评估方法**。当前实现只支持数学评估(29.5%)，需要扩展到支持所有类型才能正确训练。

建议立即实现**多域OnlineWorkflowRewardWorker**，集成ROLL现有的评估函数，确保所有数据都能得到正确评估。
