# 当前状态和后续步骤

## 📊 当前进度：5/31 (16%)

### ✅ 已完成（4+1）

1. ✅ 深入分析AFlow workflow机制（optimizer.py, prompts库, operators）
2. ✅ 深入分析new仓库的离线学习数据格式
3. ✅ 创建CRITICAL_REANALYSIS.md - 识别了之前实现的错误
4. ✅ 创建CORRECT_IMPLEMENTATION_PLAN.md - 完整的正确方案
5. ✅ 创建WorkflowCodeGenerator框架 - XML解析和动态import基础

### 🔄 当前任务（Task 5-8）

**Phase 1: 完成WorkflowCodeGenerator**

需要完成的功能：
- ⏳ XML解析（已完成parse方法）
- ⏳ 动态import（已完成框架）
- ⏳ Import路径修复（已完成_fix_imports）
- ⏳ AFlow环境setup（已完成_setup_aflow_environment）

**下一步**: 测试WorkflowCodeGenerator

---

## ⚠️ 关键发现：我之前实现的错误

### 核心问题

我之前让Qwen3-8B输出**简单的XML DAG**：
```xml
<operators>AnswerGenerate, Review</operators>
<edges>(0, 1)</edges>
<prompts>AnswerGenerate_0: "instruction"</prompts>
```

**这是完全错误的！**

### 正确的方案

Qwen3-8B应该输出**完整的Python Workflow类代码**：
```xml
<graph>
class Workflow:
    def __init__(self, name, llm_config, dataset):
        self.custom = operator.Custom(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        solutions = []
        for i in range(3):  # 支持for循环！
            sol = await self.custom(
                input=problem,
                instruction=prompt_custom.THINK_PROMPT
            )
            solutions.append(sol['response'])

        final = await self.sc_ensemble(solutions=solutions, problem=problem)
        return final['response'], self.llm.cost_manager.total_cost
</graph>

<prompt>
THINK_PROMPT = """Think carefully step by step."""
</prompt>
```

**设计空间**：>10^6 种可能的workflows（vs 之前的~10^3）

---

## 📋 详细TODO List（31步）

### ✅ Phase 0: 深入分析（已完成 4/31）
1-4. ✅ 分析和文档

### 🔧 Phase 1: WorkflowCodeGenerator（进行中 5-8/31）
5. ✅ XML解析功能 → **workflow_code_generator.py已创建**
6. ⏳ 动态import功能 → 框架已完成，需测试
7. ⏳ Import路径修复 → 已实现_fix_imports
8. ⏳ AFlow环境setup → 已实现_setup_aflow_environment

### 📦 Phase 2: 数据和配置（9-13/31）
9. ⏳ 创建baseline_workflows.py
10. ⏳ 创建operator_descriptions.py
11. ⏳ 重写prepare_training_data_v2.py
12. ⏳ 运行数据准备（10,558样本）
13. ⏳ 更新configs - response_length=3072

### 🎯 Phase 3: RewardWorker重写（14-17/31）
14. ⏳ 重写OnlineWorkflowRewardWorker
15. ⏳ 实现动态workflow执行
16. ⏳ 集成evaluators（保留已有6种）
17. ⏳ 实现complexity计算

### 🧪 Phase 4: 测试验证（18-22/31）
18-22. ⏳ 测试所有组件

### 🚀 Phase 5-6: A100训练（23-31/31）
23-31. ⏳ 配置环境并训练

---

## 🎯 核心设计决策（已确认）

1. **Baseline workflow**: 最简单的单个Custom调用
2. **Response length**: 3072 tokens
3. **Experience**: 不包含（纯problem→workflow）
4. **LLM后端**: gpt-4o-mini
5. **训练环境**: A100 80G
6. **算法**: ROLL GRPO

---

## 📁 新文件架构

### 需要创建的文件

```
core/
├── workflow_code_generator.py  ✅ 已创建（350+ lines）
├── baseline_workflows.py       ⏳ 待创建
├── operator_descriptions.py    ⏳ 待创建
├── online_workflow_reward_worker_v2.py  ⏳ 待创建（完全重写）
└── evaluators.py               ✅ 保留（已有6种evaluators）

scripts/
└── prepare_training_data_v2.py  ⏳ 待创建

configs/
└── online_training_v2.yaml     ⏳ 待创建（response_length=3072）
```

### 需要删除的旧文件

```
core/
├── workflow_generator.py       ❌ 删除（旧的XML解析器）
├── aflow_executor.py           ❌ 删除（旧的DAG executor）
└── workflow_evaluator.py       ❌ 删除（不再需要）

scripts/
└── prepare_training_data.py    ❌ 删除（旧的数据准备）
```

---

## 🔄 正确的在线学习流程

```
1. ROLL采样problem
   └── "What is 25 * 4?"

2. Qwen3-8B生成workflow代码（3072 tokens）
   输入：problem + baseline + operator descriptions
   输出：<graph>完整Python Workflow类</graph><prompt>Python变量</prompt>

3. WorkflowCodeGenerator处理
   ├── 解析XML
   ├── 创建临时目录
   ├── 写入graph.py和prompt.py
   ├── 复制AFlow operators
   └── 动态import Workflow类

4. 执行workflow（真实的AFlow执行）
   ├── 实例化：workflow = Workflow(llm_config=4omini配置)
   ├── 调用：result, cost = await workflow(problem)
   └── 使用4omini执行所有LLM调用

5. 评估结果（6种evaluators）
   └── accuracy = evaluator.evaluate(result, ground_truth, tag)

6. 计算reward
   └── reward = 10*accuracy + 1*validity - 0.1*complexity

7. GRPO更新Qwen3-8B
   └── 反向传播reward信号
```

