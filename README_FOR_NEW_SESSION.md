# 📖 新Session必读 - 快速上手指南

> **这是给新Claude session的完整上下文文档**

---

## 🎯 项目核心目标（一句话）

**用Qwen3-8B替代AFlow的LLM优化器，通过ROLL的GRPO在线强化学习，训练模型生成完整的Python workflow代码来解决问题。**

---

## ⚡ 快速理解（5分钟）

### 三个仓库的作用

1. **AFlow** - Workflow框架
   - 提供10个operators（Custom, Programmer, ScEnsemble等）
   - 提供prompts库
   - Workflow = 完整Python类（支持for/while/if-else）
   - 原本用Claude-3.5-Sonnet优化workflow

2. **ROLL** - RL训练框架
   - GRPO算法
   - 6种reward workers（math, code, crossthinkqa等）
   - 10,558个训练样本
   - 分布式训练（DeepSpeed + Ray）

3. **new** - **仅参考**
   - 离线学习模板
   - 数据格式参考
   - **不用**其离线方式

### 我们要做什么

**用Qwen3-8B替代AFlow的LLM**：
```
AFlow原本: 问题 → Claude-3.5-Sonnet生成workflow → 执行 → 评估 → 迭代优化
我们现在: 问题 → Qwen3-8B生成workflow → 执行（4omini） → 评估（ROLL） → GRPO更新
```

**关键**：
- ✅ Qwen输出**完整Python Workflow类代码**（不是简单XML！）
- ✅ 支持**for/while/if-else**控制流
- ✅ 使用AFlow的**完整operators和prompts**
- ✅ **在线学习**：真实执行评估
- ✅ **4omini**执行workflow
- ✅ **A100 80G**训练

---

## ⚠️ 之前的错误（必须避免）

### ❌ 错误的简化实现

之前让Qwen输出简单XML：
```xml
<operators>AnswerGenerate, Review</operators>
<edges>(0, 1)</edges>
```

**问题**：
- 设计空间太小（~10^3）
- 不支持循环、条件
- 不是真实的AFlow workflow

### ✅ 正确的实现

Qwen应该输出完整Python代码：
```xml
<graph>
class Workflow:
    def __init__(self, name, llm_config, dataset):
        self.custom = operator.Custom(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        solutions = []
        for i in range(3):  # 支持循环！
            sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
            solutions.append(sol['response'])
        final = await self.sc_ensemble(solutions=solutions, problem=problem)
        return final['response'], self.llm.cost_manager.total_cost
</graph>

<prompt>
THINK_PROMPT = """Think step by step."""
</prompt>
```

**设计空间**: >10^6 种可能的workflows

---

## 📋 当前状态（16%完成）

### ✅ 已完成（5/31任务）

**分析和设计**：
1. ✅ 深入分析AFlow、ROLL、new三个仓库
2. ✅ 识别之前实现的关键错误
3. ✅ 设计正确的实现方案
4. ✅ 创建详细的31步TODO list

**核心代码**：
5. ✅ `core/workflow_code_generator.py`（350+ lines）
   - XML解析
   - 动态Python代码执行
   - Import路径修复
   - AFlow环境setup

**可保留的代码**：
- ✅ `core/evaluators.py` - 6种ROLL evaluators（已测试）

### ⏳ 待完成（26/31任务）

**Phase 2: 数据准备**（5个任务）
- 创建baselines
- 创建operator descriptions
- 重写数据准备脚本
- 生成10,558个样本
- 更新配置文件

**Phase 3: RewardWorker重写**（4个任务）
- 完全重写OnlineWorkflowRewardWorker_v2
- 动态workflow执行
- 集成evaluators
- Complexity计算

**Phase 4-6: 测试和训练**（17个任务）
- 单元测试
- A100环境配置
- 10-step测试
- 100-step训练
- 监控和优化

---

## 📚 必读文档（按优先级）

### ⭐⭐⭐ 最重要（必读）

1. **SESSION_HANDOFF.md** - 本目录
   - 给新session的完整说明
   - 三个仓库关系
   - 31步TODO list
   - 关键文件位置

