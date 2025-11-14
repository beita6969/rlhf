# 📋 A100 80G训练 - 下一步操作指南

## ⚠️ 当前状态

**核心实现**: ✅ 100%完成
**训练数据**: ✅ 已生成（11,732个样本）
**配置文件**: ✅ 已更新（loss_agg_mode已修复）
**GPU状态**: ⚠️ 需要配置CUDA环境

---

## 🔧 在A100 80G上启动训练的步骤

### Step 1: 检查GPU可用性

```bash
# 检查NVIDIA驱动
nvidia-smi

# 检查PyTorch能否访问GPU
python3 -c "import torch; print(f'CUDA: {torch.cuda.is_available()}, GPUs: {torch.cuda.device_count()}')"
```

**如果CUDA不可用，需要设置**：
```bash
# 设置CUDA路径（根据您的实际CUDA安装位置调整）
export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH
export CUDA_HOME=/usr/local/cuda
export PATH=/usr/local/cuda/bin:$PATH
```

### Step 2: 设置环境变量

```bash
# 进入项目目录
cd /home/claude-user/aflow-roll-online

# 设置PYTHONPATH（重要！）
export PYTHONPATH="/home/claude-user/ROLL:/home/claude-user/aflow-roll-online:/home/claude-user/AFlow:$PYTHONPATH"

# 设置OpenAI API key
export OPENAI_API_KEY='YOUR_OPENAI_API_KEY_HERE

# 确认配置已复制到ROLL
cp configs/online_training.yaml /home/claude-user/ROLL/examples/config/
```

### Step 3: 启动训练

**方法1：从ROLL目录启动（推荐）**

```bash
cd /home/claude-user/ROLL

python examples/start_rlvr_pipeline.py \
    --config_name online_training \
    2>&1 | tee /home/claude-user/aflow-roll-online/output/training.log
```

**方法2：从项目目录启动**

```bash
cd /home/claude-user/aflow-roll-online

python scripts/train_online.py \
    --config_path configs \
    --config_name online_training
```

### Step 4: 监控训练

**打开新terminal监控TensorBoard**：
```bash
tensorboard --logdir /home/claude-user/aflow-roll-online/output/tensorboard
```

**查看日志**：
```bash
tail -f /home/claude-user/aflow-roll-online/output/logs/log_rank_DRIVER_0_1.log
```

---

## 🔑 关键配置（已正确设置）

### 训练配置
```yaml
# 模型
pretrain: Qwen/Qwen3-8B-Instruct
lora_rank: 32
lora_alpha: 32

# 关键参数（V2）
response_length: 3072  # 支持完整Python代码
prompt_length: 3072

# GRPO配置
max_steps: 10  # 快速测试
rollout_batch_size: 4
num_return_sequences_in_group: 2
adv_estimator: "grpo"

# Reward Worker（V2）
rewards:
  workflow_online:
    worker_cls: "core.online_workflow_reward_worker_v2.OnlineWorkflowRewardWorker"

# 数据路径（V2）
actor_train:
  data_args:
    file_name:
      - data_v2/train_data.jsonl  # 10,558个样本

# 已修复
loss_agg_mode: "seq-mean-token-sum"  # ✓ 正确格式
```

### A100 80G配置
```yaml
# GPU配置
num_gpus_per_node: 1

# DeepSpeed ZeRO-2（适合80GB）
actor_train:
  strategy_args:
    strategy_name: deepspeed_train
    strategy_config:
      zero_optimization:
        stage: 2  # ZeRO-2
        cpu_offload: false  # 80GB不需要offload

# vLLM inference
actor_infer:
  strategy_args:
    strategy_name: vllm
    vllm_config:
      gpu_memory_utilization: 0.85
```

---

## 💡 预期训练过程

### 初始化阶段（~1-2分钟）
1. Ray集群初始化
2. 加载Qwen3-8B-Instruct模型（~8B参数）
3. 应用LoRA adapters
4. 加载训练数据（10,558个样本）
5. 初始化reward workers

### 训练循环（每step ~1-2分钟）

**Step 1-10**（GRPO迭代）：
```
对每个step:
  1. Actor生成（Qwen3-8B）
     - 采样4个problems
     - 每个生成2个workflow代码（Python）
     - Total: 8个workflows

  2. Reward计算（我们的V2 worker）
     - 解析Python代码
     - 动态import Workflow类
     - 执行（用gpt-4o-mini）
     - 评估结果（6种evaluators）
     - 计算reward

  3. GRPO更新
     - 计算advantages
     - 更新policy参数

  4. 日志和保存
     - TensorBoard metrics
     - Checkpoints（每5步）
```

### 预期输出

