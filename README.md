# exam-chain（万维考试系统半自动化答题）

一个轻量的「本机抓取窗口文本 → 云端解析并调用大模型 → 返回答案」示例项目。

- **服务端（FastAPI）**：`/solve` 接收客户端上传的原始控件文本块，在服务端解析题型并调用 DeepSeek/OpenAI 兼容模型；提供 `/v1/chat/completions` 对话代理；包含鉴权、限流、失败封禁、IP 白名单。
- **客户端（Windows / Python）**：`client/exam_parse.py` 只负责抓取答题窗口的原始控件文本块并发给服务端，在 IDLE/控制台打印答案；不在客户端保存模型 Key 或解析逻辑。`client/chat_deepseek.py` 为纯对话客户端。
- **离线依赖**：`client/How to use/` 内含 `pywinauto 0.6.9` 源码包、`requests` 及依赖的 wheel，以及批处理安装脚本，适合新机器离线/弱网安装。
- **本地与服务器部署**：venv + systemd 一键安装、Docker Compose、直接 `uvicorn` 运行均可。

> 免责声明：本项目仅用于编程学习、UI 自动化研究与**获得授权的测试环境**。请勿在正式考试、测验或任何禁止使用辅助工具的场景中使用；使用者需自行遵守所在学校/机构的考试纪律及当地法律法规。

---

## 目录结构

```text
exam-chain-open-source/
├── README.md
├── LICENSE
├── .gitignore
├── requirements-dev.txt
├── client/
│   ├── exam_parse.py          # 本机抓取窗口文本块 → 云端 /solve → 打印答案（最小客户端）
│   ├── chat_deepseek.py       # 纯对话客户端（直连 DeepSeek）
│   ├── 自用.py                # 本机机抓取窗口文本块 → （直连 DeepSeek）→ 打印答案（最小客户端）
│   ├── requirements.txt
│   └── How to use/            # 离线依赖安装包
│       ├── 1.txt
│       ├── 2.txt
│       ├── install_pywinauto.bat
│       ├── pywinauto-0.6.9.tar.gz
│       └── python-all requests2.25.1/*.whl
├── server/
│   ├── app.py                 # FastAPI 路由、鉴权、限流
│   ├── solver.py              # 大模型调用 + 答案格式解析（无题库）
│   ├── llm_proxy.py           # OpenAI 兼容 /v1 代理
│   ├── requirements.txt
│   ├── .env.example           # 环境变量模板，无真实密钥
│   ├── install.sh             # Linux 原生安装（venv + systemd）
│   ├── Dockerfile
│   └── docker-compose.yml
├── docs/
│   └── ARCHITECTURE.md
```

---

## 架构概览

```text
Windows 客户端
  win32gui.EnumWindows 找「答题」窗口句柄
  pywinauto(backend="win32") 枚举 VB6 子控件
  读取原始控件文本块（不解析、不调用模型）
       │
       └─ POST /solve {"blocks":[...]} ──► 服务端 parse_blocks 识别题型
                                             ├─ 选择题/判断题 → ask_llm
                                             └─ 实操题 → ask_code
                                             └─ DeepSeek 返回答案
```

服务端（FastAPI）：

| 接口 | 说明 |
|---|---|
| `GET /health` | 健康检查（免鉴权） |
| `GET /whoami` | 返回请求方 IP、白名单状态（排错用） |
| `POST /solve` | 支持 `{"blocks":[...]}`（服务端解析，自动区分选择/判断/实操）或兼容 `{kind,stem,options}`；全部交给大模型 |
| `GET /stats` | 请求统计（需 token） |
| `POST /v1/chat/completions` | OpenAI 兼容对话代理，支持流式 |
| `GET /v1/models` | 模型列表 |

所有受保护接口都需要 `Authorization: Bearer <EXAM_TOKEN>`；`/solve`、`/v1` 的请求会经过 IP 白名单（可选）、每 IP 限流、失败次数封禁。

更详细的设计说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

---

## 服务端本地部署

### 方式 A：Windows / 任意系统直接跑（venv）

```powershell
cd server

# 1. 创建虚拟环境（Python 3.10+，推荐 3.12）
"C:\Program Files\Python312\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 生成配置（不要直接使用示例 token）
copy .env.example .env
notepad .env        # 修改 EXAM_TOKEN 为随机字符串；LLM_API_KEY 填你的 DeepSeek Key

# 3. 启动（app.py 会自动读取同目录 .env）
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app:app --host 127.0.0.1 --port 8000
```

验证：

```powershell
curl.exe http://127.0.0.1:8000/health
```

