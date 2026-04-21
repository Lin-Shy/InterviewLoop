# InterviewLoop

`InterviewLoop` 是一个基于大模型的命令行模拟面试工具。  
它会自动扮演两方角色：
- 面试官 A：基于简历持续追问
- 候选人 B：基于简历与补充材料回答

适合用来做面试演练、问题打磨、简历项目复盘。

## 功能特点

- 双角色自动多轮对话（支持流式输出）
- 从本地材料读取上下文（`PDF / Markdown / TXT`，支持递归读取子目录）
- 支持中途输入 `quit` 结束
- 达到默认轮数后可继续追加轮次
- 内置上下文裁剪与重试逻辑，降低超长对话失败概率

## 环境要求

- Python 3.10+
- 可用的 OpenAI 兼容接口（官方或代理）

## 安装依赖

```bash
pip install -r requirements.txt
```

## 配置环境变量

项目支持 `.env`（已提供 `.env.example`）：

```env
OPENAI_API_KEY=sk-your-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
INTERVIEW_ROLE=agent_algorithm
INTERVIEW_ROLE_DESCRIPTION=
INTERVIEW_ROLE_DESCRIPTION_FILE=
INTERVIEW_MAX_ROUNDS=10
INTERVIEW_CONTINUE_ROUNDS=3
```

可选高级参数：

- `INTERVIEWER_MODEL`：面试官模型（默认回退到 `OPENAI_MODEL`）
- `INTERVIEWEE_MODEL`：候选人模型（默认回退到 `OPENAI_MODEL`）
- `INTERVIEWER_TEMPERATURE`：面试官温度（默认 `0.5`）
- `INTERVIEWEE_TEMPERATURE`：候选人温度（默认 `0.7`）
- `MODEL_CONTEXT_LIMIT`：上下文 token 预算（默认 `120000`）
- `OPENAI_TIMEOUT`：接口超时秒数（默认 `120`）

岗位配置（默认仍为 Agent 算法岗）：

- `INTERVIEW_ROLE=agent_algorithm`：Agent 算法
- `INTERVIEW_ROLE=frontend_dev`：前端开发
- `INTERVIEW_ROLE=backend_dev`：后端开发
- `INTERVIEW_ROLE=llm_pretraining`：大模型预训练
- `INTERVIEW_ROLE=reinforcement_learning`：强化学习

说明：
- 不同岗位会自动切换不同的面试官/候选人系统提示词（prompt），并从不同岗位目录下的文件加载。
- 如果你设置的是一个新的自定义岗位（例如 `INTERVIEW_ROLE=ios_dev`），且本地不存在该岗位 prompt：
  - 提供 `INTERVIEW_ROLE_DESCRIPTION`（文本描述）或 `INTERVIEW_ROLE_DESCRIPTION_FILE`（描述文件路径）；
  - 程序会调用 LLM，参考 `job2prompt.md` 自动生成该岗位的 `interviewer/interviewee` prompt 并写入文件。

## 准备材料

把输入材料放到以下目录：

- `data/resume/`：候选人简历（至少 1 份）
- `data/interviewee_contexts/`：候选人补充材料（项目细节、备忘录等）

支持文件类型：`.pdf`、`.md`、`.txt`
读取方式：会递归扫描目录及其子目录中的上述文件。

## 启动方式

```bash
python main.py
```

运行后会开始自动面试轮次。过程中你可以：

- 输入 `quit`：结束面试
- 到达最大轮次后输入 `y`：按默认轮数继续
- 输入正整数：自定义追加轮数

## 项目结构

```text
InterviewLoop/
├─ main.py                      # 主入口：对话循环与交互控制
├─ requirements.txt
├─ .env.example
├─ prompts/
│  ├─ interviewer.py            # 面试官 prompt 读取入口
│  ├─ interviewee.py            # 候选人 prompt 读取入口
│  ├─ prompt_store.py           # prompt 文件读写
│  ├─ prompt_generator.py       # 缺失岗位 prompt 自动生成
│  ├─ roles.py                  # 岗位解析、别名与 slug 规则
│  └─ role_prompts/             # 按岗位拆分存放 prompt（每个岗位一个目录）
│     ├─ agent_algorithm/
│     │  ├─ interviewer.md
│     │  └─ interviewee.md
│     └─ ...
├─ utils/
│  ├─ file_parser.py            # 文档解析与文本清洗
│  └─ llm_client.py             # LLM 流式调用、重试与上下文裁剪
└─ data/
   ├─ resume/
   └─ interviewee_contexts/
```

## 常见问题

1. 启动时报 `OPENAI_API_KEY` 缺失  
请检查是否设置了环境变量，或项目根目录是否存在有效 `.env` 文件。

2. 没读取到简历  
确认 `data/resume/` 下存在可解析的 `.pdf/.md/.txt` 文件。

3. 输出出现乱码（Windows）  
可以先执行 `chcp 65001` 再运行程序，确保终端为 UTF-8 代码页。

4. 如何切换面试岗位  
在 `.env` 中修改 `INTERVIEW_ROLE`，或在启动前设置同名环境变量（未设置时默认 `agent_algorithm`）。

5. 自定义岗位无法启动  
如果该岗位没有现成 prompt，请补充 `INTERVIEW_ROLE_DESCRIPTION` 或 `INTERVIEW_ROLE_DESCRIPTION_FILE`，程序会自动生成并落盘。

## 说明

当前项目主要面向命令行使用场景，后续如需扩展 Web UI 或保存完整面试记录，可在此基础上继续演进。