**成功启动会看到**：
```
[YYYY-MM-DD HH:MM:SS] [rlvr_pipeline.py] [INFO] Pipeline initialized
[YYYY-MM-DD HH:MM:SS] [actor_worker.py] [INFO] Actor worker initialized
[YYYY-MM-DD HH:MM:SS] [reward_worker.py] [INFO] Reward worker initialized
[YYYY-MM-DD HH:MM:SS] [rlvr_pipeline.py] [INFO] Starting training...
[YYYY-MM-DD HH:MM:SS] [rlvr_pipeline.py] [INFO] Step 1/10
```

---

## 🐛 可能的问题和解决方案

### 问题1: GPU不可用

**症状**: `CUDA available: False`

**解决**:
```bash
# 检查NVIDIA驱动
nvidia-smi

# 设置CUDA环境变量
export LD_LIBRARY_PATH=/usr/local/cuda/lib64:$LD_LIBRARY_PATH
export CUDA_HOME=/usr/local/cuda

# 重新安装PyTorch（如果需要）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### 问题2: 模块导入错误

**症状**: `ModuleNotFoundError: No module named 'roll'` 或 `core`

**解决**:
```bash
# 确保PYTHONPATH正确
export PYTHONPATH="/home/claude-user/ROLL:/home/claude-user/aflow-roll-online:/home/claude-user/AFlow:$PYTHONPATH"

# 或者在当前shell永久设置
echo 'export PYTHONPATH="/home/claude-user/ROLL:/home/claude-user/aflow-roll-online:/home/claude-user/AFlow:$PYTHONPATH"' >> ~/.bashrc
source ~/.bashrc
```

### 问题3: vLLM初始化失败

**症状**: vLLM相关错误

**解决**: 配置文件已设置为使用vLLM，如果有问题可以改用Megatron：
```yaml
# 在configs/online_training.yaml中修改
actor_infer:
  strategy_args:
    strategy_name: megatron_infer  # 而非vllm
```

### 问题4: 内存不足

**症状**: OOM错误

**解决**: 减小batch size：
```yaml
rollout_batch_size: 2  # 从4改为2
num_return_sequences_in_group: 1  # 从2改为1
```

---

## 📊 监控训练

### TensorBoard

```bash
# 新terminal
tensorboard --logdir /home/claude-user/aflow-roll-online/output/tensorboard/qwen3-8b-aflow-online-grpo

# 浏览器访问
http://localhost:6006
```

**关键指标**：
- `reward_mean` - 平均reward（应该逐步上升）
- `scores` - 准确率（0-1）
- `loss/actor` - Actor loss
- `loss/value` - Value loss

### 日志文件

```bash
# 实时查看
tail -f output/logs/log_rank_DRIVER_0_1.log

# 搜索关键信息
grep "Step" output/logs/log_rank_DRIVER_0_1.log
grep "reward" output/logs/log_rank_DRIVER_0_1.log
```

---

## 💰 成本估算

**10 steps测试**：
- Workflow执行（gpt-4o-mini）: ~$3-4
- LLM Judge额外成本: ~$0.5-1
- GPU成本（A100 80G @$2/hour）: ~$0.5
- **总计**: ~$4-5

**100 steps**：
- API: ~$40
- GPU: ~$10
- **总计**: ~$50

---

## 🎯 预期结果

**训练后Qwen3-8B将学会**：

1. **生成简单workflow**（简单问题）
   ```python
   async def __call__(self, problem: str):
       solution = await self.custom(input=problem, instruction="")
       return solution['response'], cost
   ```

2. **生成复杂workflow**（复杂问题）
   ```python
   async def __call__(self, problem: str):
       solutions = []
       for i in range(3):
           sol = await self.custom(input=problem, instruction=prompt_custom.THINK_PROMPT)
           solutions.append(sol['response'])
       final = await self.sc_ensemble(solutions=solutions, problem=problem)
       return final['response'], cost
   ```

3. **使用review-revise循环**
   ```python
   review = await self.review(problem=problem, solution=candidate)
   if not review['review_result']:
       candidate = await self.revise(problem=problem, solution=candidate, feedback=review['feedback'])
   ```

---

## 📞 获取帮助

**遇到问题？查看文档**：
1. `COMPLETE_V2_SUMMARY.md` - 完整总结
2. `V2_READY_TO_TRAIN.md` - 训练就绪指南
3. `SESSION_HANDOFF.md` - 完整上下文

**检查配置**：
- 配置文件：`configs/online_training.yaml`
- ROLL配置：`/home/claude-user/ROLL/examples/config/online_training.yaml`
- 训练数据：`data_v2/train_data.jsonl`（10,558个样本）

---

## 🎉 总结

**系统已100%完成**！

核心组件全部就绪：
- ✅ WorkflowCodeGenerator
- ✅ OnlineWorkflowRewardWorker_v2
- ✅ 训练数据（11,732个样本）
- ✅ 配置文件（已修复）

**下一步**：
1. 配置GPU环境（设置CUDA路径）
2. 设置环境变量（PYTHONPATH, API key）
3. 启动训练
4. 监控TensorBoard和日志

**准备在A100 80G上开始训练！** 🚀
