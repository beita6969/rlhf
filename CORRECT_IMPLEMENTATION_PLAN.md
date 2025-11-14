# ✅ 正确的实现方案 - 完整重构计划

## 🎯 核心理解（基于深入分析）

### AFlow的真实机制

**Workflow = 完整的Python代码**：
```python
class Workflow:
    def __init__(self, name, llm_config, dataset):
        self.custom = operator.Custom(self.llm)
        self.programmer = operator.Programmer(self.llm)
        self.sc_ensemble = operator.ScEnsemble(self.llm)

    async def __call__(self, problem: str):
        # 可以包含任意Python逻辑！
        solutions = []
        for i in range(3):
            sol = await self.custom(
                input=problem,
                instruction=prompt_custom.SOLVE_PROMPT
            )
            solutions.append(sol['response'])

        final = await self.sc_ensemble(solutions=solutions, problem=problem)
        return final['response'], self.llm.cost_manager.total_cost
```

**Prompts = Python变量定义**：
```python
SOLVE_PROMPT = """Think step by step..."""
VERIFY_PROMPT = """Double-check your work..."""
```

### New仓库的数据格式（离线学习，参考）

**输入（messages）**：
```json
{
  "role": "user",
  "content": "Here is a graph (score=0.48):\n<graph>完整Python代码</graph>\n<prompt>Python prompts</prompt>\nOptimize this."
}
```

**输出（ground_truth）**：
```
<modification>Add for loop with 3 iterations</modification>
<graph>完整的优化后Python代码</graph>
<prompt>完整的prompts定义</prompt>
```

### 我们的在线学习（不同于new）

**关键区别**：
- new仓库：用预生成的workflow对训练（父→子转换）
- **我们**：每个problem让Qwen生成workflow，**真实执行并评估**

---

## 🔄 正确的在线学习流程

### 完整流程图

```
1. ROLL数据加载
   ├── 加载problem: "Solve: 25 * 4 = ?"
   ├── 加载ground_truth: "100"
   └── 加载tag: "deepmath_103k"

2. ROLL Actor生成（Qwen3-8B）
   ├── 输入prompt:
   │   """
   │   You are building a Workflow to solve math problems.
   │
   │   Baseline workflow (optional):
   │   <graph>
   │   class Workflow:
   │       async def __call__(self, problem: str):
   │           solution = await self.custom(input=problem, instruction="")
   │           return solution['response'], cost
   │   </graph>
   │
   │   Available operators:
   │   - Custom: custom(input, instruction) -> {'response': str}
   │   - Programmer: programmer(problem) -> {'code': str, 'output': str}
   │   - ScEnsemble: sc_ensemble(solutions, problem) -> {'response': str}
   │
   │   Problem to solve: {problem}
   │
   │   Generate a workflow. Output:
   │   <graph>完整Python代码</graph>
   │   <prompt>Python prompts定义（如果需要）</prompt>
   │   """
   │
   └── Qwen3-8B输出:
       """
       <graph>
       class Workflow:
           def __init__(self, name, llm_config, dataset):
               self.custom = operator.Custom(self.llm)
               self.sc_ensemble = operator.ScEnsemble(self.llm)

           async def __call__(self, problem: str):
               solutions = []
               for i in range(3):
                   sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
                   solutions.append(sol['response'])
               final = await self.sc_ensemble(solutions=solutions, problem=problem)
               return final['response'], self.llm.cost_manager.total_cost
       </graph>

       <prompt>
       THINK_PROMPT = \"\"\"Think carefully step by step.\"\"\"
       </prompt>
       """

3. OnlineWorkflowRewardWorker处理
   ├── 解析<graph>和<prompt> XML标签
   ├── 创建临时目录：/tmp/rl_workflow_{id}/
   ├── 写入graph.py（Qwen生成的代码）
   ├── 写入prompt.py（Qwen生成的prompts）
   ├── 写入operator.py（从AFlow template复制）
   └── 动态import: from rl_workflow_{id}.graph import Workflow

4. 执行workflow（用AFlow的真实Workflow类）
   ├── workflow = Workflow(
   │       name="rl_generated",
   │       llm_config={"model": "gpt-4o-mini", "api_key": ...},
   │       dataset="math"
   │   )
   ├── result, cost = await workflow(problem)  # 真实执行！
   └── 捕获错误（代码错误、执行失败等）

5. 评估结果（用ROLL reward workers）
   ├── 根据tag选择evaluator
   ├── accuracy = evaluator.evaluate(result, ground_truth)
   └── validity = 1.0 if 执行成功 else 0.0

6. 计算reward
   ├── complexity = count_operators(workflow_code) + count_loops(workflow_code)
   ├── reward = 10 * accuracy + 1 * validity - 0.1 * complexity
   └── 返回DataProto with rewards

7. GRPO更新Qwen3-8B
   └── 根据rewards更新policy参数
```