---

## 📝 关键实现细节

### 1. 训练数据格式（正确）

```json
{
  "messages": "[{
    \"role\": \"system\",
    \"content\": \"You are building Workflows to solve problems...\"
  }, {
    \"role\": \"user\",
    \"content\": \"Baseline workflow:\\n<graph>...simple baseline...</graph>\\n\\nAvailable operators:\\n...\\n\\nProblem: What is 25*4?\\n\\nGenerate improved workflow:\"
  }]",
  "ground_truth": "100",
  "tag": "deepmath_103k",
  "problem_text": "What is 25*4?"
}
```

### 2. Qwen3-8B输出格式

```xml
<graph>
class Workflow:
    def __init__(self, name: str, llm_config, dataset):
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.llm.cost_manager = CostManager()
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], self.llm.cost_manager.total_cost
</graph>

<prompt>
# Optional custom prompts
</prompt>
```

### 3. Baseline Workflow（最简单）

```python
# 每个problem都从这个开始
BASELINE_WORKFLOW = """
class Workflow:
    def __init__(self, name: str, llm_config, dataset):
        self.name = name
        self.dataset = dataset
        self.llm = create_llm_instance(llm_config)
        self.llm.cost_manager = CostManager()
        self.custom = operator.Custom(self.llm)

    async def __call__(self, problem: str):
        solution = await self.custom(input=problem, instruction="")
        return solution['response'], self.llm.cost_manager.total_cost
"""
```

---

## 🚀 后续步骤（按优先级）

### 立即执行（Phase 2）

1. **创建baseline_workflows.py**
   - 定义MATH, HumanEval, HotpotQA等baseline
   - 简单但完整的Workflow类

2. **创建operator_descriptions.py**
   - 从AFlow的operator.json提取
   - 格式化为训练prompt可用

3. **重写prepare_training_data_v2.py**
   - 使用baseline + operator descriptions
   - 生成10,558个正确格式样本
   - Response length考虑3072 tokens

4. **更新configs/online_training_v2.yaml**
   - response_length: 3072
   - prompt_length: 3072
   - 其他A100配置

### 然后执行（Phase 3）

5. **完全重写OnlineWorkflowRewardWorker_v2**
   - 集成WorkflowCodeGenerator
   - 动态执行workflow
   - 保留evaluators.py（已有6种）
   - Complexity计算（考虑循环、条件）

### 测试和训练（Phase 4-6）

6. **测试组件**
7. **配置A100环境**
8. **启动训练**

---

## 💰 预计成本

### 训练成本（在线学习）

**10 steps测试**：
- 80个workflows需要生成并执行
- 每个workflow平均3-5个operator调用
- 每个operator调用~$0.01（4omini）
- 总计：80 × 4 × $0.01 = ~$3.2

**100 steps**：
- ~$32

**1000 steps完整训练**：
- ~$320

---

## ⚡ 关键优势（vs 之前的错误实现）

| 方面 | 之前（错误） | 现在（正确） |
|------|-------------|-------------|
| **输出格式** | XML DAG | Python代码 |
| **设计空间** | ~10^3 | >10^6 |
| **控制流** | 无 | for/while/if-else |
| **Prompts** | XML字符串 | Python变量 |
| **Response长度** | 512 | 3072 |
| **AFlow集成** | 部分 | 完全 |
| **执行方式** | 自写executor | 真实AFlow Workflow |

---

## 📞 下一步行动

**当前文件已创建**：
- ✅ core/workflow_code_generator.py（350+ lines）
- ✅ CRITICAL_REANALYSIS.md
- ✅ CORRECT_IMPLEMENTATION_PLAN.md
- ✅ CURRENT_STATUS_AND_NEXT_STEPS.md（本文件）

**待创建文件**（按顺序）：
1. core/baseline_workflows.py
2. core/operator_descriptions.py
3. scripts/prepare_training_data_v2.py
4. core/online_workflow_reward_worker_v2.py
5. configs/online_training_v2.yaml

**预计剩余时间**：3-4小时完整实现

---

## 🎯 最终目标

**完整的AFlow+ROLL深度融合系统**：

- Qwen3-8B学会生成复杂的Python workflow代码
- 支持for/while循环、if-else条件
- 支持自定义prompts
- 真实执行并评估（用4omini + ROLL evaluators）
- GRPO在线学习
- A100 80G完整训练环境

**这才是您真正想要的系统！** 🚀

---

由于context接近限制，建议您：
1. 查看 `CRITICAL_REANALYSIS.md` 了解问题分析
2. 查看 `CORRECT_IMPLEMENTATION_PLAN.md` 了解详细方案
3. 查看 `CURRENT_STATUS_AND_NEXT_STEPS.md`（本文件）了解当前状态

我已经准备好继续实现剩余的26个任务。请新开一个session继续，或者告诉我继续当前session的哪个部分！