返回 `{"ok":true,"llm_ready":true,...}` 即可。测试解题：

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/solve" -Method Post `
  -ContentType "application/json" `
  -Headers @{ Authorization = "Bearer 你的token" } `
  -Body (@{ kind = "choice"; stem = "函数调用时所提供的参数可以是（）。"; options = @{ A = "常量"; B = "变量"; C = "以上都可以"; D = "函数" } } | ConvertTo-Json -Depth 5)
```

> 未配置 `EXAM_TOKEN` 时受保护接口返回 503，避免开源默认配置裸奔；未配置 `LLM_API_KEY` 时 `/solve` 返回 503（本项目无本地题库兜底）。

### 方式 B：Linux 一键安装（venv + systemd，不用 Docker）

```bash
cd server
sudo bash install.sh                    # 默认装到 /opt/exam-chain-server，端口 8000
# 或：sudo bash install.sh /opt/my-exam
```

脚本会检查 Python/venv、复制源码、创建虚拟环境、生成随机 `EXAM_TOKEN` 的 `.env`、注册 systemd 服务并自检。

编辑 `.env` 填 `LLM_API_KEY` 后：

```bash
sudo nano /opt/exam-chain-server/.env
sudo systemctl restart exam-chain
sudo systemctl status exam-chain
```

### 方式 C：Docker Compose

```bash
cd server
cp .env.example .env
# 编辑 .env：EXAM_TOKEN 设随机值；LLM_API_KEY 设模型 Key
docker compose up -d --build
docker compose logs -f
```

停止：`docker compose down`（`solver-data` 卷保留请求日志）。

### 方式 D：本地直接运行（不装 systemd/Docker）

```bash
cd server
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows:      .venv\Scripts\activate
pip install -r requirements.txt
# Windows: copy .env.example .env
# Linux/macOS: cp .env.example .env
# 编辑 .env 填写 EXAM_TOKEN / LLM_API_KEY
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

---

## 配置说明（server/.env）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `EXAM_TOKEN` | 示例占位符 | **必须改**。客户端调用 `/solve`、`/v1/*` 的 Bearer token |
| `LLM_API_KEY` | 空 | DeepSeek 或 OpenAI 兼容 API Key，必填；留空解题返回 503 |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容 API 基址（末尾不要带 `/chat/completions`） |
| `LLM_MODEL` | `deepseek-chat` | 模型名 |
| `LLM_TIMEOUT` | `20` | 单次模型调用超时秒 |
| `DB_PATH` | `./requests.db` | 请求日志 SQLite 路径 |
| `LOG_LEVEL` | `INFO` | 日志等级 |
| `ALLOW_IPS` | 空 | 逗号分隔 IP 白名单；留空不限制（仍受 token 保护） |
| `RATE_LIMIT` | `120` | 每 IP 每分钟最大请求数 |
| `FAIL_LIMIT` | `10` | 同一 IP 认证失败多少次后封禁 |
| `BAN_MINUTES` | `30` | 封禁时长（分钟） |
| `PROXY_DAILY_LIMIT` | `0` | 每 IP 每天 `/v1/chat/completions` 次数；0 不限 |


---

## 客户端使用（Windows）

### 1. 安装依赖

**在线安装：**

```powershell
cd client
& "C:\Program Files\Python312\python.exe" -m pip install -r requirements.txt
```

**离线/弱网安装（推荐新机器）：**

`client/How to use/` 内含离线包：

```powershell
cd "client\How to use"
# 方式一：直接运行批处理，按提示选择对应 Python
.\install_pywinauto.bat

# 方式二：手动安装
pip install pywinauto-0.6.9.tar.gz
python -m pip install --no-index --find-links "python-all requests2.25.1" requests
```

> `install_pywinauto.bat` 默认查找 `C:\Program Files\Python312\python.exe`，也支持脚本旁/上级目录的其它 Python；如果 Python 不在默认路径，可编辑脚本顶部 `PY=` 变量。
>
> 在 IDLE 中安装库后，必须**彻底退出所有 IDLE/pythonw 进程**再重开，否则 `site-packages` 不会重新加载。

### 2. 配置（环境变量或本机配置文件）

推荐环境变量（不写入源码）：

```powershell
$env:EXAM_GATEWAY_URL = "http://127.0.0.1:8000"   # 云端部署改成 http://<SERVER_IP>:8000
$env:EXAM_GATEWAY_TOKEN = "与服务端 EXAM_TOKEN 一致"
```

也可以写到本机用户目录（格式如下，不随源码分发）：

```text
%APPDATA%\exam_chain\client.json
```

```json
{"url": "http://<SERVER_IP>:8000", "token": "<与服务端 EXAM_TOKEN 一致>"}
```

环境变量优先于配置文件。客户端源码不含服务器地址、token、模型 Key。

### 3. 运行