---

## 📊 训练数据格式（重新设计）

### 数据准备脚本

```python
def create_training_sample(problem: Dict, baseline_workflow: str = None) -> Dict:
    """
    创建在线学习的训练样本

    Args:
        problem: {
            "problem": "What is 25 * 4?",
            "ground_truth": "100",
            "tag": "deepmath_103k"
        }
        baseline_workflow: 可选的baseline workflow代码
    """

    # 构造prompt（参考AFlow的WORKFLOW_OPTIMIZE_PROMPT）
    if baseline_workflow is None:
        # 使用最简单的baseline
        baseline_workflow = """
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

    # Operator descriptions（从AFlow的operator.json）
    operator_desc = """
Available operators:
- Custom: custom(input: str, instruction: str) -> {'response': str}
  - Flexible LLM call with custom instruction
- AnswerGenerate: answer_generate(input: str) -> {'thought': str, 'answer': str}
  - Structured thinking + answer generation
- Programmer: programmer(problem: str, analysis: str = 'None') -> {'code': str, 'output': str}
  - Generate and execute Python code
- ScEnsemble: sc_ensemble(solutions: List[str], problem: str) -> {'response': str}
  - Self-consistency ensemble with voting
- Review: review(problem: str, solution: str) -> {'review_result': bool, 'feedback': str}
  - Critical evaluation
- Revise: revise(problem: str, solution: str, feedback: str) -> {'solution': str}
  - Improve based on feedback
- Format: format(problem: str, solution: str) -> {'solution': str}
  - Format answer properly
- Test: test(problem: str, solution: str, entry_point: str) -> {'result': bool, 'solution': str}
  - Code testing and reflection
- MdEnsemble: md_ensemble(solutions: List[str], problem: str) -> {'solution': str}
  - Majority voting ensemble
- CustomCodeGenerate: custom_code_generate(problem, entry_point, instruction) -> {'response': str}
  - Custom code generation
"""

    # 构造完整的user prompt
    user_content = f"""
You are building a Workflow to solve problems.

Current baseline workflow:
<graph>
{baseline_workflow}
</graph>

<prompt>
# (empty or baseline prompts)
</prompt>

Available operators:
{operator_desc}

Problem to solve: {problem['problem']}

Generate an improved workflow. You can:
- Add operators (use for loops to generate multiple solutions)
- Add control flow (if-else, while loops)
- Define custom prompts in <prompt> section
- Combine operators creatively

Output format:
<graph>
Complete Python Workflow class code
</graph>

<prompt>
Python prompt definitions (if needed):
XXX_PROMPT = \"\"\"your prompt\"\"\"
</prompt>

Generate the workflow now:
"""

    # 创建训练样本（ROLL格式）
    return {
        "messages": json.dumps([
            {
                "role": "system",
                "content": "You are an expert in building reasoning workflows."
            },
            {
                "role": "user",
                "content": user_content
            }
        ]),
        "ground_truth": problem["ground_truth"],  # 用于评估最终答案
        "tag": problem["tag"],
        "domain": problem.get("domain", ""),
        "id": problem.get("id", ""),
        "problem_text": problem["problem"],  # 保存原始problem
    }
```

