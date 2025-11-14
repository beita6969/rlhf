# 🔄 Session Handoff - 完整上下文

## 📋 给新Session的完整说明

### 🎯 项目目标

实现一个**AFlow+ROLL深度融合的在线workflow学习系统**，用Qwen3-8B替代AFlow的LLM优化器。

**核心要求**：
- ✅ 使用AFlow的**完整operators和prompts库**（不简化！）
- ✅ 让Qwen3-8B生成**完整的Python Workflow类代码**（支持for/while/if-else）
- ✅ 使用ROLL的**GRPO算法**进行在线强化学习
- ✅ 使用**4omini**执行workflow中的LLM调用
- ✅ **在线学习**：真实执行和评估（非离线预计算）
- ✅ **A100 80G**完整训练环境
- ✅ 评估函数和数据集都从ROLL获取

---

## 📚 三个仓库的关系

### 1. AFlow (`/home/claude-user/AFlow`)

**作用**：Workflow框架

**核心内容**：
- 10个operators（Custom, AnswerGenerate, Programmer, ScEnsemble, Review, Revise, Format, Test, MdEnsemble, CustomCodeGenerate）
- 完整的prompts库（`scripts/prompts/prompt.py`）
- Workflow优化算法（`scripts/optimizer.py`）
- Workflow = 完整的Python类代码（支持for/while/if-else）

**我们要用的**：
- ✅ 所有10个operators（完整保留）
- ✅ 所有prompts（固定prompts + 可优化的custom prompts）
- ✅ Workflow执行框架
- ❌ 不用optimizer.py（用Qwen3-8B替代LLM优化器）

**关键文件**：
- `/home/claude-user/AFlow/scripts/optimizer.py` - LLM优化器（我们要替代的）
- `/home/claude-user/AFlow/scripts/operators.py` - 10个operators（全部使用）
- `/home/claude-user/AFlow/scripts/prompts/prompt.py` - 固定prompts
- `/home/claude-user/AFlow/workspace/MATH/workflows/round_1/graph.py` - Workflow示例

### 2. ROLL (`/home/claude-user/ROLL`)

**作用**：强化学习训练框架

**核心内容**：
- GRPO算法（Group Relative Policy Optimization）
- 分布式训练（Ray + DeepSpeed）
- 6种reward workers（math, code, crossthinkqa, ifeval, llm_judge, gpqa）
- 10,558个训练样本（34K+ ROLL数据）

**我们要用的**：
- ✅ GRPO训练算法
- ✅ 所有6种reward workers的评估函数
- ✅ 训练数据（10,558个problems）
- ✅ 分布式训练框架

**关键文件**：
- `/home/claude-user/ROLL/roll/pipeline/rlvr/rlvr_pipeline.py` - GRPO训练主流程
- `/home/claude-user/ROLL/roll/pipeline/rlvr/rewards/*.py` - 6种reward workers
- `/home/claude-user/ROLL/data/*.jsonl` - 训练数据
- `/home/claude-user/ROLL/examples/start_rlvr_pipeline.py` - 训练入口

### 3. new (`/home/claude-user/new`)

**作用**：**仅作参考**的离线学习模板

**核心内容**：
- 用预生成的workflow对训练（父workflow → 子workflow）
- PerformanceGainRewardWorker（离线预计算分数）
- 数据格式参考

**我们要用的**：
- ✅ 数据格式参考（messages, ground_truth格式）
- ✅ Qwen输出格式（<graph>...</graph><prompt>...</prompt>）
- ❌ **不用**离线学习方式（我们是在线学习！）
- ❌ **不用**预生成的workflow数据

**关键区别**：
```
new仓库（离线）: 预生成workflow对 → 模仿学习 → PerformanceGainRewardWorker
我们（在线）: 问题 → Qwen生成workflow → 真实执行 → 真实评估 → GRPO
```

---

## ⚠️ 之前实现的关键错误

### ❌ 我做错了什么

**错误1：简化了Qwen的输出格式**
```xml
<!-- 错误的格式 -->
<operators>AnswerGenerate, Review</operators>
<edges>(0, 1)</edges>
<prompts>AnswerGenerate_0: "instruction"</prompts>
```

