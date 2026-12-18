# 实验室预约 Agent：LLM 微调 + 安全接入（一体化项目）

> 业务系统基于公开课程项目 [litangdetiankong/lab-booking](https://github.com/litangdetiankong/lab-booking) 二次开发；
> 意图模型线（`ml/`）——LoRA 微调、评测体系、推理服务与三模式影子接入——为本项目新增，全部指标可在 `ml/reports/validation_table.md` 复算。

为医药检测实验室预约平台构建 LLM 意图判断助手：Qwen2.5-0.5B-Instruct + LoRA 微调（意图五分类 / 参数抽取 / Agent 轨迹三条线），
以 **legacy / shadow / local 三模式**灰度接入 FastAPI 业务系统，默认 `legacy` 时业务行为零变化。

**核心结果**（单次运行、显式分母、确定性重算）：

| 线 | 指标 | 结果 |
|---|---|---|
| 意图五分类 | 冻结 test 100 严格正确 | **82/100**，误确认 1/86，格式合规 100/100 |
| 参数抽取 | 完全匹配（valid 60） | 底座 0/60 → **47/60** |
| Agent 轨迹 | 动作正确（基线 designation） | valid 46%→58%，如实标注训练量不足 |
| 影子实测 | legacy vs model 对照 | 实拍旧规则引擎 2 起误判（含"先别提交"仍创建预约），模型判定均为安全侧 |
| 回退演练 | 模型服务关停 | 3/3 降级澄清、零新增提交 |

## 目录结构

```
├── server/                # 业务后端（FastAPI + MySQL + LangGraph 编排 + 三模式接入）
│   ├── app/agent/graph.py     # 意图路由三模式分支 + clarify_unclear + 程序层确认门槛
│   ├── app/services/intent_client.py   # 模型客户端（任意失败降级 unclear）
│   └── scripts/test_confirm_gate.py    # 确认门槛回归测试（误提交话术创建调用数 = 0）
├── web/                   # Vue 3 前端（未在本项目部署验证）
├── docs/ sql/             # RAG 制度文档与种子数据
├── ml/                    # 意图模型线（独立 venv，Python 3.11）
│   ├── run_sft.py             # 统一训练入口（长度闸门 + 监督片段校验）
│   ├── evaluate.py            # 从预测产物确定性重算验证表
│   ├── score_*.py             # 三条线评分器
│   ├── model_server.py        # FastAPI 推理服务（~100ms，lifespan 预加载）
│   ├── data/  reports/  runs/*/adapter   # 数据、报告、三个最终适配器
│   └── integration/INTEGRATION.md        # 三模式接入设计与回退演练步骤
├── start_all.ps1          # 一键启动（幂等：MySQL + model_server + 业务后端）
└── LICENSE
```

## 快速开始

### 业务后端（Python 3.13）

```powershell
cd server
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# 在 server/.env 配置（被 .gitignore 忽略，不会提交）：
#   DATABASE_URL=mysql+pymysql://root:密码@127.0.0.1:3306/lab_booking?charset=utf8mb4
#   JWT_SECRET=一段随机字符串
#   LLM_API_KEY=你的模型密钥（legacy 抽取/推荐用）
#   BOOKING_INTENT_MODE=legacy | shadow | local
# MySQL 建库：CREATE DATABASE lab_booking DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
python -m scripts.create_test_user        # admin / 123456
python -m uvicorn app.main:app --port 8000
```

### 意图模型线（Python 3.11，另开终端）

```powershell
cd ml
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt           # CUDA 12.6 环境按文件内注释安装 torch
python evaluate.py                        # 重算验证表（不重新推理）
python -m uvicorn model_server:app --port 8101
```

### 一键启动（本机已配 MySQL 时）

```powershell
.\start_all.ps1     # 幂等：端口已监听则跳过；数据目录/MySQL 路径在脚本头部可改
```

## 意图模型三模式（server/.env 的 `BOOKING_INTENT_MODE`）

| 模式 | 行为 | 用途 |
|---|---|---|
| `legacy`（默认） | 旧规则引擎唯一执行，业务行为与历史一致 | 回退基线 |
| `shadow` | 旧引擎执行 + 模型判定只写对照日志 | 灰度旁证 |
| `local` | 模型建议参与路由，不可达即降级 unclear | 接管 |

三层安全：客户端降级（超时/非法标签→unclear，绝不提交）→ 程序层确认门槛（否定话术绝不创建，回归测试断言调用数 0）→ 服务端授权/冲突/幂等校验。

## 诚实声明

训练数据含模板合成样本；全部指标为**本实验配置下的单次运行**；Agent 轨迹线按预设定记为**基线**（62 行训练量不足，差距归因见 `ml/reports/intent.md` §6.6），未宣称生产可用。完整设计与实测过程见 `ml/reports/intent.md`（含影子对照、回退演练、解码证明）。

## 环境

- 业务后端：Python 3.13 / FastAPI / SQLAlchemy / MySQL 8 / LangGraph / DeepSeek API（legacy 抽取与推荐）
- 模型线：Python 3.11 / PyTorch(CUDA 12.6) / transformers 4.57 / TRL 0.24 / PEFT 0.17，单卡 6GiB 全程可训
- 模型服务稳态延迟 ~100ms（首请求热身约 500ms）；多适配器挂载式部署，merge_and_unload 等价性已验证

## License

MIT（见 LICENSE）