### 训练数据示例

```json
{
  "messages": "[{\"role\": \"system\", \"content\": \"You are an expert...\"}, {\"role\": \"user\", \"content\": \"...Problem: What is 25*4?...\"}]",
  "ground_truth": "100",
  "tag": "deepmath_103k",
  "domain": "math_rule",
  "problem_text": "What is 25*4?"
}
```

---

## 🔧 核心组件（需要重写）

### 1. WorkflowCodeGenerator（全新）

```python
class WorkflowCodeGenerator:
    """
    解析Qwen3-8B生成的workflow代码并动态加载
    """

    def parse(self, llm_output: str) -> Dict:
        """
        从Qwen输出中提取workflow代码

        输入: "<graph>...</graph><prompt>...</prompt>"
        输出: {"graph_code": str, "prompt_code": str, "valid": bool, "error": str}
        """
        import re

        # 提取<graph>标签
        graph_match = re.search(r'<graph>(.*?)</graph>', llm_output, re.DOTALL)
        prompt_match = re.search(r'<prompt>(.*?)</prompt>', llm_output, re.DOTALL)

        if not graph_match:
            return {"valid": False, "error": "No <graph> tag found"}

        graph_code = graph_match.group(1).strip()
        prompt_code = prompt_match.group(1).strip() if prompt_match else ""

        # 基本验证
        if "class Workflow:" not in graph_code:
            return {"valid": False, "error": "No Workflow class found"}

        if "async def __call__" not in graph_code:
            return {"valid": False, "error": "No __call__ method found"}

        return {
            "valid": True,
            "graph_code": graph_code,
            "prompt_code": prompt_code,
            "error": None
        }

    def save_and_import(self, graph_code: str, prompt_code: str,
                        temp_dir: str, dataset: str) -> Any:
        """
        将代码保存为Python文件并动态import

        返回: Workflow类
        """
        import importlib.util
        import os

        # 创建临时目录
        os.makedirs(temp_dir, exist_ok=True)

        # 写入prompt.py
        prompt_file = f"{temp_dir}/prompt.py"
        with open(prompt_file, 'w') as f:
            f.write(prompt_code if prompt_code else "# No custom prompts\n")

        # 写入graph.py（需要修改imports）
        graph_code_fixed = self._fix_imports(graph_code, dataset)
        graph_file = f"{temp_dir}/graph.py"
        with open(graph_file, 'w') as f:
            f.write(graph_code_fixed)

        # 复制operator template到临时目录
        self._copy_operator_template(temp_dir, dataset)

        # 动态import
        spec = importlib.util.spec_from_file_location("temp_graph", graph_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        return module.Workflow

    def _fix_imports(self, graph_code: str, dataset: str) -> str:
        """
        修复import路径，使其指向临时目录或AFlow
        """
        # 替换import路径
        graph_code = graph_code.replace(
            "import workspace.{dataset}.workflows.template.operator as operator",
            "import operator"  # 使用临时目录的operator
        )
        graph_code = graph_code.replace(
            f"import workspace.{dataset}.workflows.round_X.prompt as prompt_custom",
            "import prompt as prompt_custom"
        )

        # 添加必要的imports
        imports = """
from typing import Literal
from scripts.async_llm import create_llm_instance
from scripts.utils.cost_manager import CostManager

DatasetType = Literal["HumanEval", "MBPP", "GSM8K", "MATH", "HotpotQA", "DROP"]

"""
        return imports + graph_code

    def _copy_operator_template(self, temp_dir: str, dataset: str):
        """
        复制AFlow的operator template到临时目录
        """
        import shutil

        # 从AFlow复制operators.py
        aflow_operators = "/home/claude-user/AFlow/scripts/operators.py"
        shutil.copy(aflow_operators, f"{temp_dir}/operators.py")

        # 创建operator.py包装器
        operator_wrapper = f"""
from scripts.operators import *

# Re-export all operators
__all__ = ['Custom', 'AnswerGenerate', 'Programmer', 'ScEnsemble',
           'Review', 'Revise', 'Format', 'Test', 'MdEnsemble', 'CustomCodeGenerate']
"""
        with open(f"{temp_dir}/operator.py", 'w') as f:
            f.write(operator_wrapper)
```