**正确的格式**：
```xml
<graph>
class Workflow:
    def __init__(self, name, llm_config, dataset):
        self.custom = operator.Custom(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        solutions = []
        for i in range(3):  # 支持for循环！
            sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
            solutions.append(sol['response'])
        final = await self.sc_ensemble(solutions=solutions, problem=problem)
        return final['response'], self.llm.cost_manager.total_cost
</graph>

<prompt>
THINK_PROMPT = """Think carefully."""
</prompt>
```

**错误2：自己写了DAG executor**
- 应该直接用AFlow的Workflow类
- 动态import并执行

**错误3：Response长度太短**
- 设置了512 tokens
- 应该3072 tokens（完整Python代码需要）

---

## ✅ 正确的实现方案

### 核心流程

```
1. ROLL加载problem
   └── "What is 25 * 4?", ground_truth="100", tag="deepmath_103k"

2. Qwen3-8B生成workflow代码（3072 tokens）
   输入：
   ├── System: "You are building Workflows..."
   ├── User: "Baseline workflow:\n<graph>...简单baseline...</graph>\n"
   ├── "Available operators:\n- Custom: ...\n- Programmer: ...\n"
   └── "Problem: What is 25*4?\nGenerate workflow:"

   输出：
   └── "<graph>完整Python Workflow类代码</graph><prompt>Python prompts</prompt>"

3. WorkflowCodeGenerator处理
   ├── 解析<graph>和<prompt> XML标签
   ├── 创建临时目录 /tmp/rl_workflow_xxx/
   ├── 写入graph.py（修复imports）
   ├── 写入prompt.py
   ├── 复制AFlow operators到临时目录
   └── 动态import: from temp_dir.graph import Workflow

4. 执行workflow（真实AFlow执行）
   ├── workflow = Workflow(llm_config={"model": "gpt-4o-mini", ...})
   ├── result, cost = await workflow(problem)
   └── 所有LLM调用都用4omini

5. 评估（6种ROLL evaluators）
   ├── 根据tag选择evaluator（math/code/crossthinkqa/ifeval/llm_judge/gpqa）
   └── accuracy = evaluator.evaluate(result, ground_truth)

6. 计算reward
   ├── complexity = count_operators + count_loops + count_conditions
   └── reward = 10*accuracy + 1*validity - 0.1*complexity

7. GRPO更新Qwen3-8B
```

---

## 📊 当前进度：5/31 (16%)

### ✅ 已完成

**分析和文档**（1-4）：
1. ✅ 深入分析AFlow机制
2. ✅ 深入分析new仓库
3. ✅ 创建CRITICAL_REANALYSIS.md
4. ✅ 创建CORRECT_IMPLEMENTATION_PLAN.md

**Phase 1开始**（5）：
5. ✅ 创建`core/workflow_code_generator.py`（350+ lines）
   - parse()方法：解析<graph>和<prompt>
   - create_executable_workflow()：动态执行
   - _fix_imports()：修复import路径
   - _setup_aflow_environment()：复制AFlow文件
   - _import_workflow()：动态import

### ⏳ 待完成（6-31）

**Phase 1剩余**（6-8）：
6-8. ⏳ 测试WorkflowCodeGenerator的所有功能

**Phase 2: 数据和配置**（9-13）：
9. ⏳ 创建baseline_workflows.py
10. ⏳ 创建operator_descriptions.py
11. ⏳ 重写prepare_training_data_v2.py
12. ⏳ 生成10,558个正确格式的训练样本
13. ⏳ 更新configs（response_length=3072）

**Phase 3: RewardWorker重写**（14-17）：
14-17. ⏳ 完全重写OnlineWorkflowRewardWorker_v2

**Phase 4-6: 测试和训练**（18-31）：
18-31. ⏳ 测试、A100配置、训练

---

## 📁 关键文件位置

### 已创建的文档（必读）

```
/home/claude-user/aflow-roll-online/
├── CRITICAL_REANALYSIS.md              # ⭐ 错误分析（必读）
├── CORRECT_IMPLEMENTATION_PLAN.md      # ⭐ 正确方案（必读）
├── CURRENT_STATUS_AND_NEXT_STEPS.md    # ⭐ 当前状态
└── SESSION_HANDOFF.md                  # 本文件
```