2. **CRITICAL_REANALYSIS.md**
   - 之前实现的详细错误分析
   - 正确vs错误对比
   - Workflow设计空间分析

3. **CORRECT_IMPLEMENTATION_PLAN.md**
   - 完整的正确实现方案
   - 详细代码示例
   - WorkflowCodeGenerator设计
   - OnlineWorkflowRewardWorker_v2设计

### ⭐⭐ 重要（建议读）

4. **CURRENT_STATUS_AND_NEXT_STEPS.md**
   - 当前进度详情
   - 待创建文件清单
   - 实现步骤

5. **DATASET_ANALYSIS.md**
   - 10,558个样本分析
   - 6种评估类型
   - Tag到evaluator映射

### ⭐ 参考

6. **MULTI_DOMAIN_IMPLEMENTATION.md** - 旧实现的文档（参考evaluators部分）
7. **README.md** - 项目README

---

## 🔑 关键文件路径

### AFlow仓库（完全使用）

```
/home/claude-user/AFlow/
├── scripts/
│   ├── optimizer.py                    # ⚠️ 我们要替代这个LLM优化器
│   ├── operators.py                    # ✅ 10个operators（全部使用）
│   ├── prompts/prompt.py              # ✅ 固定prompts
│   └── async_llm.py                   # ✅ LLM接口
├── workspace/
│   └── MATH/workflows/
│       ├── round_1/graph.py           # ✅ Workflow示例
│       └── template/operator.json     # ✅ Operator说明
```

### ROLL仓库（完全使用）

```
/home/claude-user/ROLL/
├── roll/pipeline/rlvr/
│   ├── rlvr_pipeline.py               # ✅ GRPO训练主流程
│   └── rewards/                       # ✅ 6种reward workers
│       ├── math_rule_reward_worker.py
│       ├── code_sandbox_reward_worker.py
│       ├── crossthinkqa_rule_reward_worker.py
│       ├── ifeval_rule_reward_worker.py
│       ├── llm_judge_reward_worker.py
│       └── multiple_choice_boxed_rule_reward_worker.py
├── data/*.jsonl                       # ✅ 训练数据（10,558样本）
└── examples/start_rlvr_pipeline.py    # ✅ 训练入口
```

### new仓库（仅参考）

```
/home/claude-user/new/
├── data/rl_training_data_full/
│   └── val_data.jsonl                 # ⚠️ 仅参考数据格式
└── examples/qwen3-8B-workflow-optimizer/
    └── workflow_optimizer_single_gpu_v2.yaml  # ⚠️ 仅参考配置结构
```

### 我们的项目

```
/home/claude-user/aflow-roll-online/
├── core/
│   ├── workflow_code_generator.py     # ✅ 已创建（350+ lines）
│   ├── evaluators.py                  # ✅ 已创建（6种evaluators）
│   ├── baseline_workflows.py          # ⏳ 待创建
│   ├── operator_descriptions.py       # ⏳ 待创建
│   └── online_workflow_reward_worker_v2.py  # ⏳ 待创建
├── scripts/
│   └── prepare_training_data_v2.py    # ⏳ 待创建
├── configs/
│   └── online_training_v2.yaml        # ⏳ 待创建
└── [文档]
    ├── SESSION_HANDOFF.md             # ⭐⭐⭐ 新session入口
    ├── CRITICAL_REANALYSIS.md         # ⭐⭐⭐ 错误分析
    ├── CORRECT_IMPLEMENTATION_PLAN.md # ⭐⭐⭐ 实现方案
    ├── CURRENT_STATUS_AND_NEXT_STEPS.md # ⭐⭐ 进度状态
    └── DATASET_ANALYSIS.md            # ⭐ 数据分析
```

---

## 🚀 新Session应该做什么

### Step 1: 快速理解（10分钟）

阅读这3个文档：
1. `SESSION_HANDOFF.md`（本文件）
2. `CRITICAL_REANALYSIS.md` - 理解之前的错误
3. `CORRECT_IMPLEMENTATION_PLAN.md` - 理解正确方案

### Step 2: 继续实现（3-4小时）

按照31步TODO list继续：