### 2. OnlineWorkflowRewardWorker（完全重写）

```python
class OnlineWorkflowRewardWorker(Worker):
    """
    在线workflow评估worker - 正确版本

    流程:
    1. 解析Qwen生成的workflow Python代码
    2. 动态import并实例化Workflow
    3. 执行workflow（用4omini）
    4. 评估结果（用ROLL evaluators）
    5. 计算reward
    """

    def __init__(self, worker_config: WorkerConfig):
        super().__init__(worker_config=worker_config)

        # Workflow代码生成器
        self.code_generator = WorkflowCodeGenerator()

        # 4omini配置
        self.exec_llm_config = {
            "model": "gpt-4o-mini",
            "api_key": os.getenv("OPENAI_API_KEY"),
            "base_url": "https://api.openai.com/v1"
        }

        # 评估器factory
        self.evaluator_factory = None  # 在initialize中创建

    @register(dispatch_mode=Dispatch.DP_MP_COMPUTE, clear_cache=False)
    def compute_rewards(self, data: DataProto) -> DataProto:
        """
        计算每个workflow的reward
        """
        # 解码responses
        responses = self.tokenizer.batch_decode(data.batch["responses"])

        # 获取metadata
        problems = data.non_tensor_batch.get("problem_text", [])
        ground_truths = data.non_tensor_batch.get("ground_truth", [])
        tags = data.non_tensor_batch.get("tag", [])

        # 异步处理所有workflow
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        rewards = loop.run_until_complete(
            self._compute_all_rewards(responses, problems, ground_truths, tags)
        )

        loop.close()

        # 转换为tensors
        scores_tensor = torch.tensor(rewards, dtype=torch.float16)
        token_level_rewards = torch.zeros_like(data.batch["responses"], dtype=torch.float16)

        # 将reward放在最后一个token
        for i in range(len(rewards)):
            response_mask = data.batch["responses"][i] != self.tokenizer.pad_token_id
            last_token_idx = response_mask.sum() - 1
            if last_token_idx >= 0:
                token_level_rewards[i, last_token_idx] = scores_tensor[i]

        return DataProto.from_dict(tensors={
            "token_level_rewards": token_level_rewards,
            "response_level_rewards": scores_tensor,
            "scores": scores_tensor,
        })

    async def _compute_all_rewards(self, responses, problems, ground_truths, tags):
        """异步计算所有rewards"""
        tasks = [
            self._compute_single_reward(resp, prob, gt, tag)
            for resp, prob, gt, tag in zip(responses, problems, ground_truths, tags)
        ]
        return await asyncio.gather(*tasks)

    async def _compute_single_reward(self, response: str, problem: str,
                                     ground_truth: str, tag: str) -> float:
        """
        计算单个workflow的reward

        完整流程:
        1. 解析workflow代码
        2. 动态import
        3. 执行workflow
        4. 评估结果
        5. 计算reward
        """
        try:
            # Step 1: 解析workflow代码
            parsed = self.code_generator.parse(response)

            if not parsed["valid"]:
                # 代码解析失败
                logger.debug(f"Invalid workflow code: {parsed['error']}")
                return -1.0

            # Step 2: 动态import
            temp_dir = f"/tmp/rl_workflow_{hash(response)[:8]}"
            try:
                workflow_class = self.code_generator.save_and_import(
                    graph_code=parsed["graph_code"],
                    prompt_code=parsed["prompt_code"],
                    temp_dir=temp_dir,
                    dataset=self._infer_dataset(tag)
                )
            except Exception as e:
                logger.debug(f"Import failed: {e}")
                return -1.0

            # Step 3: 执行workflow（用AFlow + 4omini）
            try:
                workflow = workflow_class(
                    name="rl_generated",
                    llm_config=self.exec_llm_config,
                    dataset=self._infer_dataset(tag)
                )

                result, cost = await workflow(problem)
                validity = 1.0

            except Exception as e:
                logger.debug(f"Workflow execution failed: {e}")
                result = ""
                cost = 0.0
                validity = 0.0

            # Step 4: 评估结果（用ROLL evaluators）
            eval_result = self.evaluator_factory.evaluate(
                tag=tag,
                response=result,
                ground_truth=ground_truth,
                problem=problem
            )

            accuracy = eval_result["score"]

            # Step 5: 计算reward
            complexity = self._compute_complexity(parsed["graph_code"])

            reward = (
                10.0 * accuracy +      # 准确率（最重要）
                1.0 * validity +        # 执行成功
                -0.1 * complexity      # 复杂度惩罚
            )

            logger.debug(
                f"Reward for tag={tag}: accuracy={accuracy:.3f}, "
                f"validity={validity:.1f}, complexity={complexity:.2f}, "
                f"reward={reward:.3f}"
            )

            # 清理临时文件
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)

            return reward

        except Exception as e:
            logger.error(f"Error in reward computation: {e}", exc_info=True)
            return -1.0

    def _compute_complexity(self, graph_code: str) -> float:
        """
        计算workflow复杂度

        考虑:
        - operator调用次数
        - for/while循环
        - if-else分支
        - 代码行数
        """
        import re

        # 计算operator调用（await self.xxx）
        operator_calls = len(re.findall(r'await self\.\w+\(', graph_code))

        # 计算循环
        for_loops = len(re.findall(r'\bfor\b', graph_code))
        while_loops = len(re.findall(r'\bwhile\b', graph_code))

        # 计算条件
        if_statements = len(re.findall(r'\bif\b', graph_code))

        # 代码行数
        lines = len([l for l in graph_code.split('\n') if l.strip() and not l.strip().startswith('#')])

        complexity = (
            0.5 * operator_calls +
            1.0 * (for_loops + while_loops) +
            0.3 * if_statements +
            0.01 * lines
        )

        return complexity

    def _infer_dataset(self, tag: str) -> str:
        """根据tag推断dataset名称"""
        if tag in ['deepmath_103k', 'MATH-500', 'OlympiadBench', 'aime2024', 'aime2025']:
            return "MATH"
        elif tag == 'KodCode':
            return "HumanEval"
        elif tag == 'crossthinkqa':
            return "HotpotQA"
        else:
            return "MATH"  # 默认
```