### 已创建的代码

```
/home/claude-user/aflow-roll-online/core/
├── workflow_code_generator.py          # ✅ 新核心组件（350+ lines）
└── evaluators.py                       # ✅ 6种evaluators（可继续用）
```

### 待创建的文件（按顺序）

```
core/
├── baseline_workflows.py               # ⏳ 各类型的baseline workflow定义
├── operator_descriptions.py            # ⏳ AFlow operator说明
└── online_workflow_reward_worker_v2.py # ⏳ 完全重写

scripts/
└── prepare_training_data_v2.py         # ⏳ 新数据准备脚本

configs/
└── online_training_v2.yaml             # ⏳ 更新配置（response_length=3072）
```

### 需要删除的旧文件

```
core/
├── workflow_generator.py               # ❌ 旧的XML DAG解析器
├── aflow_executor.py                   # ❌ 旧的DAG executor
└── workflow_evaluator.py               # ❌ 不再需要

scripts/
└── prepare_training_data.py            # ❌ 旧的数据准备

data/
├── train_data.jsonl                    # ❌ 旧格式（需重新生成）
└── val_data.jsonl                      # ❌ 旧格式（需重新生成）
```

---

## 🔑 关键代码示例

### 正确的训练数据格式

```json
{
  "messages": "[{
    \"role\": \"system\",
    \"content\": \"You are an expert in building reasoning workflows.\"
  }, {
    \"role\": \"user\",
    \"content\": \"You are building a Workflow to solve math problems.\\n\\nBaseline workflow:\\n<graph>\\nclass Workflow:\\n    async def __call__(self, problem: str):\\n        solution = await self.custom(input=problem, instruction=\\\"\\\")\\n        return solution['response'], cost\\n</graph>\\n\\nAvailable operators:\\n- Custom: custom(input, instruction) -> {'response': str}\\n- Programmer: programmer(problem) -> {'code': str, 'output': str}\\n- ScEnsemble: sc_ensemble(solutions, problem) -> {'response': str}\\n...\\n\\nProblem: What is 25 * 4?\\n\\nGenerate an improved workflow. Output:\\n<graph>Complete Python code</graph>\\n<prompt>Python prompts (if needed)</prompt>\"
  }]",
  "ground_truth": "100",
  "tag": "deepmath_103k",
  "domain": "math_rule",
  "problem_text": "What is 25 * 4?"
}
```

### Baseline Workflow示例

```python
# baseline_workflows.py
MATH_BASELINE = """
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

### Operator Descriptions示例

```python
# operator_descriptions.py
# 从 /home/claude-user/AFlow/workspace/MATH/workflows/template/operator.json

