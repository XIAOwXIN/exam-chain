# 项目架构

## 1. 总览

本项目无本地题库，所有客观题和实操题均由服务端调用大模型完成；客户端只负责抓取窗口控制台文本并提交，不在客户端解析题目、不保存模型 Key。

```
用户机（Windows）
┌───────────────────────────────────────────────┐
│ client/exam_parse.py                          │
│                                               │
│  win32gui.EnumWindows → 获取「答题」窗口句柄    │
│  pywinauto(backend="win32")                   │
│    └─ descendants() 枚举 VB6 子控件            │
│         └─ 读取所有非空控件文本块               │
│                                               │
│  配置：环境变量 EXAM_GATEWAY_URL/TOKEN          │
│       或 %APPDATA%\exam_chain\client.json      │
│                                               │
│  POST /solve {"blocks":[...]}                  │
│  打印返回的 answer 到 IDLE/控制台               │
└───────────────┬───────────────────────────────┘
                │ HTTP
                ▼
服务器（FastAPI / uvicorn）
┌───────────────────────────────────────────────┐
│ server/app.py                                 │
│  ├─ /health      健康检查（免鉴权）             │
│  ├─ /whoami      返回请求方 IP / 白名单状态     │
│  ├─ /solve       接收 blocks 或 kind/stem/options│
│  ├─ /stats       请求统计                       │
│  └─ llm_proxy.py                                │
│       ├─ /v1/chat/completions   OpenAI 兼容     │
│       └─ /v1/models                             │
│                                               │
│ 访问控制 require_auth → guard：                 │
│   IP 白名单 / 失败封禁 / 每 IP 限流             │
│                                               │
│ solver.py                                     │
│   parse_blocks（选择/判断/实操识别）            │
│   ask_llm（选择题/判断题，低温度，解析答案格式）│
│   ask_code（实操题，返回填空/改错/完整代码）      │
│   solve_question（按题型路由）                  │
└───────────────┬───────────────────────────────┘
                │ HTTPS
                ▼
     DeepSeek / OpenAI 兼容模型服务
```

## 2. 关键设计

| 决策 | 原因 |
|---|---|
| 客户端用 `backend="win32"` + `hwnd` | 目标 VB6 客户端 UIA 枚举子控件返回 0，win32 后端可读到子控件 |
| 客户端只上传原始 blocks | 解析逻辑和模型 Key 都集中在服务端，客户端源码最小化、不暴露实现细节和密钥 |
| 服务端 `parse_blocks()` | 识别实操题特征、`(A)(B)` 选择题、中文陈述判断题；统一处理 `\r` 换行 |
| 无本地题库 | 按项目需求移除题库匹配，`/solve` 直接交给大模型 |
| `/solve` 使用同步 `def` | 内部 `requests.post` 是阻塞 IO；FastAPI 会放到线程池，避免一个慢模型请求阻塞所有事件循环 |
| 实操题服务端 `ask_code()` | `/solve` 客观题仅输出答案字母（max_tokens=8）；实操题需要完整答案（填空/改错/代码），最多 1800 tokens |
| OpenAI 兼容 `/v1` 代理 | 让 ChatBox、SDK、脚本等任意客户端复用服务器端模型 Key，不暴露真实 API Key |
| 访问控制三件套 | 公网部署时即使防火墙放开 0.0.0.0/0，仍有 token + 限流 + 失败封禁 |
| 原生 venv/systemd 安装 | 1Mbps 小带宽云主机拉 Docker 镜像代价高，Python 直接跑占用 ~34MB 内存 |
| 客户端带离线依赖包 | `client/How to use/` 提供 pywinauto 0.6.9 源码包、requests 及依赖 wheel 与安装批处理，方便新机器离线安装 |

## 3. 请求时序（/solve）

1. 客户端读窗口，得到原始控件文本块 `blocks`
2. `POST /solve {"blocks":[...]}` + `Authorization: Bearer <token>`
3. `require_auth()`：guard 限流/白名单/封禁 → check_auth
4. `solver.parse_blocks()` 解析得到 `kind/stem/options`
5. 检查 `LLM_API_KEY`；未配置返回 503
6. `solver.solve_question()`：
   - `choice`/`judge` → `ask_llm()`，返回答案字母或 正确/错误
   - `code` → `ask_code()`，返回完整答案文本
7. 返回 `{"ok":true,"answer":...,"kind":...}`，写入 SQLite 请求日志

## 4. 客户端行为

- 只支持单次运行：读取当前「答题」窗口文本块，请求 `/solve`，打印答案；不生成网页、不打开浏览器
- 缺少依赖时输出 `没有安装：<名称>`，不再误报“没读到题目”
- 使用 `warnings.catch_warnings()` 屏蔽 pywinauto 的 32 位/权限警告
- 无本地题库、无模型直连

## 5. 并发与性能

- 服务端 `workers=1`，`/solve` 为同步 `def`，FastAPI 把它放进线程池处理阻塞的 `requests.post`
- `llm_proxy.py` 的 `/v1/chat/completions` 为 `async def`（需 `await request.body()`），转发调用包在 `run_in_threadpool`
- 实测（本地测试脚本）：5 并发模拟模型延迟正常并行返回
- 服务常驻内存约 34~40MB（1GiB 云主机足够）

## 6. 数据与目录

服务器运行目录（原生安装默认 `/opt/exam-chain-server`）：

```text
app.py            FastAPI 入口
solver.py         窗口文本解析 + 模型调用与答案解析
llm_proxy.py      OpenAI 兼容代理
.env              运行时配置（不提交）
data/requests.db  SQLite 请求日志
venv/             Python 虚拟环境
```

客户端运行时不再生成 `answers.jsonl` 或网页文件；配置在用户目录 `%APPDATA%\exam_chain\client.json` 或环境变量中。

## 7. 安全设计

- `.env` 只存在于部署环境，仓库仅保留 `.env.example`
- `EXAM_TOKEN` 未配置/示例值时，受保护接口拒绝请求（503），避免默认无鉴权
- 失败认证累计达到 `FAIL_LIMIT` 封禁 `BAN_MINUTES` 分钟
- 每 IP 每分钟请求数限制 `RATE_LIMIT`
- 可选 `ALLOW_IPS` 白名单
- 模型 Key 只存在服务端；客户端源码不含服务器地址、token、模型 Key
- 开源发布前执行测试 `tests/test_release_clean.py` 检查密钥/真实 IP/日志残留