---

## 📁 需要创建的文件

### 新文件

1. **core/workflow_code_generator.py** (新)
   - 解析<graph>和<prompt>标签
   - 动态import Python代码
   - 修复imports路径
   - 复制AFlow operator template

2. **core/online_workflow_reward_worker_v2.py** (重写)
   - 使用WorkflowCodeGenerator
   - 动态执行AFlow Workflow
   - 集成ROLL evaluators
   - 完整的reward计算

3. **scripts/prepare_training_data_v2.py** (重写)
   - 创建包含baseline workflow的training samples
   - 使用AFlow的operator descriptions
   - 格式化为ROLL可用的JSONL

4. **configs/online_training_v2.yaml** (更新)
   - 更长的response_length（需要生成完整Python代码）
   - 更新reward worker配置

### 需要集成的AFlow文件

1. **从AFlow复制**：
   - `/home/claude-user/AFlow/scripts/operators.py` → 临时执行环境
   - `/home/claude-user/AFlow/scripts/prompts/prompt.py` → baseline prompts
   - `/home/claude-user/AFlow/workspace/*/workflows/template/operator.json` → operator descriptions

---

## 🚀 实现步骤

### Phase 1: 核心重构（2-3小时）

1. ✅ **深入分析完成** - CRITICAL_REANALYSIS.md
2. ⏳ **创建WorkflowCodeGenerator**
   - XML解析（<graph>, <prompt>）
   - 动态Python代码执行
   - Import path修复