**Phase 2: 数据准备**（任务9-13）
```bash
# 9. 创建baseline_workflows.py
# 10. 创建operator_descriptions.py
# 11. 重写prepare_training_data_v2.py
# 12. 生成10,558个训练样本
# 13. 更新配置文件
```

**Phase 3: RewardWorker**（任务14-17）
```bash
# 14-17. 完全重写OnlineWorkflowRewardWorker_v2
```

**Phase 4-6: 测试训练**（任务18-31）
```bash
# 18-22. 测试
# 23-26. A100配置
# 27-31. 训练
```

---

## 💡 实现要点（不要忘记）

### ✅ 必须做到

1. **完整的Python代码**
   - Qwen输出完整Workflow类
   - 支持for/while/if-else
   - Response length: 3072 tokens

2. **完全使用AFlow**
   - 10个operators全部保留
   - Prompts库全部使用
   - 动态import真实Workflow类

3. **在线学习**
   - 真实执行workflow（用4omini）
   - 真实评估结果（用ROLL evaluators）
   - GRPO算法

4. **不简化**
   - 设计空间: >10^6
   - 完整的控制流
   - 完整的AFlow集成

### ❌ 绝对不要

1. ❌ 简化为XML DAG
2. ❌ 自己写workflow executor
3. ❌ 用离线预计算数据
4. ❌ Response length < 3072
5. ❌ 简化operators或prompts

---

## 📊 关键数据

**三个仓库**：
- AFlow: Workflow框架（10 operators）
- ROLL: RL训练（GRPO + 6 evaluators）
- new: 参考（仅数据格式）

**训练数据**：
- 10,558个problems（ROLL数据）
- 6种评估类型（tag区分）
- 100%覆盖

**配置**：
- Model: Qwen3-8B-Instruct with LoRA
- Response: 3072 tokens
- LLM backend: gpt-4o-mini
- Hardware: A100 80G
- Algorithm: GRPO

**进度**：
- 已完成: 5/31 (16%)
- 待完成: 26/31 (84%)

---

## 🎬 立即开始

**新session的第一条指令应该是**：

```
请继续实现AFlow+ROLL深度融合项目。

我已阅读：
- SESSION_HANDOFF.md
- CRITICAL_REANALYSIS.md
- CORRECT_IMPLEMENTATION_PLAN.md

当前进度：5/31（16%）

请从Task 6开始：完成WorkflowCodeGenerator的测试，然后进入Phase 2创建baselines和operator descriptions。

要求：
- 不简化AFlow内容
- Qwen输出完整Python代码（3072 tokens）
- 在线学习（真实执行）
- 使用gpt-4o-mini
- A100 80G环境

开始吧！
```

---

## 📁 文档索引

**给新session的核心文档**：
1. `SESSION_HANDOFF.md` - 完整handoff（19K）⭐⭐⭐
2. `CRITICAL_REANALYSIS.md` - 错误分析（18K）⭐⭐⭐
3. `CORRECT_IMPLEMENTATION_PLAN.md` - 实现方案（25K）⭐⭐⭐
4. `CURRENT_STATUS_AND_NEXT_STEPS.md` - 进度（9.5K）⭐⭐
5. `DATASET_ANALYSIS.md` - 数据分析（9.9K）⭐

**已创建代码**：
- `core/workflow_code_generator.py`（350+ lines）✅
- `core/evaluators.py`（850+ lines）✅

**待创建**（按顺序）：
- `core/baseline_workflows.py`
- `core/operator_descriptions.py`
- `scripts/prepare_training_data_v2.py`
- `core/online_workflow_reward_worker_v2.py`
- `configs/online_training_v2.yaml`

---

## 🎊 总结

**当前状态**：
- ✅ 深入分析完成
- ✅ 错误识别完成
- ✅ 正确方案设计完成
- ✅ 核心框架创建完成
- ✅ 详细TODO list准备完成

**准备移交**：
- ✅ 完整文档（5个核心MD，共100K+字符）
- ✅ 31步详细TODO list
- ✅ 核心代码框架
- ✅ 清晰的实现路径

**新session可以立即开始实现剩余84%的工作！** 🚀
