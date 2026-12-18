# booking-agent-ml —— 实验室预约 Agent：微调、评测与推理服务

为实验室预约业务系统（仓库根目录的 `server/`，基于课程项目二次开发）训练并部署一个本地小模型意图判断器：
Qwen2.5-0.5B-Instruct + LoRA，意图五分类 / 参数抽取 / Agent 轨迹三条线，配套独立 FastAPI 推理服务与确定性重算的验证表。

**核心结果**（全部可在盘上产物中复算，见 `reports/validation_table.md`）：

| 线 | 指标 | 结果 |
|---|---|---|
| 意图五分类 | 冻结 test 100 严格正确 | **82/100**，误确认 1/86，格式合规 100/100 |
| 参数抽取 | 完全匹配（valid 60） | 底座 0/60 → **47/60** |
| Agent 轨迹 | 动作正确（基线 designation） | valid 46%→58%，如实标注训练量不足 |

## 目录结构

```
├── make_booking.py / expand_v1.py / export_v1.py   # 意图数据：手工标注 + 模板合成 → 防泄漏分组导出
├── make_slots.py                                    # 参数抽取数据构建
├── run_sft.py            # 统一训练入口（check/train/predict 三模式 + 长度闸门 + 监督片段校验）
├── score_booking.py / score_slots.py / score_agent.py   # 三条线评分器（四类错误口径）
├── evaluate.py           # 从盘上预测产物确定性重算验证表（不重新推理）
├── build_trajectories.py / convert_trajectories.py      # Agent 线：20 条示范轨迹 → SFT 行拆分
├── model_server.py       # FastAPI 推理服务（lifespan 预加载，max_new_tokens=8）
├── data/                 # v1（意图）/ slots / agent（轨迹）/ demo 全部数据
├── reports/              # intent.md（总报告）、validation_table.md、演示与简历材料
├── integration/          # 三模式接入草案（shadow 演示与回退演练步骤）
└── runs/                 # 训练产物（已 gitignore；三个最终适配器已随仓发布）
    └── v3-full/adapter · slots-v2/adapter · agent-v1/adapter
```

## 快速开始

```powershell
# 1) 环境（Python 3.11；CUDA 12.6 环境按 requirements.txt 注释装 torch）
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) 数据已随仓（data/），可直接训练复现
python run_sft.py check --data data/v1/train.jsonl --out runs/repro-check --length 256
python run_sft.py train --data data/v1/train.jsonl --out runs/repro-v3 --length 256

# 3) 评测（对冻结 test 的预测文件重算，不重新推理）
python evaluate.py

# 4) 推理服务（默认加载意图适配器）
python -m uvicorn model_server:app --host 127.0.0.1 --port 8101
# 冒烟：POST /intent {"stage":"awaiting_confirm", ...} → {"intent": "...", "model_version": "intent-v3"}
```

业务系统侧的三模式接入（legacy/shadow/local）见 `integration/INTEGRATION.md` 与仓库根目录 `server/app/agent/graph.py`。

## 设计要点

- **评测纪律**：多家族防泄漏分组（同源改写整族同集）、test 100 冻结一次性、指标定义只在评分器中存在一份（evaluate.py 直接 import 评分器函数重算）；
- **训练闸门**：completion-only loss、训练前监督片段首例校验、长度闸门（超限即拒绝训练）、Agent 线解码证明输入不含未来工具结果；
- **接入安全**：模型输出只是建议层——客户端降级（超时/非法标签→unclear）、程序层确认门槛（否定话术绝不创建）、服务端授权/冲突/幂等兜底；影子模式实测抓到旧规则引擎 2 起误判（详见 reports/intent.md §6.5）；
- **诚实声明**：训练数据含模板合成样本；全部指标为本实验配置下的**单次运行**；Agent 线按预设定记为基线，未宣称生产可用。

## 环境说明

训练在 Windows + RTX 显卡（6GiB）+ CUDA 12.6 完成全程无 API 依赖（离线 HuggingFace 缓存）；
推理服务加载 intent-v3 适配器稳态延迟约 100ms（首请求含热身约 500ms）。