3. ⏳ **重写OnlineWorkflowRewardWorker**
   - 集成WorkflowCodeGenerator
   - 动态workflow执行
   - 保留evaluators（已实现）
4. ⏳ **重新准备训练数据**
   - 包含baseline workflow代码
   - 包含AFlow operator descriptions
   - 10,558个samples

### Phase 2: AFlow完整集成（1-2小时）

5. ⏳ **集成AFlow prompts库**
   - 复制所有固定prompts
   - 在baseline中使用
6. ⏳ **集成AFlow operators**
   - 确保所有10个operators可用
   - 测试operator调用
7. ⏳ **测试workflow执行**
   - 简单workflow测试
   - 复杂workflow测试（循环、条件）

### Phase 3: ROLL训练（1小时）

8. ⏳ **配置A100 80G环境**
   - DeepSpeed ZeRO-2
   - vLLM inference
   - 更新YAML配置
9. ⏳ **端到端测试**
   - 10-step快速测试
   - 验证完整流程
10. ⏳ **完整训练**
    - 100-1000 steps
    - 监控TensorBoard

---

## ⚠️ 关键挑战

### 1. 代码生成质量

**挑战**: Qwen3-8B生成的Python代码可能有语法错误

**解决方案**:
- 在reward计算中捕获所有异常
- 语法错误 → reward = -1.0
- 逐步训练，模型会学会生成合法代码

### 2. Response长度

**挑战**: 完整的Python代码可能很长（200-500 tokens）

**解决方案**:
- 设置`response_length: 3072`（与new仓库一致）
- Qwen3-8B可以生成这么长的代码

### 3. Import路径问题

**挑战**: 动态生成的代码import路径不对

**解决方案**:
- 在WorkflowCodeGenerator中自动修复imports
- 创建临时的operator module
- 使用Python importlib动态加载

### 4. Workflow复杂度控制

**挑战**: 模型可能生成过于复杂的workflow

**解决方案**:
- 在complexity penalty中考虑循环、条件等
- 限制最大operators数量
- 在training prompt中强调"不超过10个节点"

---

## 📊 预期效果

### 训练后Qwen3-8B将学会：

1. **简单问题** → 简单workflow
   ```python
   async def __call__(self, problem: str):
       solution = await self.custom(input=problem, instruction="")
       return solution['response'], cost
   ```

2. **复杂问题** → 复杂workflow with 循环、集成
   ```python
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

3. **代码问题** → Programmer + Test workflow
   ```python
   async def __call__(self, problem: str):
       code = await self.programmer(problem=problem)
       tested = await self.test(problem=problem, solution=code['code'], entry_point="solve")
       return tested['solution'], cost
   ```

---

## 💡 与当前实现的对比

| 维度 | 当前实现（错误） | 正确实现 |
|------|-----------------|---------|
| **Qwen输出** | XML (operators+edges+prompts) | Python代码 (graph.py+prompt.py) |
| **Response长度** | 512 tokens | 3072 tokens |
| **Workflow表示** | 简单DAG | 完整Python类 |
| **Prompts** | XML字段 | Python变量 |
| **执行方式** | 自写DAG executor | 动态import AFlow Workflow |
| **设计空间** | ~10^3 | >10^6 |
| **Baseline** | 无 | 包含简单baseline workflow |
| **Operator调用** | 固定签名 | 完全自由（for循环等） |

---

## 🎯 立即行动

我现在准备好开始完整重构。需要您确认：

1. **是否立即开始重构**？（预计3-4小时完成）
2. **Baseline workflow策略**：每个problem用简单baseline还是提供更好的起点？
3. **Response长度**：3072够吗？还是需要更长？

如果确认，我将立即开始：
1. 创建WorkflowCodeGenerator
2. 重写OnlineWorkflowRewardWorker
3. 重新准备训练数据
4. 配置A100完整环境
5. 启动训练

等待您的确认！🚀