MATH_OPERATORS = """
Available operators:
- Custom: custom(input: str, instruction: str) -> dict with key 'response'
  - Flexible LLM call with custom instruction
- ScEnsemble: sc_ensemble(solutions: List[str], problem: str) -> dict with key 'response'
  - Self-consistency ensemble with voting
- Programmer: programmer(problem: str, analysis: str = 'None') -> dict with keys 'code' and 'output'
  - Generate and execute Python code
...
"""
```

---

## 🎯 实现优先级（剩余26个任务）

### Phase 1: WorkflowCodeGenerator（剩余3个任务）
6-8. ⏳ 完成动态import和测试

### Phase 2: 数据准备（5个任务）
9. ⏳ `core/baseline_workflows.py` - 各类型baseline
10. ⏳ `core/operator_descriptions.py` - 从AFlow提取
11. ⏳ `scripts/prepare_training_data_v2.py` - 重写
12. ⏳ 运行数据准备，生成10,558个样本
13. ⏳ 更新`configs/online_training_v2.yaml`

### Phase 3: RewardWorker重写（4个任务）
14. ⏳ 重写OnlineWorkflowRewardWorker_v2
15. ⏳ 实现动态workflow执行
16. ⏳ 集成evaluators（已有6种）
17. ⏳ 实现complexity计算

### Phase 4-6: 测试和训练（14个任务）
18-31. ⏳ 测试、配置A100、训练

---

## 📖 必读文档（按顺序）

新session应该首先阅读这些文档，理解完整上下文：

### 1. CRITICAL_REANALYSIS.md ⭐⭐⭐
**内容**：
- 我之前实现的详细错误分析
- AFlow的真实机制（非MCTS，是LLM-guided进化搜索）
- 正确vs错误的对比表
- Workflow设计空间分析（>10^6种可能）

### 2. CORRECT_IMPLEMENTATION_PLAN.md ⭐⭐⭐
**内容**：
- 完整的正确实现方案
- WorkflowCodeGenerator详细设计
- OnlineWorkflowRewardWorker_v2设计
- 训练数据格式详细说明
- 代码示例

### 3. CURRENT_STATUS_AND_NEXT_STEPS.md ⭐⭐
**内容**：
- 当前进度（5/31）
- 31步详细TODO list
- 下一步行动

### 4. SESSION_HANDOFF.md（本文件）⭐⭐
**内容**：
- 给新session的完整说明
- 三个仓库关系
- 关键文件位置

### 5. DATASET_ANALYSIS.md
**内容**：
- 10,558个样本的详细分析
- 6种评估类型的tag映射
- 评估函数说明

---

## 🔧 已创建的核心代码

### 1. core/workflow_code_generator.py ✅

**功能**：
```python
class WorkflowCodeGenerator:
    def parse(self, llm_output: str) -> Dict:
        """解析<graph>和<prompt> XML标签"""

    def create_executable_workflow(self, graph_code, prompt_code, llm_config, problem, dataset):
        """动态创建并执行workflow"""
        # 1. 创建临时目录
        # 2. 写入graph.py和prompt.py
        # 3. 复制AFlow operators
        # 4. 动态import Workflow类
        # 5. 实例化并执行
        # 返回: (result, cost, error)

    def _fix_imports(self, graph_code, dataset, temp_dir):
        """修复import路径"""

    def _setup_aflow_environment(self, temp_dir, dataset):
        """复制AFlow operators和prompts"""

    def _import_workflow(self, graph_file):
        """动态import Workflow类"""
```

**状态**: 框架完成，需要测试

### 2. core/evaluators.py ✅

**功能**: 6种evaluators（可继续使用）
- MathRuleEvaluator (29.5%)
- CrossThinkQAEvaluator (21.3%)
- LLMJudgeEvaluator (17.6%)
- CodeSandboxEvaluator (16.9%)
- IFEvalEvaluator (14.5%)
- GPQAEvaluator (1.7%)
- EvaluatorFactory（自动tag路由）

**状态**: 已实现，测试通过

---

## 💻 A100 80G环境配置

### 硬件确认
- GPU: A100 80GB
- 系统: Linux
- Python: 3.10+

### 需要的依赖

```bash
# 核心依赖
torch>=2.0
transformers>=4.30
ray>=2.48
tensordict
dacite
hydra-core
omegaconf

# ROLL训练依赖
deepspeed>=0.14
peft==0.12.0
trl==0.9.6
accelerate==0.34.2

# vLLM（可选，用于快速inference）
# vllm>=0.4.0

# 评估依赖
math-verify
openai
langdetect
nltk

# AFlow依赖
tree-sitter
aiohttp
```

### ROLL配置（A100 80G）

```yaml
# DeepSpeed ZeRO-2 配置
actor_train:
  num_workers: 1
  num_gpus_per_worker: 1
  strategy_args:
    strategy_name: deepspeed_train
    strategy_config:
      zero_optimization:
        stage: 2  # ZeRO-2 适合80GB
        overlap_comm: true
        contiguous_gradients: true
        cpu_offload: false  # 80GB不需要offload

# vLLM inference配置
actor_infer:
  num_workers: 1
  num_gpus_per_worker: 1
  strategy_args:
    strategy_name: vllm
    vllm_config:
      tensor_parallel_size: 1
      gpu_memory_utilization: 0.85
      enable_lora: true