```powershell
cd client

# 或直接放到桌面，在 IDLE 中打开后按 F5
& "C:\Program Files\Python312\python.exe" -X utf8 exam_parse.py
```

输出直接打印到 IDLE/控制台，不打开网页。需要重新取当前题目答案时再次运行脚本，或在 IDLE Shell 中调用 `solve()`。

`client/exam_parse.py` 要点：

- 目标窗口：标题 `答题`、类名 `ThunderRT6FormDC`
- 用 `win32gui.EnumWindows` 拿句柄 + `pywinauto(backend="win32")` 枚举控件（该 VB6 客户端 UIA 后端枚举不到子控件）
- 只读取原始控件文本块并上传 `POST /solve {"blocks":[...]}`，题型解析、填空/改错/编程处理全部在服务端完成
- 缺少 `requests` / `pywin32` / `pywinauto` 会给出明确提示
- 屏蔽 `pywinauto` 的 32 位/权限 `UserWarning`，避免干扰 IDLE 输出

### 纯对话客户端

```powershell
$env:DEEPSEEK_API_KEY = "sk-你的Key"
& "C:\Program Files\Python312\python.exe" -X utf8 chat_deepseek.py
# 或问一句就退出：
& "C:\Program Files\Python312\python.exe" -X utf8 chat_deepseek.py "解释一下装饰器"
```

---

## API 示例

### 健康检查

```http
GET /health
```

### 解题（全部走模型，支持原始文本块）

```http
POST /solve
Authorization: Bearer <EXAM_TOKEN>
Content-Type: application/json

{
  "blocks": [
    {"text": "函数调用时所提供的参数可以是（）。\n(A)常量\n(B)变量\n(C)以上都可以\n(D)函数", "class": "RichTextWndClass"}
  ]
}
```

返回：

```json
{"ok": true, "answer": "C", "kind": "choice", "confidence": 0.9, "source": "llm", "elapsed_ms": 700}
```

- 也可以兼容旧格式：`{"kind":"choice","stem":"...","options":{...}}`
- 实操题返回完整文本答案，不限于单个字母
- `source: "llm"`：由大模型推理得出
- 503：未配置 `LLM_API_KEY`，或模型调用失败

### OpenAI 兼容代理

```http
POST /v1/chat/completions
Authorization: Bearer <EXAM_TOKEN>
Content-Type: application/json

{
  "model": "deepseek-chat",
  "messages": [{"role": "user", "content": "你好"}],
  "stream": false
}
```

支持 `stream: true`（SSE）。`GET /v1/models` 返回服务器配置的模型。

Python SDK 示例：

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://<SERVER_IP>:8000/v1",
    api_key="<EXAM_TOKEN>",
)
resp = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": "你好"}],
)
print(resp.choices[0].message.content)
```

---

## 服务器部署（公网/云主机）

1. 上传源码：

```bash
scp -r server root@<SERVER_IP>:/opt/exam-chain-server
ssh root@<SERVER_IP>
cd /opt/exam-chain-server
```

2. 安装：

```bash
sudo bash install.sh /opt/exam-chain-server
```

3. 防火墙：阿里云轻量应用服务器在「防火墙」添加 TCP 8000，来源 `0.0.0.0/0` 或固定 IP/32；ECS 在安全组入方向放行 8000。

4. 配置模型 Key：

```bash
sudo nano /opt/exam-chain-server/.env
# LLM_API_KEY=sk-xxxx
sudo systemctl restart exam-chain
curl -s http://127.0.0.1:8000/health
```

`llm_ready` 变为 `true` 即生效。

---

## 测试

```bash
pip install -r requirements-dev.txt

python tests/test_smoke.py
python tests/test_guard.py
python tests/test_client_parse.py
python tests/bench_concurrency.py --n 5 --delay 1
python tests/test_release_clean.py
```

测试不依赖真实 DeepSeek（使用 mock/本地假模型），无需外网。

---

## 安全与开源注意事项

1. **不要提交 `.env`**、`requests.db`、`answers.jsonl`、`runtime.log`、`__pycache__/`、个人 SSH 密钥。
2. 发布前轮换曾经出现在聊天/截图/旧仓库中的 token 和 DeepSeek key；删除文件不等于旧密钥安全。
3. 公网部署建议：
   - 设置长随机 `EXAM_TOKEN`
   - 给 `/v1` 设置 `PROXY_DAILY_LIMIT` 控制成本
   - 限制 `RATE_LIMIT`，必要时设置 `ALLOW_IPS`
   - 用 Nginx/Caddy 做 HTTPS 与访问日志
4. 客户端源码中只保留环境变量/占位符，不要把个人 key 分发给其他人。
5. 开源许可证：MIT（见 `LICENSE`）。

---

## License

MIT License. 详见 [LICENSE](LICENSE)。