# 训练参数
max_steps: 10  # 测试，之后改为100-1000
rollout_batch_size: 4
num_return_sequences_in_group: 2
response_length: 3072  # ⚠️ 关键：支持完整Python代码
```

---

## 🚀 新Session应该做什么

### 立即行动

1. **阅读3个关键文档**（5-10分钟）
   - CRITICAL_REANALYSIS.md
   - CORRECT_IMPLEMENTATION_PLAN.md
   - SESSION_HANDOFF.md（本文件）

2. **继续实现Phase 2**（1小时）
   - 创建baseline_workflows.py
   - 创建operator_descriptions.py
   - 重写prepare_training_data_v2.py
   - 生成10,558个正确样本

3. **实现Phase 3**（1.5小时）
   - 完全重写OnlineWorkflowRewardWorker_v2
   - 集成WorkflowCodeGenerator
   - 集成evaluators
   - 动态workflow执行

4. **测试和训练**（1-2小时）
   - 单元测试
   - 10-step快速测试
   - 100-step完整测试

---

## 📝 关键设计决策（已确认）

1. **Baseline strategy**: 最简单的单Custom调用（选项A）
2. **Response length**: 3072 tokens
3. **Experience**: 不包含，纯problem→workflow（选项A）
4. **LLM backend**: gpt-4o-mini
5. **Training env**: A100 80G
6. **Algorithm**: ROLL GRPO

---

## 💡 实现要点（不要忘记）

### ✅ 必须做到

1. **不简化AFlow**
   - 使用完整的10个operators
   - 使用完整的prompts库
   - 支持Python控制流（for/while/if-else）

2. **完整的Python代码**
   - Qwen输出完整Workflow类
   - 不是简单的XML DAG
   - 设计空间>10^6

3. **在线学习**
   - 真实执行workflow
   - 真实评估结果
   - 不用预计算的workflow对

4. **动态执行**
   - 用Python import机制
   - 不是自己写的DAG executor
   - 真实的AFlow Workflow类

### ❌ 绝对不要

1. ❌ 简化输出格式为XML DAG
2. ❌ 自己写workflow executor
3. ❌ 用离线预计算的数据（像new仓库）
4. ❌ 简化设计空间（去掉循环、条件等）
5. ❌ Response length < 3072

---

## 🎊 最终目标

**训练后的Qwen3-8B应该能够**：

对于简单问题：
```python
# 生成简单workflow
async def __call__(self, problem: str):
    solution = await self.custom(input=problem, instruction="")
    return solution['response'], cost
```

对于复杂问题：
```python
# 生成复杂workflow with 循环、集成、review-revise
async def __call__(self, problem: str):
    solutions = []
    for i in range(5):
        sol = await self.custom(input=problem, instruction=prompt_custom.DETAILED_PROMPT)
        solutions.append(sol['response'])

    final = await self.sc_ensemble(solutions=solutions, problem=problem)

    review = await self.review(problem=problem, solution=final['response'])
    if not review['review_result']:
        final = await self.revise(
            problem=problem,
            solution=final['response'],
            feedback=review['feedback']
        )

    return final['response'], cost
```

对于代码问题：
```python
# 生成code workflow
async def __call__(self, problem: str):
    code = await self.programmer(problem=problem)
    tested = await self.test(problem=problem, solution=code['code'], entry_point="solve")
    return tested['solution'], cost
```

---

## 📞 给新Session的指令

```
请继续实现AFlow+ROLL深度融合项目。

当前进度：5/31任务完成（16%）

请首先阅读以下文档理解上下文：
1. /home/claude-user/aflow-roll-online/CRITICAL_REANALYSIS.md
2. /home/claude-user/aflow-roll-online/CORRECT_IMPLEMENTATION_PLAN.md
3. /home/claude-user/aflow-roll-online/SESSION_HANDOFF.md

然后继续执行31步TODO list中的第6-31步，重点是：
- Phase 2: 创建baselines、operator descriptions、数据准备
- Phase 3: 完全重写OnlineWorkflowRewardWorker_v2
- Phase 4-6: 测试和A100训练

关键约束：
- ⚠️ 不要简化AFlow（完整operators+prompts+控制流）
- ⚠️ Qwen输出完整Python Workflow类代码（3072 tokens）
- ⚠️ 在线学习（真实执行评估）
- ⚠️ 使用gpt-4o-mini执行workflow
- ⚠️ A100 80G环境
```

---

**当前Session总结**：
- ✅ 完成深入分析
- ✅ 识别关键错误
- ✅ 设计正确方案
- ✅ 创建核心框架
- ✅ 准备好详细TODO list

**准备移交给新Session继续实现！** 🚀
