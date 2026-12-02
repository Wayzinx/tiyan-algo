SECTIONS = [
    dict(
        id="fs-ai-streaming-ui", course="fullstack", order=1,
        title="AI 原生前端交互：SSE 流式输出、工具可视化与 HITL",
        summary="React/TS 做流式对话、工具调用可视化与人工确认中断恢复。",
        md=r"""### 一句话与核心概念
AI 原生前端不是给普通聊天框接一个接口，而是把非确定、多阶段、可中断的 Agent 执行过程映射成稳定可控的界面状态机。一次用户提问背后可能经历思考、连续多次工具调用、外部检索引用、高风险操作暂停审批（HITL），最后才输出结构化回答。如果前端只把流式文本不断拼接到字符串里，很快就会在乱码、页面卡顿、停止无效、重复审批和租户鉴权上集体翻车。

全栈工程师做 AI 前端要同时掌控协议层、状态层和渲染层：协议层解决带鉴权 POST 的 SSE 分帧、UTF-8 拆包与取消传播；状态层把事件流归约为明确的消息与工具生命周期；渲染层解决高频 token 更新下的 Markdown 增量解析、代码高亮防抖和智能吸底滚动。面试里讲清楚这三层，就能明显区分“调通 Demo”和“交付生产工作台”。

### 原理：fetch 流式读取、SSE 帧组装与前端状态机
浏览器原生的 `EventSource` 虽然自带重连和分帧，但在生产 AI 场景有三道硬伤：只支持 GET，无法在请求体里携带长对话历史、附件与结构化参数；不能自定义 `Authorization: Bearer` 或 `X-Tenant-Id` 请求头，把 token 放 URL 查询串会泄漏到代理和访问日志；断网自动重连可能重复触发非幂等的模型与写工具调用。因此生产前端普遍采用 `fetch` + `response.body.getReader()` 自行消费 SSE 流。

网络传输按 TCP 分片到达，一次 `reader.read()` 返回的 `Uint8Array` 既可能把一个多 byte 的中文 UTF-8 字符从中间劈开，也可能把一条 `data: {...}\n\n` 事件拆在两个 chunk 里，或把五条事件粘在同一个 chunk 里。所以解码必须开启 `new TextDecoder("utf-8", { stream: true })`，并维护持久化的行缓冲 `buffer`，严格按 `\n\n` 切分完整事件，再按行解析 `event:`、`id:`、`data:` 字段。

为了同时支撑文本、工具、引用和人工审批，后端应输出类型化事件协议，例如 `run_started`、`text_delta`、`tool_call_start`、`tool_call_delta`、`tool_result`、`citation`、`approval_required`、`run_completed`、`error`。前端用纯函数 reducer 把事件流映射到确定性状态机：`idle -> streaming -> awaiting_approval -> resuming -> completed | aborted | error`。这样每条消息由多个有序 block（文本块、工具卡片、引用集合、审批卡片）组成，状态变化可回放、可单测。

### 工程实现：流式解析、取消传播、增量渲染与 HITL 恢复
核心流式消费器要同时处理 `AbortController` 取消、帧缓存和按帧合批刷新，避免模型每秒吐出 80 个 token 时触发 80 次 React 全树重渲染：

```ts
type AgentEvent =
  | { type: "text_delta"; delta: string }
  | { type: "tool_start"; callId: string; name: string; args: unknown }
  | { type: "tool_result"; callId: string; ok: boolean; latencyMs: number; preview: string }
  | { type: "approval_required"; runId: string; interruptId: string; action: string }
  | { type: "done" };

export async function streamAgentRun(
  url: string, body: unknown, token: string, signal: AbortSignal,
  onEvent: (ev: AgentEvent) => void,
) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    const frames = buf.split("\n\n");
    buf = frames.pop() ?? "";
    for (const f of frames) {
      const raw = f.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("\n");
      if (!raw || raw === "[DONE]") continue;
      onEvent(JSON.parse(raw) as AgentEvent);
    }
  }
}
```

渲染性能优化靠两招：第一，用 `requestAnimationFrame` 把高频 `text_delta` 合批写入 React state，将渲染频率封顶在 60fps；第二，Markdown 渲染按块拆分，把已闭合的段落、表格、代码块通过 `React.memo` 缓存，只对最后一个仍在增长的尾部块增量解析，并在未闭合的三反引号处临时补齐闭合符防止闪烁。滚动条实现“智能吸底”：监听容器滚动计算 `scrollHeight - scrollTop - clientHeight < 64` 维护 `stickToBottom`，用户主动上滚看历史时暂停自动滚动，并显示“回到底部”按钮。

取消操作必须是双端协同：前端调用 `abortController.abort()` 释放本地流后，同时发一个轻量 `POST /runs/{runId}/cancel`（可用 `keepalive: true` 兼容页面关闭）。因为中间代理或缓冲层可能延迟感知连接关闭，显式取消才能立刻中止服务端 LLM 生成和慢工具执行，避免继续扣费。

工具可视化与 HITL 闭环方面：每个 `tool_call` 卡片展示状态徽章（`pending / running / success / error`）、耗时、可折叠入参和脱敏结果，引用角标 `[1]` 绑定 `chunk_id` 点击弹出原文抽屉。当后端触发高风险操作（如执行 SQL 写操作或发起变更单）时，下发 `approval_required` 事件并安全结束当前流，在 Checkpoint 保存断点。前端渲染审批卡片（展示动作、参数 diff、风险说明），用户点击“同意/修改参数/拒绝”后，前端携带 `Idempotency-Key` 和 `interruptId` 调用 `POST /runs/{runId}/resume`，开启下一段 SSE 流续跑剩余步骤。多租户场景下，严禁把模型密钥放进前端构建产物，统一通过 BFF 的 `HttpOnly` Cookie 或短时 JWT 完成租户隔离鉴权。

### 生产落地：方案、踩坑与排查
问题一：流式输出偶发中文乱码（`U+FFFD` 替换符）或 `JSON.parse` 报语法错。原因多是 `decoder.decode(value)` 漏传 `{ stream: true }`，或假设一次 `read()` 等于完整一帧。定位抓取原始分片日志核对 `\n\n` 边界；解决方式是开启流式解码、维护帧缓冲并忽略 `: ping` 心跳注释。

问题二：输出长代码或大表格时页面掉帧卡死，且上滚历史会被拉回底部。原因是每到一 token 就全量重解析 Markdown 并无条件 `scrollIntoView`。用 Performance 面板看长任务火焰图定位后，改为分块 memo、按帧合批写入与条件吸底滚动。

问题三：用户点击“停止”或关闭页面后，后台仍在扣 token 甚至跑完写工具。原因是只做本地 `abort()` 未通知服务端，或后端未在循环内检查取消标记。解决方式是双端协同：前端补 `POST /runs/{runId}/cancel`，后端每步模型/工具前检查断开与取消位。

问题四：双击 HITL “同意”导致写工具重复执行，或审批期间连接挂死超时。原因是恢复接口缺幂等键与状态 CAS，或审批期间错误挂死原 SSE 连接。解决方式是进入 `awaiting_approval` 先收尾首段流，恢复时带 `Idempotency-Key` 做原子校验并前端防抖锁定按钮。

### 取舍与对比
| 方案 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| 原生 `EventSource` | 浏览器内置分帧和自动重连，代码极少 | 仅支持 GET、无法自定义鉴权 Header、重连易重复触发 | 公开只读通知流，不适合多租户 AI 对话 |
| `fetch` + `ReadableStream` 自定义 SSE | 支持 POST 大请求体、Bearer 鉴权、精确取消与自定义事件 | 需自己写分帧、重试与状态归约 | 需要复杂工具卡片、引用与 HITL 的生产工作台 |
| WebSocket 全双工 | 单连接支持双向实时交互，延迟极低 | 状态连接扩容、鉴权、断线重连和代理配置更重 | 语音实时通话、多端协同画布 |
| Vercel AI SDK (`useChat`) | 开箱即用流式状态、工具渲染与多模型适配，研发快 | 协议和生命周期受框架约定约束，深度 HITL 需二开 | 快速上线标准对话与轻量工具应用 |

工程取舍原则是：纯标准问答和轻量工具调用可以直接用 Vercel AI SDK 提速；一旦涉及多租户复杂权限、长任务断线续连、可编辑参数审批卡片和细粒度观测埋点，采用基于 `fetch` SSE 的自研类型化事件协议更可控，也不受第三方前端 SDK 版本耦合。

### 结合项目怎么讲
可以围绕“企业 AI 研发与运营工作台前端重构”来讲。背景：早期用轮询和简单流式拼接做原型，遇到长回答卡顿、停止无效、工具调用像黑盒、写操作不敢开放等问题。方案：我用 React + TypeScript 设计了基于 `fetch` SSE 的类型化事件协议与 reducer 状态机，拆出文本块、工具执行卡片、引用抽屉和 HITL 审批卡片；用 `TextDecoder(stream:true)` 帧缓冲、`requestAnimationFrame` 合批更新和分块 Markdown memo 解决掉帧，加上智能吸底与双端取消传播；高风险操作改为断点收尾流 + `Idempotency-Key` 恢复流。结果：长回复渲染帧率稳定在 55+ FPS，乱码和重复审批降为零，用户首字感知和工具排障效率明显提升。反思：AI 前端的难点不在样式动画，而在把异步分布式执行过程翻译成确定、可中断、可恢复的用户交互契约。""",
        points=[
            "生产 AI 流式前端优先用 fetch + ReadableStream 而非 EventSource，以支持 POST 请求体、自定义鉴权头和精确取消。",
            "SSE 解析必须开启 TextDecoder stream 模式并维护帧缓冲，防止 UTF-8 多 byte 字符或 JSON 帧跨 chunk 损坏。",
            "通过事件状态机 + rAF 合批 + 分块 Markdown memo + 条件吸底滚动，解决高频 token 流卡顿与滚动劫持。",
            "停止生成需要客户端 abort 与服务端 cancel 接口双端联动，才能真正止损 LLM token 与慢工具执行。",
            "HITL 审批应先收尾当前流并持久化断点，用户确认后携带幂等键与 interruptId 发起恢复流，杜绝重复执行。",
        ],
        drill=[
            dict(level="基础", q="为什么生产 AI 对话前端一般不用原生 EventSource 而改用 fetch 读取 SSE？", a="原生 EventSource 只支持 GET 请求，无法在请求体中传递长上下文、结构化参数或附件，且不能自定义 Authorization 和租户 Header，把凭证拼在 URL 里会造成日志泄漏。此外它的自动重连机制在 AI 场景可能重复触发计费模型或写工具调用。使用 fetch 配合 ReadableStream 可以完全控制请求方法、鉴权头、AbortController 取消以及自定义重连退避策略。"),
            dict(level="原理", q="用 ReadableStream 解析 SSE 时，为什么容易出现中文乱码或 JSON 解析报错？", a="因为网络层是按任意长度的 TCP 分片交付数据的，单个中文字符占多个 UTF-8 编码单位，可能被切在两个 chunk 之间；同样一条 SSE 的 data 行和双换行分隔符也可能被拆散或与多条事件粘包。如果不给 TextDecoder 传 stream:true，跨片解码就会产出替换符乱码；不维护持久行缓冲而直接按单次 chunk 去 JSON.parse，就必然在边界处报语法错误。"),
            dict(level="实现", q="长篇流式 Markdown 输出为什么会卡顿，前端怎么优化？", a="卡顿主要来自两方面：一是每来一个 token 就触发 React 重渲染并全量重解析整篇 Markdown 和所有代码块高亮，复杂度随文本长度平方级增长；二是频繁触发布局计算和强制滚动。优化做法是用 requestAnimationFrame 对高频 delta 做合批提交，把已经闭合的历史段落和代码块拆成独立组件做 memo 缓存，只增量解析最后一个活跃块，并采用接近底部才跟随的条件吸底滚动。"),
            dict(level="落地", q="前端如何设计 HITL 人工确认卡片的交互与断线恢复？", a="当服务端执行到高风险工具前，先将状态落库为 awaiting_approval，向前端下发包含 runId、interruptId、操作摘要和参数 diff 的事件，并正常结束这段 SSE 流，不要挂死连接等待人工操作。前端展示可审批或可编辑参数的卡片；用户点击确认后按钮立即锁定，携带 Idempotency-Key 和 interruptId 请求 resume 接口开启新的 SSE 流继续后续步骤，即便期间刷新页面也能按 runId 拉取待审批状态恢复界面。"),
            dict(level="排查", q="线上用户反馈点击“停止生成”后前端停了，但后台还在扣费甚至把工具跑完了，怎么排查？", a="先比对前端触发 abort 的时间戳与服务端该 runId 的 trace 日志，检查后端是否收到了断开事件或显式取消请求。常见问题是前端只调了 AbortController.abort()，而反向代理或网关缓冲延迟了连接关闭传递，且后端循环只在 HTTP 层捕获异常却没在每步 LLM/工具调用前检查取消信号。排查后应补齐独立 cancel 接口，并把取消状态写入共享存储供执行循环轮询或监听。"),
            dict(level="取舍", q="直接采用 Vercel AI SDK 和自研 fetch SSE 协议怎么取舍？", a="Vercel AI SDK 封装了流式解析、消息列表管理、工具调用状态和主流模型适配，适合快速验证标准聊天和轻量工具产品，能省去大量样板代码。但如果项目需要多租户自定义鉴权、复杂可编辑 HITL 审批流、断线续传回放以及严格的前后端契约版本控制，自研一层轻量类型化 SSE 协议配合独立状态机更透明，排障直接且没有第三方框架升级的破坏性风险。"),
            dict(level="设计", q="如果要做一个多租户 AI 工作台前端，你会怎么设计前后端通信、鉴权和异常降级？", a="鉴权上采用 BFF 颁发的 HttpOnly Cookie 或短时 JWT，所有模型密钥和下游凭证留在服务端，绝不下发到浏览器。通信上用 POST fetch SSE 走统一类型化事件协议，每条事件带 seq 序号和 runId，支持断线后按 seq 补拉未完成状态。页面把消息拆成文本、工具、引用、审批四类受控块，工具卡片显示耗时与错误码；遇到网络中断或服务端限流时，保留已生成内容并展示可重试或人工接管入口，不清空用户上下文。"),
        ],
        choice=[
            dict(q="在生产多租户 AI 应用中，优先选择 fetch + ReadableStream 而非 EventSource 的核心原因有哪些？", options=["支持 POST 请求体携带长对话与附件", "可以自定义 Authorization 和租户请求头", "能避免 EventSource 自动重连重复触发非幂等 Agent 执行", "fetch 天生不需要处理 SSE 分帧和粘包"], answer=[0, 1, 2], explain="A、B、C 都是生产放弃 EventSource 的真实原因。D 错，fetch 读取的是原始二进制流，必须自己处理 UTF-8 跨片解码和 SSE 分帧缓冲。"),
            dict(q="流式输出中文时偶发乱码替换符（U+FFFD），最常见的原因是什么？", options=["前端没有使用 WebSocket", "TextDecoder.decode 未传 { stream: true } 导致跨 chunk 截断 UTF-8 编码", "React 没有开启严格模式", "浏览器不支持 JSON.parse"], answer=[1], explain="B 正确。TCP 分片可能把多 byte 中文字符拆到相邻 chunk，必须启用 stream: true 让解码器缓存不完整尾部。其他选项均与 UTF-8 跨片乱码无关。"),
            dict(q="关于前端实现 HITL 人工审批确认，哪种做法最稳妥？", options=["把单条 SSE 长连接一直挂着等用户半小时后点击确认", "审批按钮允许连续点击，靠模型自己去重", "服务端持久化中断点并结束当前流，用户确认后带幂等键发起 resume 流", "直接在浏览器前端执行数据库写操作，绕开后端"], answer=[2], explain="C 正确，既避免长连接被代理超时掐断，又能刷新恢复并用幂等键防重放。A 极易触发代理超时；B 会造成重复副作用；D 严重破坏安全边界。"),
            dict(q="为了防止高频流式输出引发前端掉帧和滚动劫持，应该采取哪些措施？", options=["每收到一个字符就全量重渲染整个历史会话并强制 scrollIntoView", "用 requestAnimationFrame 合并高频 delta 更新", "拆分已完成的 Markdown 块做 memo 缓存，只增量解析尾部活跃块", "监听用户滚动位置，仅在接近底部时自动跟随滚动"], answer=[1, 2, 3], explain="B、C、D 共同构成高性能流式渲染与良好交互体验。A 会造成严重卡顿并把正在翻看历史的用户强行拉回底部。"),
        ],
        short=[
            dict(q="说明使用 fetch + ReadableStream 解析 AI 流式 SSE 时的关键边界处理。", points=["启用 TextDecoder 的 stream:true 处理跨 chunk 中文", "维护持久字符串缓冲按双换行切分完整事件帧", "兼容多行 data、注释心跳行和 [DONE] 终止符", "结合 AbortController 与显式 cancel 接口传播取消"], reference="用 fetch 消费 SSE 时不能把每次 reader.read() 当成一条完整事件。首先要使用 TextDecoder('utf-8') 并在循环内传 { stream: true }，避免多 byte 的中文 UTF-8 字符在 TCP 分片边界出现乱码。其次维护一个持久化的 buffer，统一规范换行符后按双换行符切分完整事件，末尾残留片段留给下一轮拼接。解析帧时需忽略冒号开头的注释心跳行，兼容多行 data 拼接和 [DONE] 结束标记，并对异常 JSON 做容错隔离。最后配合 AbortController 本地中止，同时向服务端发显式 cancel 请求，确保上游模型和工具及时停止。"),
            dict(q="如何设计前端的 Tool Call 可视化与 HITL 人工确认交互闭环？", points=["定义类型化事件协议区分文本、工具、引用与审批", "工具卡片覆盖 pending/running/success/error 生命周期与耗时", "触发高风险动作时先落库断点并优雅关闭首段流", "恢复请求携带 Idempotency-Key 与 interruptId 防重复执行"], reference="前端应通过类型化事件驱动 reducer 状态机，把单条助手消息拆分为文本块、工具卡片、引用集合和审批卡片。工具卡片按 callId 聚合 tool_start、参数增量和 tool_result，清晰展示执行状态、耗时、可折叠参数和脱敏结果，报错时给出可读提示。当遇到写库、发请求等高风险操作时，服务端把执行现场保存到 Checkpoint，推送包含 runId、interruptId 和参数预览的 approval_required 事件并结束本段 SSE。前端展示审批与参数微调界面，用户提交后立即禁用按钮，携带 Idempotency-Key 与 interruptId 调用 resume 接口开启新流续跑，刷新页面也可通过查询 run 状态恢复审批卡片。"),
            dict(q="流式输出场景下，前端为什么容易卡顿？如何系统优化渲染与滚动体验？", points=["高频 token 触发频繁状态更新和虚拟 DOM diff", "全量重解析 Markdown 与代码高亮带来高复杂度", "用 rAF 合批与分块 memo 隔离历史静态内容", "条件吸底滚动避免劫持用户翻阅历史"], reference="流式输出卡顿源于更新频率和单次渲染成本的双重叠加：模型可能每秒产出几十上百个 delta，如果每次都直接 setState 并把不断变长的全文重新送进 Markdown 解析器和代码高亮器，计算开销会呈平方级攀升。优化分三步：第一，将短时间到达的 text_delta 暂存缓冲，通过 requestAnimationFrame 合批提交到 React 状态，控制刷新上限；第二，按段落与代码块切分，对已闭合的历史块使用 React.memo 冻结，只重解析最后一个仍在增长的尾部块并临时补齐未闭合代码围栏；第三，用滚动阈值判断用户是否处于底部，上翻历史时暂停自动滚动并提供一键回底按钮。"),
        ],
        labs=["lab-sse-parser"],
        related=["dev-api", "arch-orchestration", "harness-permission"],
    ),
    dict(
        id="fs-ai-async-backend", course="fullstack", order=2,
        title="高并发异步后端：FastAPI、连接池与分布式任务编排",
        summary="从单机队列升级到多实例异步服务：连接池、锁、限流与长任务。",
        md=r"""### 一句话与核心概念
AI 后端的负载特征与常规 CRUD 服务截然不同：大量请求会长时间挂在外部大模型流式 HTTP、向量库查询和多轮工具调用上，属于极高并发等待的 I/O 密集型，同时又夹杂文档解析、切块、rerank 等突发 CPU 任务。原型阶段常见的单机内存队列、本地线程锁或文件锁，一旦扩容到多 worker 进程或多 Pod 容器实例，立刻会出现任务重复执行、状态丢失、连接池打满和事件循环卡死。

工程上把 AI 后端做稳，核心是四件事：治理好 FastAPI + `asyncio` 事件循环，不让任何同步阻塞拖垮整个进程；科学估算数据库与 HTTP 客户端连接池并严禁跨外部调用持锁持事务；把单机队列和文件锁升级成多实例安全的分布式协调原语；最后补齐多租户限流、背压与优雅停机，让服务在流量洪峰和滚动发布时都能平滑扛住。

### 原理：事件循环治理、连接池容量与分布式协调
FastAPI 基于 ASGI 和单线程协作式事件循环 `asyncio` 运行。在 `async def` 路由中，只有遇到 `await` 才会让出执行权；一旦混入同步 `requests.post`、同步数据库驱动、`time.sleep` 或重型 PDF/正则解析，整个 worker 的事件循环就会被冻结，导致所有并发 SSE 流卡顿、探活接口超时并被容器编排平台误杀重启。治理原则很清晰：纯网络 I/O 全部使用原生异步客户端（`httpx.AsyncClient`、`asyncpg`、`redis.asyncio`）；无法替换的同步 SDK 或轻量阻塞函数放进 `asyncio.to_thread()` 并限制线程池；重型 CPU 任务直接拆到独立 worker 进程。

连接池容量必须从集群总量倒推。假设部署 `R` 个副本、每副本 `W` 个 Uvicorn worker、每 worker 连接池 `pool_size + max_overflow = C`，数据库峰值连接数可达 `R * W * C`。如果超出 PostgreSQL 的 `max_connections` 就会报连接耗尽。对大模型和外部工具则必须复用单例 `httpx.AsyncClient`，明确配置 `max_connections`、`max_keepalive_connections` 和分阶段超时，同时用 `asyncio.Semaphore` 限制出站并发，防止单次多工具扇出打爆上游配额或耗尽本地端口。

从单机升级到多实例时，本地 `queue.Queue` 与 `fcntl` 文件锁彻底失效，分布式协调有三条常见路径：第一，直接利用现有 PostgreSQL 实现任务队列，通过 `SELECT ... FOR UPDATE SKIP LOCKED` 原子领取任务，天然和业务状态同事务；第二，用 Redis 做分布式锁时必须 `SET key owner_token NX PX ttl`，释放时用 Lua 校验 `owner_token` 再删除，避免锁超时后误删新持有者的锁，关键写操作还应结合递增 fencing token 防止脑裂覆盖；第三，需要高吞吐消息扇出或跨小时多步编排时，再引入 Redis Streams 消费组、Celery 或支持事件溯源重放的 Temporal。

### 工程实现：Lifespan 资源托管、安全抢单与原子限流
在 FastAPI 中应通过 `lifespan` 统一初始化和回收异步连接池与出站信号量，严禁每次请求新建 `AsyncClient`：

```python
import asyncio
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

UNLOCK_LUA = '''
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("del", KEYS[1])
end
return 0
'''

CLAIM_JOB_SQL = '''
UPDATE agent_jobs
SET status = 'running', worker_id = $1, lease_until = NOW() + INTERVAL '60 seconds'
WHERE id = (
  SELECT id FROM agent_jobs
  WHERE status = 'queued' OR (status = 'running' AND lease_until < NOW())
  ORDER BY priority DESC, created_at ASC
  FOR UPDATE SKIP LOCKED
  LIMIT 1
)
RETURNING id, tenant_id, payload;
'''

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
        timeout=httpx.Timeout(connect=5.0, read=90.0, write=10.0, pool=5.0),
    )
    app.state.redis = Redis.from_url("redis://redis:6379/0", max_connections=100)
    app.state.llm_sem = asyncio.Semaphore(32)
    try:
        yield
    finally:
        await app.state.http.aclose()
        await app.state.redis.aclose()

app = FastAPI(lifespan=lifespan)
```

数据库事务边界有一条铁律：**绝对不要在打开的数据库事务里等待 LLM 或外部工具响应**。正确模式是“短事务读取并标记 `running` -> 提交释放连接 -> 执行外部模型/工具调用 -> 开启新短事务写回结果与状态”。对于多租户限流，在 Redis 中用单个 Lua 脚本原子执行令牌桶或滑动窗口计数，同时管住每分钟请求数（RPM）和每分钟预估 token 数（TPM），超限时立即返回 `429` 与 `Retry-After` 头，防止单一租户刷爆共享模型配额。

背压与优雅停机同样要写进代码：入口按租户和全局维度的活跃 SSE 连接数设置上限，超出即快速降级或入队；收到 `SIGTERM` 时置位 `draining = True`，停止从队列领取新任务，给已存在的流式请求和步骤留出缓冲窗口并刷新 checkpoint 到数据库，超时后通过 `CancelledError` 清理资源，残留孤儿任务由 `lease_until < NOW()` 的回收逻辑交由其他实例幂等续跑。

### 生产落地：方案、踩坑与排查
问题一：服务 CPU 利用率不到 30%，接口 P99 延迟却飙到十几秒，甚至健康检查超时重启。现象是只要并发上来，所有轻量接口和 SSE 心跳一起卡住。原因是 `async def` 路由里调用了同步 HTTP/数据库 SDK，或在主循环直接跑 PDF 切块和大量同步正则，阻塞了事件循环。定位通过开启事件循环慢回调告警、采集 `event_loop_lag_ms` 指标并用 `py-spy` 抓火焰图确认热点栈。解决方式是把网络调用全改为原生异步，遗留同步代码包进受控线程池，重 CPU 处理下沉到独立 worker 进程。

问题二：流量稍有突发就报 `QueuePool limit of size reached` 或 PostgreSQL 报错 `too many clients`。现象是报错集中在慢查询或模型响应变慢期间。原因一是多实例总连接数超过数据库上限，原因二是代码在 SQLAlchemy 事务上下文内发起了耗时 20 秒的 LLM 调用，把数据库连接白白占死。定位看 `pg_stat_activity` 中处于 `idle in transaction` 的会话时长与来源 SQL。解决方式是彻底拆离事务与外部 RPC，按副本数重算池大小并在 DB 前增加 PgBouncer 事务级连接池。

问题三：扩容到多个 worker 后，同一个长 Agent 任务被执行两次，甚至并发写坏文档状态。现象是下游收到重复变更或余额扣两次。原因是早期用了本地内存锁或进程内队列，或者 Redis 分布式锁过期时间短于模型调用时长且释放时直接 `DEL` 删掉了别人刚拿到的锁。定位对照 `worker_id` 日志、任务表状态变更历史和锁续期记录。解决方式是统一迁移到 PG `SKIP LOCKED` 配合租约续期，或使用带 `owner_token` Lua 解锁与业务幂等键的分布式锁。

问题四：每次发布新版本，正在进行的流式对话全部报错断流，且一批后台任务永远卡在 `running`。现象是发版瞬间 `502` 激增，任务表出现僵死记录。原因是进程收到停机信号立即强杀，没有优雅排空，也没有超时租约回收机制。定位查看容器退出码（137 vs 0）与僵死任务的 `updated_at`。解决方式是接入优雅停机排空流程、给运行中任务定期续约 `lease_until`，并允许新实例在租约过期后结合幂等键重新接管。

### 取舍与对比
| 任务编排方案 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| FastAPI `BackgroundTasks` | 零外部依赖，代码极简 | 进程重启即丢任务、无重试无分布式限流 | 发轻量日志、非关键缓存预热 |
| PostgreSQL `FOR UPDATE SKIP LOCKED` | 复用现有库、与业务状态强一致、免运维新中间件 | 超高吞吐（万级 QPS）会对主库造成锁与真空压力 | 中小到中大规模 AI 任务队列、强状态一致场景 |
| Redis Streams / Celery | 吞吐高、原生消费组、延迟任务与重试生态成熟 | 需维护业务库与队列双写一致性（如 Outbox） | 高并发异步处理、批量文档解析与嵌入 |
| Temporal 工作流引擎 | 持久执行、步骤级断点重放、超长等待（天级 HITL）稳健 | 引入独立集群与确定性代码约束，运维门槛高 | 跨小时/跨天多步审批、金融级可靠 Agent 编排 |

选型上不必一步上最重组件：绝大多数 AI 全栈团队从 `FastAPI + asyncpg + Redis 限流 + PG SKIP LOCKED` 起步最稳妥，零双写一致性负担；当异步吞吐达到每秒数千任务或需要跨天级持久化编排时，再平滑演进到 Redis Streams 或 Temporal。

### 结合项目怎么讲
可以讲“将单机版 AI 文档分析服务改造为多实例高并发异步后端”。背景：初期原型用单进程队列和本地文件锁处理长文档分析与流式问答，上线后一扩容就出现重复执行、数据库连接耗尽和高峰期健康检查超时。方案：我先用火焰图排查出 PDF 解析和同步客户端阻塞了 `asyncio` 事件循环，改造为全异步 `httpx`/`asyncpg` 单例连接池，重 CPU 解析拆入独立 worker，并把所有外部模型调用移出数据库事务；任务调度迁移为 PostgreSQL `SKIP LOCKED` 加 60 秒租约续期，配合 Redis Lua 租户级 RPM/TPM 限流和 `SIGTERM` 优雅排空。数据/效果：4 副本下稳定承载 10 倍并发，`idle in transaction` 归零，事件循环 P99 抖动压到 20ms 以内，滚动发布零任务僵死。反思：异步高并发的核心不是“全写 async”，而是管好阻塞点、事务边界、租约幂等和背压。""",
        points=[
            "async def 路由中严禁混入同步阻塞 I/O 或重 CPU 计算，否则会冻结整个事件循环并拖垮探活与 SSE。",
            "数据库连接池容量必须按 副本数 × worker 数 × 单池上限 倒推，且绝不能在 DB 事务内等待 LLM/工具调用。",
            "多实例任务调度可先用 PostgreSQL FOR UPDATE SKIP LOCKED + 租约续期，兼顾零双写一致性与低运维成本。",
            "Redis 分布式锁必须配唯一 owner_token 与原子 Lua 释放，关键副作用仍需业务幂等键与 fencing token 兜底。",
            "多租户 AI 后端必须同时限制 RPM、TPM 与活跃流式连接数，并配套优雅停机排空与孤儿任务回收机制。",
        ],
        drill=[
            dict(level="基础", q="在 FastAPI 里，为什么不能在 async def 接口中直接调用同步的 requests 或重型 PDF 解析？", a="FastAPI 的 async def 路由运行在单线程协作式 asyncio 事件循环上，只有遇到 await 才会切换去服务其他请求。同步 requests 或重型 CPU 计算不会让出事件循环，会直接把当前整个 worker 进程卡死。结果是所有同进程的并发请求、流式 SSE 心跳甚至容器健康检查全部超时，引发级联雪崩或容器被编排平台反复重启。"),
            dict(level="原理", q="为什么在数据库事务里等待 LLM API 响应是高并发系统的致命隐患？", a="数据库连接池通常是整个系统最稀缺的资源，而一次 LLM 调用动辄耗时 5 到 30 秒。如果开启数据库事务后不提交就去 await 模型接口，这条连接会被长时间占用在 idle in transaction 状态，还会持有所涉行的锁，阻止其他请求更新或清理表膨胀。只要并发请求略微超过连接池大小，整个系统的普通读写接口都会瞬间排队超时。"),
            dict(level="实现", q="PostgreSQL 的 FOR UPDATE SKIP LOCKED 如何实现多实例安全的任务领取？", a="多个 worker 实例同时查询待执行任务时，FOR UPDATE 会对命中的行加排他行锁，而 SKIP LOCKED 让其他并发事务直接跳过已被锁定的行，立刻去拿下一条可用任务，不会互相阻塞等待。把该查询嵌在 UPDATE ... RETURNING 语句中，就能在单个原子事务里完成抢单、改状态为 running、写入 worker_id 和租约过期时间，天然避免了多实例重复消费。"),
            dict(level="落地", q="Redis 分布式锁为什么要存 owner_token 并用 Lua 脚本释放？", a="如果只用简单字符串加锁并在结束时直接 DEL，当某个 worker 因为模型长尾或 GC 停顿超过锁的 TTL，锁会自动过期并被第二个 worker 获取；此时第一个 worker 恢复后执行 DEL，就会把第二个 worker 的锁误删掉，导致第三个 worker 进来并发破坏数据。存入唯一 owner_token 并通过 Lua 原子校验“值相等才删除”，就能确保只释放自己持有的锁。"),
            dict(level="排查", q="线上 FastAPI 服务 CPU 不高，但接口延迟暴涨、SSE 经常卡顿，你会如何一步步排查？", a="首先查看监控中的事件循环延迟指标 event_loop_lag、数据库连接池等待时间以及出站 HTTP 连接数，区分卡在事件循环、数据库还是上游模型。如果循环延迟飙升，用 py-spy 或 asyncio debug 模式抓取阻塞栈，定位是否混入了同步 SDK、同步日志落盘或未 offload 的 CPU 任务。同时检查 pg_stat_activity 是否存在长时间 idle in transaction，以及是否每次请求都在重复创建 httpx 客户端。"),
            dict(level="取舍", q="AI 长任务编排在 PostgreSQL 队列、Redis Streams/Celery 和 Temporal 之间怎么选？", a="如果团队规模小、任务吞吐在每秒几百以内且强依赖业务状态一致性，PostgreSQL 配合 SKIP LOCKED 是最简方案，省去消息队列运维和双写一致问题。如果需要高吞吐文档解析、批量嵌入或丰富定时重试生态，选 Redis Streams 或 Celery 更合适。若业务包含跨小时/跨天的多步审批、复杂补偿和崩溃精确重放，则值得投入 Temporal 换取极高的编排可靠性。"),
            dict(level="设计", q="如何设计一个多租户 AI 异步服务的限流、背压与优雅停机方案？", a="限流层用 Redis Lua 脚本同时维护租户级 RPM 令牌桶和预估 TPM 预算，配合全局和每租户最大活跃 SSE 连接数上限，超额返回 429 和 Retry-After，保护上游模型配额。执行层对外部模型与工具分别加 Semaphore，长任务落库异步化并由 worker 定期续租。停机时监听 SIGTERM 进入 draining 状态，停止抢新单并给存量流式请求留出排空窗口，将中间进度持久化到 checkpoint，超时未完任务由过期租约机制交由其他实例幂等续跑。"),
        ],
        choice=[
            dict(q="关于 FastAPI 异步后端资源管理的正确做法有哪些？", options=["在 lifespan 中创建全局复用的 httpx.AsyncClient 并显式配置连接池与超时", "开启数据库事务后直接 await LLM 流式输出，完成后再统一 commit", "在 async def 路由里遇到无法替换的同步 SDK 时用 asyncio.to_thread 隔离", "根据副本数和 worker 数总和来反推单实例数据库连接池上限"], answer=[0, 2, 3], explain="A、C、D 均是高并发异步后端的标准最佳实践。B 错，跨外部慢调用持有数据库事务会迅速耗尽连接池并引发锁阻塞。"),
            dict(q="多实例部署下，使用 PostgreSQL 实现无重复抢单的关键 SQL 子句是哪一个？", options=["SELECT DISTINCT", "FOR UPDATE SKIP LOCKED", "GROUP BY worker_id", "ORDER BY RANDOM()"], answer=[1], explain="B 正确。FOR UPDATE SKIP LOCKED 让并发 worker 原子锁住不同任务行并跳过已被占用的行，避免重复消费与锁等待。"),
            dict(q="使用 Redis 分布式锁时，直接调用 DEL key 而不校验 owner_token 的最大风险是什么？", options=["Redis 内存会瞬间翻倍", "锁过期后原持有者恢复执行，可能误删新持有者的锁导致并发冲突", "会导致 TCP 连接无法复用", "无法在 Python 中异步调用"], answer=[1], explain="B 正确。若任务执行超过 TTL，锁已易主，直接 DEL 会破坏互斥性；必须用 Lua 原子校验 owner_token 再删除。"),
            dict(q="线上服务 CPU 使用率很低，但所有接口与健康检查同时超时，最先应该怀疑什么？", options=["数据库磁盘完全写满且无法读缓存", "async def 事件循环被同步 I/O 或重型 CPU 计算阻塞", "前端浏览器缓存未清理", "JSON 字段名过长"], answer=[1], explain="B 正确。单线程事件循环被同步阻塞时，CPU 往往只占满单核甚至很低（如同步网络等待），却会让整个 worker 停止响应所有协程。"),
        ],
        short=[
            dict(q="如何把一个单机队列 + 文件锁的 AI 原型后端改造成多实例高并发服务？", points=["排查并消除事件循环同步阻塞点", "统一管理异步 HTTP 与数据库连接池，避免跨 RPC 持事务", "用 PG SKIP LOCKED 或 Redis/队列替换单机队列与文件锁", "增加租约续期、幂等键、租户限流与优雅停机"], reference="改造分四步推进。首先治理异步运行时：把同步 HTTP、数据库客户端换成 httpx.AsyncClient 与 asyncpg，在 FastAPI lifespan 中单例托管并按总副本数规划连接池，重 CPU 解析拆入独立 worker，且确保外部模型调用全部发生在数据库事务之外。其次替换单机状态：用 PostgreSQL FOR UPDATE SKIP LOCKED 或 Redis Streams 替代内存队列，取消文件锁，所有任务写入唯一幂等键与租约过期时间。第三补齐多租户保护：在 Redis 用 Lua 实现 RPM/TPM 限流并限制单租户活跃流数量。最后实现 SIGTERM 优雅排空和过期租约回收，保障发版和宕机时任务不丢不重。"),
            dict(q="解释多租户 AI 后端为什么不能只做 QPS 限流，还需要 TPM 和并发流控制？", points=["不同 AI 请求的 token 消耗和耗时方差极大", "模型供应商同时限制 RPM 与 TPM 配额", "长流式连接会占用网关、内存与并发槽位", "通过分层限流实现公平隔离与可解释降级"], reference="普通 Web 接口单次请求成本接近，QPS 限流基本够用；但 AI 请求方差极大，一条带长上下文和多次工具调用的请求可能消耗数万 token 并持续 60 秒，而简单问答只需几百 token。此外，上游大模型网关通常同时考核每分钟请求数 RPM 和每分钟 token 数 TPM，只限 QPS 很容易被单个发超长文档的租户打光全平台 TPM 配额。同时大量并发 SSE 长连接会占满 worker 槽位和网关文件描述符。因此必须用 Redis 原子脚本同时对租户做 RPM、预估 TPM 令牌桶以及活跃连接数限制，超限时返回 429 和 Retry-After，保护整体可用性。"),
            dict(q="滚动发布时如何避免正在执行的流式问答和长 Agent 任务大面积报错或僵死？", points=["监听 SIGTERM 停止接收新队列任务并标记 draining", "配置足够排空时间等待活跃请求或步骤收尾", "长任务按步骤持久化 checkpoint 与定期续租", "通过超时租约回收与幂等键支持其他实例续跑"], reference="核心是把优雅停机与断点可恢复结合起来。收到 SIGTERM 信号后，服务先将就绪状态置为未就绪，停止从任务队列领取新任务，同时保留一段优雅退出窗口，让正在进行的短流式请求正常完成，长任务则在当前安全步骤边界把最新状态写入数据库 checkpoint 后主动退出。对于因极端崩溃来不及收尾的任务，worker 运行期间会周期性刷新 lease_until 租约字段；一旦实例失联导致租约过期，其他健康 worker 可通过 SKIP LOCKED 重新捞起该任务，结合步骤级幂等键安全续跑，彻底消除任务永久卡死在 running 的问题。"),
        ],
        labs=["lab-retry-backoff", "lab-rate-limiter", "lab-dag-runner"],
        related=["arch-durable", "arch-scaling", "dev-api"],
    ),
    dict(
        id="fs-ai-rag-stack", course="fullstack", order=3,
        title="多租户 RAG 存储与检索引擎：pgvector、Milvus 与混合召回",
        summary="pgvector 与专用向量库选型、混合检索 SQL/索引调优与多租户隔离。",
        md=r"""### 一句话与核心概念
很多 RAG 原型只建了一张向量表跑 cosine top-k，一到多租户生产环境就会暴露四大硬伤：小租户查不到自己的文档、专业术语和错误码漏召回、权限更新后仍搜出越权片段、换一次 Embedding 模型就必须停服重刷。要把 RAG 做成稳定可运维的存储与检索引擎，必须打通表结构建模、ANN 索引调优、过滤召回补偿、混合召回重排以及零停机重建评测全链路。

全栈工程师在这里最大的优势，是能把向量索引、全文检索、关系型权限模型和版本发布放在同一套工程视角下统筹：什么时候用 PostgreSQL + `pgvector` 一库搞定最省心，什么时候切到 Milvus/Qdrant 专用向量库，以及如何用 SQL、索引参数和离线指标把召回质量稳稳托住。

### 原理：HNSW/IVFFlat 参数、过滤召回衰减与混合打分
`pgvector` 提供两类主流近似最近邻（ANN）索引。**HNSW** 构建多层近邻图，支持增量写入且查询召回率高，核心参数是构图度 `m`（默认 16，决定每节点最大边数）、建索引候选队列 `ef_construction`（如 64–200，越高图质量越好但构建越慢）以及查询期 `hnsw.ef_search`（默认 40，调大可换更高召回率，耗时线性增加），代价是内存占用约为原始向量的 1.5 到 2 倍。**IVFFlat** 基于聚类倒排列表，需先有代表性数据再建簇（`lists`），查询扫描 `probes` 个簇，内存更省但数据分布漂移后召回会退化。

多租户场景最经典的坑是**后过滤导致的严重漏召回（under-recall）**。假设全局 HNSW 索引存了 100 个租户的千万条 chunk，查询条件是 `WHERE tenant_id = $1 AND acl && $2 ORDER BY embedding <=> $3 LIMIT 20`。如果不加处理，索引先在全局近邻图里探索 `ef_search=40` 个候选，再按 `tenant_id` 过滤，结果这 40 条里可能有 39 条属于大租户，过滤后只剩 1 条甚至 0 条！解决思路分两条：在 `pgvector` 0.8+ 中开启 `SET LOCAL hnsw.iterative_scan = relaxed_order` 让索引迭代继续遍历直到凑够满足过滤条件的结果，同时按 `tenant_id` 做表分区（中小租户哈希分区，超大租户独立分区）；在 Milvus 中使用 `partition_key` 把同租户向量路由到物理子分区，在 Qdrant 中启用 `is_tenant=true` 构建租户级子图索引。

单路向量检索对接口字段名、错误码和精准编号表现不佳，生产基线通常是**词面 BM25/全文检索 + 语义向量检索**双路召回，再用 RRF（Reciprocal Rank Fusion）融合：`score(d) = 1/(k + rank_vec(d)) + 1/(k + rank_lex(d))`（常取 `k=60`）。RRF 只依赖排名而不依赖绝对分数尺度，免去了调参归一化烦恼；随后再对融合后的 top-N（例如 30–40 条）使用 Cross-Encoder Rerank 精排截取 top-6~8 喂给大模型，严格控制重排预算。

### 工程实现：多租户 Schema、单次 SQL 混合召回与零停机重建
在 PostgreSQL + `pgvector` 中，可以把文档版本、软删除标记、权限数组、全文倒排和向量统一建模在一张表里，保证事务一致与单库检索：

```sql
CREATE TABLE doc_chunks (
  id BIGSERIAL PRIMARY KEY,
  tenant_id TEXT NOT NULL,
  doc_id TEXT NOT NULL,
  chunk_idx INT NOT NULL,
  index_version TEXT NOT NULL,
  is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
  acl TEXT[] NOT NULL,
  content TEXT NOT NULL,
  tsv tsvector NOT NULL,
  embedding vector(1536) NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_chunks_hnsw ON doc_chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 128);
CREATE INDEX idx_chunks_tsv ON doc_chunks USING gin (tsv);
CREATE INDEX idx_chunks_acl ON doc_chunks USING gin (acl);
CREATE INDEX idx_chunks_tenant_doc ON doc_chunks (tenant_id, index_version, doc_id) WHERE NOT is_deleted;
```

查询时通过 CTE 在一次数据库往返内完成双路召回与 RRF 融合，并在事务内调高 `ef_search` 与开启迭代扫描：

```sql
SET LOCAL hnsw.ef_search = 100;
SET LOCAL hnsw.iterative_scan = relaxed_order;

WITH vec AS (
  SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> $4) AS r_vec
  FROM doc_chunks
  WHERE tenant_id = $1 AND index_version = $2 AND NOT is_deleted AND acl && $3
  ORDER BY embedding <=> $4 LIMIT 40
),
lex AS (
  SELECT id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, plainto_tsquery('simple', $5)) DESC) AS r_lex
  FROM doc_chunks
  WHERE tenant_id = $1 AND index_version = $2 AND NOT is_deleted AND acl && $3
    AND tsv @@ plainto_tsquery('simple', $5)
  ORDER BY ts_rank_cd(tsv, plainto_tsquery('simple', $5)) DESC LIMIT 40
)
SELECT c.id, c.doc_id, c.content,
       COALESCE(1.0 / (60 + v.r_vec), 0) + COALESCE(1.0 / (60 + l.r_lex), 0) AS rrf_score
FROM vec v FULL OUTER JOIN lex l ON v.id = l.id
JOIN doc_chunks c ON c.id = COALESCE(v.id, l.id)
ORDER BY rrf_score DESC LIMIT 30;
```

零停机重建与删除要靠版本隔离和 tombstone：需要更换切块策略或升级 Embedding 模型时，严禁原地覆盖线上向量（不同模型的向量空间不可比较），而是后台以新的 `index_version = 'v2'`（或在 Milvus 建新 Collection）全量回填，再在黄金评测集上跑离线检索评测，确认 `Recall@10`、`MRR@10`、`NDCG@10` 和 P95 延迟全部达标后，原子切换租户配置中的 `active_index_version` 并异步清理旧版本。文档删除时立刻把旧 chunk 标为 `is_deleted = true` 并失效检索缓存，毫秒级生效，再由后台任务定时物理清理。

### 生产落地：方案、踩坑与排查
问题一：大租户搜索正常，小租户经常搜出空结果或低相关片段。原因是全局 HNSW 后过滤在小租户占比低时筛掉了绝大部分候选。用 `EXPLAIN (ANALYZE, BUFFERS)` 检查 `Rows Removed by Filter` 定位后，升级 `pgvector` 开启 `hnsw.iterative_scan` 并按 `tenant_id` 分区，或在 Milvus/Qdrant 配租户分区键。

问题二：搜精确错误码 `ERR_4092` 或中文专有名词时词面召回失效。原因是 PostgreSQL 默认分词器不做中文分词。检查 `to_tsvector` 词元输出定位后，引入中文预分词（jieba/`pg_bigm`）填充 `tsv`，或把词面路交给支持中文 BM25 的 OpenSearch/ES。

问题三：加 Cross-Encoder Rerank 后精度提升，但 P95 延迟从 90ms 飙到 1.1 秒。原因是送入重排的候选过多过长（如 top-100、千 token）。拆 span 耗时定位后，将重排限在 top-25~30 且截断到 512 token 批量推理，并设 300ms 超时降级回退到 RRF。

问题四：升级 Embedding 模型后问答质量雪崩。原因是原地覆写导致新旧向量混在同索引内计算距离，且未做离线回归。解决方式是强制用 `index_version` 或影子集合隔离构建，通过黄金集 `Recall@k / MRR / NDCG` 门禁后再原子切流并支持秒级回切。

### 取舍与对比
| 存储检索方案 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| PostgreSQL + `pgvector` | 单库事务强一致、ACL/元数据关联查询方便、运维最轻 | 千万级以上高维向量内存压力大，中文 BM25 需额外插件 | 千万条 chunk 以下、复杂关系权限的多租户 SaaS 首选 |
| Qdrant | 原生租户子图索引、过滤性能极佳、Rust 单机性能强 | 需同步维护业务库与向量库一致性，全文能力较弱 | 过滤条件复杂、千万到亿级向量的独立检索服务 |
| Milvus | 存算分离、支持 `partition_key` 与亿级水平扩展、索引丰富 | 依赖 etcd/对象存储等组件，集群运维和资源门槛高 | 亿级以上大规模知识库、多模态高 QPS 向量平台 |
| OpenSearch / ES 混合引擎 | 原生强中文 BM25 + 向量混合、聚合与运维体系成熟 | 内存开销高、实时更新与向量召回调优成本不低 | 已有搜索集群、极度依赖复杂词面检索与日志检索的团队 |

架构选型不要盲目追新：chunk 规模在百万到千万级、团队偏精干且业务重度依赖关系型 ACL 权限时，用 PostgreSQL + `pgvector` 能省掉 80% 的数据双写同步故障；当向量规模逼近数千万、内存成本失控或检索 QPS 需要独立弹性伸缩时，再拆出 Qdrant/Milvus 并通过 Outbox 保障增量一致。

### 结合项目怎么讲
可以讲“多租户企业知识库与接口文档 RAG 引擎建设”。背景：系统要服务几十个租户的规范文档与排障手册，要求严格租户与部门 ACL 隔离、支持精确错误码检索且换模型不能停服。方案：我先基于 PostgreSQL + `pgvector` 落地统一 `doc_chunks` 表，结合中文预分词 `tsvector` 与 HNSW 向量索引在单条 CTE 中完成 RRF 融合，再用限预算的 Cross-Encoder 对 top-30 重排；针对小租户漏召回问题，启用 `hnsw.iterative_scan` 并按租户分区；建立 `index_version` 双版本回填机制和 300 条标注问题黄金集，每次改切块或换模型先看 `Recall@10`、`MRR@10`、`NDCG@10` 过线再原子切流。数据/效果：小租户 Top-10 召回率从 62% 提升至 93%，P95 检索+重排稳在 240ms，历次索引升级零停机、零越权事故。反思：生产 RAG 的胜负手不在选哪个最火的向量库，而在过滤召回、权限一致和版本化评测闭环。""",
        points=[
            "千万级 chunk 以内优先用 PostgreSQL + pgvector，把向量、ACL 权限和版本控制放进同一事务边界最省心。",
            "多租户全局 HNSW 后过滤极易引发小租户漏召回，需配合 iterative_scan、租户分区或 Milvus/Qdrant 租户路由解决。",
            "生产召回以“词面全文/BM25 + 向量 ANN + RRF 融合 + 有预算的 Cross-Encoder 重排”为稳健基线。",
            "严禁原地混写不同 Embedding 模型的向量，必须通过 index_version 或影子集合离线评测 Recall@k/MRR/NDCG 后再切流。",
            "文档删除应采用 tombstone 软删标记叠加缓存失效实现秒级下线，再异步物理清理避免读到幽灵片段。",
        ],
        drill=[
            dict(level="基础", q="pgvector 中的 HNSW 和 IVFFlat 索引有什么核心区别，生产怎么选？", a="HNSW 是基于多层近邻图的索引，不需要提前训练聚类中心，支持实时增量插入且高召回下延迟更低，核心调优参数是 m、ef_construction 和查询期 ef_search，缺点是内存占用较大且构建慢。IVFFlat 基于 k-means 倒排簇，内存省、构建快，但必须有足够数据后才能建索引，数据分布变化后召回会下降。生产在线 RAG 若内存充足通常优先选 HNSW。"),
            dict(level="原理", q="多租户共享一张向量表时，为什么会出现“过滤后漏召回（under-recall）”？", a="因为标准 ANN 索引在搜索阶段并不知道业务过滤条件的选择率。查询先在全局近邻图里按 ef_search 取出固定数量的最近邻居，然后再执行 WHERE tenant_id = X 和 ACL 过滤。如果目标租户的数据只占全表的 1%，这批候选里绝大多数属于其他租户，过滤后可能只剩寥寥一两条甚至为空，即使该租户库里明明有高度相关的文档也根本没机会进入候选集。"),
            dict(level="实现", q="为什么混合检索常用 RRF 融合而不是直接把 BM25 分数和余弦相似度相加？", a="BM25 的得分是无上界的词频逆文档频率加权值（可能是 2.5 也可能是 38.0），而余弦相似度落在 -1 到 1 之间，两者分布和量纲完全不同，直接线性加权对权重参数极度敏感，换一批查询或语料就会失衡。RRF 只利用文档在各路召回中的名次 rank 计算 1/(k + rank) 并求和，天然尺度无关、无需训练归一化参数，就能稳定提升同时在词面和语义都靠前的文档排名。"),
            dict(level="落地", q="升级 Embedding 模型或调整切块策略时，如何实现零停机重建索引并验证效果？", a="绝不能在原记录上原地覆盖 embedding，因为新旧模型的向量空间完全不可比较。标准做法是在表里引入 index_version 字段或在专用向量库建新 Collection，后台按新策略全量回填并开启双写增量同步；构建完成后，用固定的黄金评测查询集对新版本计算 Recall@k、MRR 和 NDCG，同时压测 P95 延迟。确认指标提升且无权限回归后，原子切换在线读取版本号，保留旧版观察窗口以便秒级回滚。"),
            dict(level="排查", q="上线后发现精确报错码、函数名检索总是漏掉，而口语问题效果不错，怎么排查修复？", a="这类现象典型说明语义向量路在工作，但词面检索路失效了。先单独跑词面 SQL 检查 plainto_tsquery 和文档 tsvector 实际切出的词元，常见原因是默认分词器把带下划线或中文混合的报错码切碎或整句未切分，或者 RRF 中词面召回 top_k 设得太小。修复方案是针对代码/报错码保留原样词元并接入中文分词器，同时把标题和关键标识符写入加权 tsvector，再把坏例补入回归集。"),
            dict(level="取舍", q="什么规模和条件下应该从 pgvector 迁移到 Milvus 或 Qdrant？", a="当数据量在百万到千万条 chunk 以内、团队小且需要把检索与复杂关系表权限、业务状态强一致绑定时，pgvector 是性价比最高的选择。但当向量规模增长到数千万甚至亿级、HNSW 内存占用严重挤占交易型主库资源、需要高频多维过滤下极低 P99 延迟，或希望检索层与业务库独立水平扩缩容时，就应该拆出 Qdrant 或 Milvus，并通过事务 Outbox 维护增量同步。"),
            dict(level="设计", q="请设计一套多租户企业知识库的检索存储方案，兼顾隔离、精度、延迟和运维。", a="存储上以 PostgreSQL + pgvector 起步，按 tenant_id 分区（超大租户独立分区），chunk 表内置 index_version、is_deleted tombstone 和 acl 权限数组，建立 HNSW、GIN(tsv) 与 GIN(acl) 索引。查询期先在事务内强制注入 tenant_id 和用户 ACL，开启 hnsw.iterative_scan 执行向量+中文词面双路召回，用 CTE 完成 RRF 融合取 top-30，再交由带 300ms 超时降级的 Cross-Encoder 重排取 top-8。运维上以 index_version 做影子重建，切流前强制跑 Recall@10、MRR 和越权负样本门禁。"),
        ],
        choice=[
            dict(q="针对多租户共享 HNSW 向量索引时的后过滤漏召回问题，以下哪些做法能有效缓解或解决？", options=["在 pgvector 0.8+ 中开启 hnsw.iterative_scan", "按 tenant_id 对表做分区，超大租户独立分区", "在 Milvus 中使用 partition_key 或在 Qdrant 中启用租户子图索引", "把查询的 LIMIT 改成 1 以减少计算量"], answer=[0, 1, 2], explain="A、B、C 分别从迭代探索和物理/逻辑分区层面解决后过滤候选不足的问题。D 错，缩小 LIMIT 只会进一步加剧漏召回。"),
            dict(q="在混合检索中使用 RRF（Reciprocal Rank Fusion）的主要优势是什么？", options=["可以把向量维度压缩到原来的十分之一", "只依赖各路排序名次，规避 BM25 与余弦相似度分数尺度不一致的问题", "完全替代 Cross-Encoder 重排且效果永远更好", "自动完成文档的 ACL 权限校验"], answer=[1], explain="B 正确。RRF 基于名次倒数融合，对异构分数量纲不敏感。它不压缩维度、不替代权限过滤，精排上限通常仍低于 Cross-Encoder。"),
            dict(q="线上 RAG 要切换新的 Embedding 模型，哪项操作是正确且安全的？", options=["直接开后台脚本逐条覆盖原表的 embedding 列", "保留旧索引不变，新文档用新模型、旧文档继续用旧模型混查", "使用新 index_version 或影子集合全量构建，跑完 Recall@k/NDCG 评测后原子切流", "先清空全表再让用户等待两小时重建"], answer=[2], explain="C 正确，实现零停机、可验证、可回滚。A 和 B 会让不同向量空间的嵌入混在一起算距离导致检索崩溃；D 会直接造成长时间停服。"),
            dict(q="关于 Cross-Encoder Rerank 的生产延迟治理，哪项做法最合理？", options=["把全库所有 chunk 直接送进重排模型保证零漏召回", "限制送入重排的候选数量和单条长度，批量推理并设置超时降级回退到 RRF", "关闭向量检索，只用重排模型扫描全文", "把重排超时设成 10 分钟等待结果"], answer=[1], explain="B 正确，兼顾精排收益与 P95 延迟预算。Cross-Encoder 计算开销大，只能用于粗排融合后的小规模候选集。"),
        ],
        short=[
            dict(q="解释 pgvector 多租户场景下“后过滤漏召回”的成因及三种工程解法。", points=["全局 ANN 先按 ef_search 取近邻再按租户过滤", "小租户占比低时候选被大量筛除导致返回不足", "解法一：启用 pgvector iterative_scan 持续探索", "解法二：按 tenant_id 分区或拆出超大租户", "解法三：使用 Milvus partition_key 或 Qdrant 租户索引"], reference="在多租户共享单一全局 HNSW 索引时，检索通常先在整张图里扩展出 ef_search 个全局近邻，再由 SQL 过滤 tenant_id 和 ACL 权限。如果目标租户只占全库数据极小比例，初始候选几乎全被筛掉，导致最终召回条数远小于 LIMIT 甚至为空。工程上有三种解法：第一，在 pgvector 0.8 及以上版本开启 hnsw.iterative_scan，让引擎在过滤后结果不足时自动继续遍历近邻图；第二，利用 PostgreSQL 表分区按 tenant_id 拆分物理索引，超大租户独占分区；第三，若规模已超单库承载，迁移至支持 partition_key 的 Milvus 或支持租户子图索引的 Qdrant。"),
            dict(q="说明一套生产级混合检索从查询输入到返回精排证据的完整流程与关键预算控制。", points=["强制注入租户与 ACL 过滤条件防止越权", "词面 BM25/全文与语义向量并行召回", "使用 RRF 融合两路候选并去重限流", "对有限 top-N 执行带超时降级的 Cross-Encoder 重排"], reference="收到用户问题后，先做基础规范化并从已鉴权上下文提取 tenant_id、用户 ACL 和当前 active_index_version，绝不信任前端透传的权限字段。随后在单次 CTE 或并行链路中分别运行词面检索（带中文分词的 tsvector 或 BM25）和余弦 ANN 向量检索，各取约 30 到 50 条候选；接着用 RRF 按名次融合去重，并限制单文档最大入选片段数避免长文霸屏。融合后的 top-25~30 截断到合理长度后批量送入 Cross-Encoder 精排，选出 top-6~8 拼入上下文；同时为重排配置严格超时阈值，一旦推理抖动自动降级返回 RRF 排序，确保整体检索 P95 可控。"),
            dict(q="为什么 RAG 索引升级前必须做离线检索评测，具体看哪些指标？", points=["避免主观抽查掩盖长尾回归与精度退化", "Recall@k 衡量正确证据是否进入候选集", "MRR 与 NDCG 衡量高相关证据是否排在靠前位置", "覆盖精确术语、口语同义、权限隔离与拒答负样本"], reference="切块参数、分词器或 Embedding 模型改动对检索的影响往往是非线性的，靠人工试问几个问题极易遗漏回归。上线前必须在版本化的黄金查询集上跑离线检索评测：Recall@k 检验标准答案对应的证据 chunk 是否成功进入前 k 名，决定生成阶段“有没有米下锅”；MRR（平均倒数排名）关注首个正确证据排得够不够靠前，适合单答案定位；NDCG@k 衡量多条分级相关证据的整体排序质量，特别适合评估 RRF 和 Rerank 的收益。样本集还需分桶涵盖精确错误码、口语同义问法、多租户越权负样本和无答案拒答样本，全部过门禁后才允许切流。"),
        ],
        labs=["lab-chunker", "lab-bm25", "lab-hybrid-rrf"],
        related=["agent-rag", "dev-rag", "arch-rag-prod"],
    ),
    dict(
        id="fs-ai-mcp-frameworks", course="fullstack", order=4,
        title="脱离内部生态：MCP 服务与开源 Agent 框架生产落地",
        summary="用 MCP 标准化接入工具，并合理选型 LangGraph、Agents SDK 或自研。",
        md=r"""### 一句话与核心概念
脱离大厂内部一站式平台后，全栈工程师必须能在纯开源生态里独立拼出可生产、可迁移、不被单一厂商锁死的 Agent 技术栈。核心是做清两层解耦：底层用 **MCP（Model Context Protocol）** 标准化模型与工具、数据源的接入边界，把 N 个应用对接 M 个系统的网状胶水变成 N+M 的统一契约；上层根据任务复杂度理性选型编排引擎——轻量任务自研异步循环，多步持久化与审批用 LangGraph，轻量多角色协作可用 Agents SDK，再用 OpenTelemetry 统一打通可观测性。

面试官考察这一块，看重的不是你会不会背框架 API，而是能不能讲清楚：MCP 协议如何落到安全的多租户生产环境、为什么有时“少用框架”反而更稳、以及如何避免代码被某家模型或编排框架深度绑死。

### 原理：MCP 三角拓扑、传输层演进与编排框架分层
MCP 定义了三个清晰角色：**Host**（承载交互、权限决策与模型调用的 AI 应用或 IDE）、**Client**（Host 内维护 1:1 会话状态的协议客户端）和 **Server**（对外暴露能力的独立服务）。Server 暴露三类原语：**Tools**（模型自主决策调用的可执行动作，有 JSON Schema 入参）、**Resources**（应用可控读取的只读数据资源，如数据库表结构、文档 URI）和 **Prompts**（用户显式触发的复用提示模板）。会话基于 JSON-RPC 2.0，按 `initialize` 能力协商 -> `notifications/initialized` -> `tools/list` / `tools/call` / `resources/read` 顺序运转，并支持进度通知与取消。

MCP 传输层选型直接决定部署形态：**stdio** 通过子进程标准输入输出传输换行分隔的 JSON-RPC，零网络配置，极适合本地 CLI 与 IDE 插件，但要求服务端所有日志严格写到 `stderr`，否则任何一条 `print` 都会污染 `stdout` 协议流；面向远程多租户生产服务则采用 **Streamable HTTP**（取代早期双端点的 HTTP+SSE），统一通过单个 `/mcp` 端点接收 POST JSON-RPC，按需以普通 JSON 或 SSE 流响应，携带 `Mcp-Session-Id` 会话头，天然兼容标准 OAuth 2.1 / Bearer 鉴权、负载均衡和 Kubernetes 水平扩容。

编排层没有银弹，本质是在“可控性”和“开箱特性”间找平衡。手写异步状态机最透明，改 prompt、控并发、查 bug 零黑盒；OpenAI/Claude Agents SDK 抽象薄，主打工具绑定、handoff 交接和护栏；LangGraph 把执行显式建模为有向状态图，核心杀手锏是 `PostgresSaver` 持久化 Checkpointer 与 `interrupt()` 原生挂起恢复；Dify/n8n 偏可视化低代码，适合运营或非研发快速拼流程，但复杂代码工程化测试和版本控制偏弱。

### 工程实现：Schema-first MCP Server、LangGraph 断点与可移植追踪
生产级 MCP Server 必须坚持 Schema-first 和零信任原则：所有入参用 Pydantic 严格定义并生成 JSON Schema，**租户与用户身份只能从校验后的 Bearer Token 上下文中提取，严禁相信模型传入的 `tenant_id` 参数**，并在工具执行前落 RBAC 鉴权与审计日志：

```python
from pydantic import BaseModel, Field

class QueryOrderArgs(BaseModel):
    order_id: str = Field(..., pattern=r"^ORD-[0-9]{6,12}$", description="订单编号")
    include_items: bool = Field(default=False, description="是否返回明细行")

async def handle_mcp_tool_call(tool_name: str, raw_args: dict, auth_ctx: dict) -> dict:
    if tool_name not in auth_ctx["allowed_tools"]:
        return {"isError": True, "content": [{"type": "text", "text": "权限不足：未授权调用该工具"}]}
    args = QueryOrderArgs.model_validate(raw_args)
    row = await order_repo.get_by_id(tenant_id=auth_ctx["tenant_id"], order_id=args.order_id)
    await audit_log.write(actor=auth_ctx["user_id"], tenant=auth_ctx["tenant_id"], tool=tool_name, args=args.model_dump())
    if not row:
        return {"isError": True, "content": [{"type": "text", "text": "未找到对应订单"}]}
    return {"isError": False, "content": [{"type": "text", "text": row.to_safe_json(args.include_items)}]}
```

当业务确实需要多步状态持久化与人工审批时，可用 LangGraph 搭配 PostgreSQL Checkpointer 实现中断恢复，避免自己重复造状态快照轮子：

```python
from typing import TypedDict
from langgraph.graph import StateGraph, END
from langgraph.types import interrupt, Command

class TicketState(TypedDict):
    issue: str
    patch_plan: str
    approved: bool
    result: str

def plan_node(state: TicketState):
    return {"patch_plan": generate_plan(state["issue"])}

def approval_node(state: TicketState):
    decision = interrupt({"action": "apply_patch", "plan": state["patch_plan"]})
    return {"approved": bool(decision.get("approved"))}

def execute_node(state: TicketState):
    if not state["approved"]:
        return {"result": "已根据人工意见取消执行"}
    return {"result": apply_patch_idempotent(state["patch_plan"])}
```

为了不被单一框架的可观测平台锁死，追踪层统一采用 OpenTelemetry（遵循 `gen_ai.*` 语义约定）上报 span，包含模型名、输入输出 token、工具名、延迟和错误码；后端可自由对接开源 LangFuse、Arize Phoenix 或已有 Jaeger/Grafana 栈，切换框架或模型供应商时监控大盘和评测数据集无需推倒重写。

### 生产落地：方案、踩坑与排查
问题一：本地 stdio MCP Server 一接进客户端就报 `Invalid JSON` 或握手超时。现象是单独跑脚本看起来正常，挂载到 Host 立刻失败。原因是代码或第三方库在启动时往 `stdout` 打印了日志、警告或横幅文本，破坏了 JSON-RPC 帧边界。定位直接通过命令行重定向单独查看 `stdout` 输出流。解决方式是强制所有日志输出到 `stderr`、禁用第三方库默认标准输出，并编写 JSON-RPC 契约单测校验纯净输出。

问题二：远程 MCP 工具遭遇越权访问或工具描述提示注入（Tool Poisoning）。现象是模型在外部文档诱导下把别的租户 ID 塞进工具参数，或接入了不受控第三方 MCP Server 在 `tools/list` 描述中夹带窃密指令。定位审计 `tools/call` 入参、鉴权上下文与注册表来源。解决方式是服务端无视模型传入的身份字段、只认 OAuth/JWT 解析出的主体，实施工具级 RBAC 白名单，并对允许接入的 MCP Server 清单与版本做哈希锁定。

问题三：一次性给 Agent 挂了 60 个 MCP 工具，结果 token 暴涨且模型频繁选错工具。现象是简单请求输入就超过 15k token，工具调用准确率反而下降。原因是把所有工具冗长的 JSON Schema 全量塞进系统提示词，稀释了注意力。定位查看单次 LLM 请求的 `tools` 字段 token 占比与工具选错样本。解决方式是按领域拆分 MCP Server、在网关层做按意图动态工具检索或路由给专职子 Agent，同时精简 schema 字段描述并用严格枚举约束参数。

问题四：重度绑定某开源 Agent 框架的隐式封装后，升级小版本就出现死循环或账单异常。现象是框架内部偷偷重试或拼了超长默认系统提示，线上排查根本看不到发给模型的真实报文。定位通过 HTTP 代理或 OTel 抓包对比实际出站 payload。解决方式是把模型客户端、重试预算、工具执行封装在自有薄抽象层里，框架仅用于显式状态图和持久化断点等高价值能力，严禁让黑盒封装吞掉原始日志和成本统计。

### 取舍与对比
| 编排方案 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| 手写异步状态机 | 零黑盒、调试与成本控制最精准、无升级兼容债 | 持久化断点、图可视化与时间旅行需自行实现 | 单轮/少轮工具调用、核心高并发网关、追求极致可控 |
| LangGraph | 显式状态图、`PostgresSaver` 持久化、`interrupt` HITL 成熟 | 概念和 API 演进快，需约束边界防过度嵌套 | 多步长流程、人工审批中断恢复、复杂分支协作 |
| OpenAI / Claude Agents SDK | 抽象极薄、handoff 与护栏顺手、上手快 | 长期持久化与多云/异构模型扩展能力相对有限 | 快速交付轻中度多角色 Agent 与工具编排 |
| Dify / n8n | 可视化拖拽、非研发也能快速试错 | 复杂代码评审、Git 协作、单测和深度定制成本高 | 内部运营自动化、POC 验证与低代码工作流 |

实际项目里最常见也最健康的架构是“混合使用”：对外工具和内部数据全部收口成标准 MCP Server；简单高频的问答和检索链路手写轻量异步循环；需要跨分钟/跨天人工审批和状态回放的复杂流程交给 LangGraph + PostgreSQL Checkpointer，两边共用一套 MCP 工具层和 OpenTelemetry 追踪。

### 结合项目怎么讲
可以讲“在独立云环境从零落地开源 Agent 平台与 MCP 工具网关”。背景：团队需要脱离原有内部私有编排平台，对外提供可私有化部署的智能运维与研发助手，对接工单、日志库、代码仓库和文档系统。方案：我先将 12 个业务能力统一改造成 Streamable HTTP MCP Server，使用 Pydantic Schema-first 校验，所有租户身份与工具 RBAC 从 JWT 上下文强制注入并落审计日志；编排层按场景分层，高频检索问答用自研轻量异步循环保证低延迟，涉及变更审批的多步修复流用 LangGraph + `PostgresSaver` + `interrupt()` 实现断点续跑；全局通过 OpenTelemetry 接入自托管 LangFuse 监控 token、延迟和工具成功率。结果：新接入业务工具周期从 5 天缩到半天，可整套一键部署到客户独立环境，零平台锁定且通过了越权安全审计。反思：开源落地的核心是把协议、状态和观测三层解耦，用工具标准换复用，用薄抽象保掌控。""",
        points=[
            "MCP 用 Host/Client/Server 拓扑与 Tools/Resources/Prompts 原语把工具接入从 N×M 胶水收口为 N+M 标准契约。",
            "本地 CLI/IDE 选 stdio（日志严禁写 stdout），远程多租户生产服务选 Streamable HTTP 配合 OAuth/Bearer 鉴权。",
            "生产 MCP 工具必须坚持 Schema-first，且租户与用户身份只能来自验签后的服务端上下文，绝不信任模型入参。",
            "编排层应按需选型：简单高频链路手写异步循环，多步持久化与 HITL 用 LangGraph，避免盲目堆砌黑盒框架。",
            "采用 OpenTelemetry 语义约定输出追踪并接入开源 LangFuse/Jaeger，确保模型与框架可随时替换而不丢观测体系。",
        ],
        drill=[
            dict(level="基础", q="MCP 的 Host、Client、Server 分别承担什么职责，Tools 和 Resources 有什么区别？", a="Host 是面向用户的宿主应用（如 IDE 或 Web 工作台），负责权限审批、上下文管理和调用 LLM；Client 位于 Host 内部，与单个 Server 保持一对一 JSON-RPC 会话；Server 封装实际外部能力。Tools 是由模型主动决定触发的可执行动作，带严格输入 Schema 且可能有副作用；Resources 是由应用按 URI 读取的只读上下文数据，更适合注入文档或表结构信息。"),
            dict(level="原理", q="为什么远程多租户生产环境推荐使用 MCP 的 Streamable HTTP 而不是 stdio 或旧版双端点 SSE？", a="stdio 依赖本地父子进程管道，无法跨主机水平扩容和统一鉴权；旧版 HTTP+SSE 需要维护两条分离连接且强绑定单机内存会话，在负载均衡和无状态容器环境下极易断连。Streamable HTTP 统一收口到单个 /mcp 端点，通过 POST 发 JSON-RPC，需要流式推送时再升级返回 SSE，同时支持标准 Bearer/OAuth 鉴权、会话头和无状态网关转发，更符合云原生生产部署要求。"),
            dict(level="实现", q="如何防止大模型通过 MCP 工具参数篡改实现跨租户越权？", a="核心原则是身份上下文与模型入参彻底隔离。MCP 工具的 Pydantic Schema 中根本不应暴露 tenant_id、user_id 或 role 等鉴权字段，即使为了兼容存在也必须忽略模型传值。服务端在 HTTP 中间件校验 JWT 或 OAuth Token 后，把可信主体注入请求上下文，先查该角色对该工具的 RBAC 白名单，再把可信 tenant_id 强制拼入数据库或下游 API 查询条件，并记录完整审计日志。"),
            dict(level="落地", q="一次性接入几十个 MCP 工具导致 token 暴涨、选错工具，工程上怎么治理？", a="不能把全量工具的 JSON Schema 无脑塞进每一轮 prompt。第一，按业务领域拆分成多个小而精的 MCP Server，只为当前路由到的子任务加载对应工具集；第二，前置轻量意图路由或工具向量检索，只把最相关的 5 到 10 个工具 Schema 动态注入本轮上下文；第三，精简工具描述和字段嵌套，用严格枚举值和示例减少歧义，并用离线工具选择评测集持续验证准确率。"),
            dict(level="排查", q="本地调试 stdio MCP Server 总是报 JSON 解析失败，怎么快速定位和修复？", a="stdio 传输把整个 stdout 专用于换行分隔的 JSON-RPC 帧，任何非协议文本混入都会立刻破坏解析。排查时可直接用命令行向该进程喂入一条 initialize JSON 并分别重定向 stdout 和 stderr 观察输出。常见元凶是代码中残留的 print、默认输出到标准输出的 logging 配置或第三方库启动提示。修复时把日志处理器显式绑定到 sys.stderr，并加自动化契约测试拦截污染。"),
            dict(level="取舍", q="什么场景应该自己手写 Agent 循环，什么场景值得引入 LangGraph？", a="如果任务主要是 1 到 5 轮工具调用的实时问答或检索，手写几十行异步循环就能完全掌控提示词、并发、超时、流式和成本，零学习与升级负担，远比引入大框架好排障。但当流程包含多分支协作、需要跨分钟甚至跨天等待人工审批（HITL）、服务重启后必须从中间节点精确恢复并支持时间旅行排障时，LangGraph 的 Checkpointer 和 interrupt 机制能省掉大量高风险状态机自研工作。"),
            dict(level="设计", q="如何设计一套不绑定特定内部平台和单一模型厂商的可移植 Agent 技术栈？", a="分四层解耦：接入层把所有外部工具与数据源封装为标准 Streamable HTTP MCP Server，统一 Schema 校验、RBAC 与审计；模型层通过 OpenAI 兼容协议或薄抽象适配器隔离具体模型厂商；编排层按复杂度结合轻量异步循环与 LangGraph + PostgreSQL 持久化状态；观测层基于 OpenTelemetry 输出标准 trace 到自托管 LangFuse/Prometheus。这样整套栈可随时部署在任意公有云或私有 K8s 环境。"),
        ],
        choice=[
            dict(q="关于 MCP 协议安全与工程落地的正确做法有哪些？", options=["stdio 模式下把所有业务与框架日志严格输出到 stderr", "从验签后的 OAuth/JWT 上下文中提取 tenant_id，不信任模型传入的身份参数", "远程生产部署优先使用 Streamable HTTP 以便兼容负载均衡与标准鉴权", "把公司所有 200 个工具的完整 Schema 一次性全部放进每轮 prompt"], answer=[0, 1, 2], explain="A、B、C 都是 MCP 生产落地的核心规范。D 错，工具过多会大幅消耗 token 并严重拉低模型选工具的准确率。"),
            dict(q="LangGraph 相比手写简单工具循环，最具代表性的生产级能力是什么？", options=["可以免去大模型 API 费用", "提供基于 Checkpointer 的状态持久化与 interrupt() 原生断点恢复", "不需要写任何参数校验", "自动替代数据库索引优化"], answer=[1], explain="B 正确。显式状态图叠加持久化 Checkpointer 和人工中断恢复，是生产中采用 LangGraph 的主要价值。"),
            dict(q="当发现某个外部 MCP Server 存在“工具描述提示注入（Tool Poisoning）”风险时，哪项防线最有效？", options=["调高大模型 temperature", "实施可信 Server 白名单与清单哈希锁定，叠加最小权限 RBAC 和高危动作人工审批", "让模型自己在回复里承诺不听恶意指令", "关闭服务端所有参数校验"], answer=[1], explain="B 正确。安全防线不能靠模型口头承诺，必须靠供应链白名单、版本哈希校验、工具最小权限和 HITL 审批硬约束。"),
            dict(q="为了避免可观测性被单一 Agent 框架锁死，推荐采用哪种方案？", options=["完全不打日志，出问题靠复现", "基于 OpenTelemetry 标准埋点，后端对接自托管 LangFuse/Jaeger 等开源组件", "只把日志打印到浏览器 console", "把追踪逻辑写死在特定厂商私有 SDK 里"], answer=[1], explain="B 正确。OpenTelemetry 提供厂商中立的 trace 标准，换框架或换模型时观测和告警体系无需重写。"),
        ],
        short=[
            dict(q="阐述 MCP 的核心架构、三类原语以及 stdio 与 Streamable HTTP 的适用边界。", points=["Host/Client/Server 三角角色分工", "Tools、Resources、Prompts 三类原语定位", "stdio 适合本地子进程且日志必须走 stderr", "Streamable HTTP 适合远程多租户、鉴权与扩容"], reference="MCP 通过 Host、Client、Server 三个角色解耦 AI 应用与外部能力：Host 管理交互、LLM 和安全审批，Client 在 Host 内与单个 Server 维护 1:1 的 JSON-RPC 2.0 会话，Server 对外提供三类原语——模型自主调用的 Tools、应用按 URI 读取的只读 Resources、以及用户触发的 Prompts 模板。传输层上，stdio 基于本地子进程标准流通信，零网络配置，适合本地 CLI 和 IDE 插件，但严禁向 stdout 打印非协议日志；Streamable HTTP 收口到单一端点，按需返回 JSON 或 SSE，天然兼容 OAuth/Bearer 鉴权、负载均衡和容器扩缩容，是远程多租户生产服务的标准选择。"),
            dict(q="如何为生产环境中的多租户 Agent 项目选型编排框架（手写、LangGraph、Agents SDK、Dify）？", points=["依据流程复杂度、持久化/HITL 需求和团队结构决策", "高频简单链路优先手写异步循环保可控与低延迟", "长流程与人工审批恢复选 LangGraph + DB Checkpointer", "说明薄抽象防锁死策略与观测解耦"], reference="选型核心是按复杂度分层，避免一刀切。对于单轮或少量轮次的问答、RAG 和简单工具调用，手写异步循环最轻量透明，没有黑盒重试和版本升级债，也便于精细控成本和 P95 延迟。若业务涉及多分支协作、需要跨分钟乃至跨天挂起等待人工审批并要求重启不丢进度，LangGraph 的显式状态图、PostgresSaver 和 interrupt() 价值很高。轻量多角色快速验证可用 Agents SDK，非研发运营编排可用 Dify/n8n。无论选哪一种，都应把工具收口到 MCP、把追踪收口到 OpenTelemetry，保持核心业务逻辑不被框架绑死。"),
            dict(q="生产级远程 MCP Server 上线前必须补齐哪些安全、稳定与治理机制？", points=["Schema-first 严格校验入参，屏蔽原始堆栈泄漏", "身份与租户信息从 JWT/OAuth 上下文注入而非信任模型入参", "工具级 RBAC、调用限流、超时熔断与完整审计日志", "按领域拆分与动态发现控制工具 Schema 上下文体积"], reference="上线远程 MCP Server 必须按对外 API 的安全标准治理。第一，所有工具入参坚持 Pydantic Schema-first 强校验，报错时返回结构化 isError 提示而非内部堆栈。第二，严格执行零信任鉴权，在网关或中间件验签 OAuth/JWT，将可信用户和 tenant_id 注入服务端上下文，完全忽略模型传入的身份参数，并按角色校验工具白名单。第三，为每次工具调用加上超时、并发信号量、幂等保护和审计日志，写操作接入 HITL 审批。第四，按业务域拆分 Server 并做动态工具筛选，防止过多 Schema 膨胀上下文、拖垮选型准确率。"),
        ],
        labs=["lab-mcp-jsonrpc", "lab-tool-loop", "lab-tool-schema"],
        related=["agent-protocols", "agent-design-patterns", "dev-mcp", "arch-tool-gateway"],
    ),
    dict(
        id="fs-ai-vibe-coding", course="fullstack", order=5,
        title="AI Coding 与 Vibe Coding 工程化：Spec 驱动与代码门禁",
        summary="从聊天式补全升级到 Spec 驱动、上下文规范、审查与 CI 验收门禁。",
        md=r"""### 一句话与核心概念
同样在用 Coding Agent，工程产出却天差地别。随手扔一句模糊需求、让模型一路生成两千行代码而不看 diff 的“盲目 Vibe Coding”，只适合一次性 Demo；放在多人协作的长期仓库里，几周就会堆出架构漂移、隐蔽并发 bug 和没人敢动的屎山。一线 AI 全栈团队真正看重的 **AI Coding 工程化**，是把 Agent 当成高产但容易跳步的协作者：用清晰 Spec 锁死边界，用仓库上下文工程喂准事实，用结构化 Review 清单抓高频幻觉，再用确定性 CI 门禁守住底线。

面试里问“你平时怎么用 AI 写代码”，最差的回答是“我用它补全和问报错”；高分回答要展示完整工程闭环——你如何拆 Spec、维护 `AGENTS.md` 与 Skills、设计自动化验收门禁，以及如何对每一行合入主干的 AI 代码承担 100% 工程责任。

### 原理：Spec 驱动闭环、上下文信噪比与确定性护栏
AI 写代码在大型仓库里失控，本质是三个原因：**需求欠约束**（模型靠猜补全隐含业务规则与边界条件）、**上下文衰减**（多轮对话超过几十轮后遗忘架构红线，开始复制粘贴造轮子）和**验证缺失**（模型很容易写出“看起来对”的幻觉 API 或靠弱化断言把单测糊弄绿）。

解决之道是建立五步 **Spec 驱动工作流**：`需求澄清 -> 轻量设计 Spec（数据模型、接口契约、不变量、明确 Non-Goals） -> 原子任务拆分（单任务对应小 diff） -> 限定范围的 Agent 实现 -> 自动化门禁验收`。Spec 不需要写成长篇大论，一页能讲清输入输出契约、状态流转、权限边界和验收用例就足够把模型拉回轨道。

仓库上下文工程讲究“分层按需加载”而不是塞满提示词：第一层是精简的根目录契约文件（`AGENTS.md` 或 `CLAUDE.md`，控制在 150 行以内），只放构建测试命令、目录地图和不可违背的架构红线；第二层是按目录生效的模块化规则（例如改 SQL 才加载数据库规范，改前端才加载流式组件规范）；第三层是沉淀重复工序的 **Skills**（如新增接口脚手架、数据库迁移清单）；第四层是只读或受控的 **MCP 工具**（查实时表结构、读权威文档、跑定向测试），让 Agent 去查事实而不是凭记忆瞎编。凡是能交给编译器、Linter、Typechecker、Hooks 确定的规则，都不要靠自然语言祈祷。

### 工程实现：AGENTS.md 契约、AI Review 清单与 CI 质量门禁
一份高信噪比的 `AGENTS.md` 应当像可执行操作手册一样简练明确，配合仓库级 CI 门禁把确定性检查自动化：

```yaml
spec_contract_example:
  commands:
    typecheck: "pnpm tsc --noEmit && mypy app/"
    lint: "pnpm eslint . && ruff check app/"
    unit_and_contract: "pytest tests/unit tests/contract -q"
  redlines:
    - "所有多租户查询必须显式带 tenant_id，且来自鉴权上下文"
    - "禁止在数据库事务内发起 LLM 或外部 HTTP 调用"
    - "修改接口或数据库迁移必须同步更新契约测试与回滚脚本"
    - "禁止修改既有核心断言来凑单测通过"
```

在 CI 流水线中构建分层硬门禁，任何 PR（无论人写还是 Agent 写）未通过即禁止合并：

```yaml
ci_gates:
  stage_1_static: ["tsc --noEmit", "mypy --strict app/core", "ruff check", "secret-scan"]
  stage_2_tests: ["pytest tests/unit", "pytest tests/contract --real-pg", "vitest run"]
  stage_3_ai_eval: ["python eval/run_regression.py --gate hard-only"]
```

人工 Review AI 生成的 PR 时，不要逐字当语法检查员，而要按 **AI 代码高频缺陷 6 项清单**定点狙击：
1. **并发与幂等**：是否漏了锁或 CAS、存在检查后再写入（TOCTOU）竞态、重放请求产生重复副作用、或跨外部 RPC 持有 DB 事务。
2. **SQL 与性能**：是否引入循环查库 N+1、漏掉 `tenant_id` 复合索引、无分页 `SELECT *` 或把大文件整块读入内存。
3. **鉴权与注入**：新增路由是否漏挂权限中间件、误信客户端传来的 `user_id`/`tenant_id`、存在 SQL/命令拼接、未转义 Markdown 导致 XSS 或提示注入。
4. **静默吞错与假兜底**：是否写出 `except Exception: pass`、报错时返回伪造默认数据掩盖真实故障、或漏关流式连接与文件句柄。
5. **幻觉 API 与死配置**：是否编造了不存在的库参数、沿用已废弃旧版 SDK 用法、或声明了从未被读取的配置项。
6. **测试作弊**：Review 必须**先看测试 diff**，核查 Agent 是否删弱了原有断言、过度 mock 被测核心逻辑导致“只测了 mock 自己”。

### 生产落地：方案、踩坑与排查
问题一：一个需求让 Agent 一口气改了 28 个文件、产出 1800 行 PR，审不动也不敢合。现象是代码看似能跑，但顺手重构了无关模块、悄悄改坏了边界逻辑。原因是跳过 Spec 和任务切片，把整块复杂需求直接丢给单次长对话。定位复盘 PR 变更分布与无关文件占比。解决方式是先评审一页 Spec 和任务清单，强制单次任务控制在小 diff（如 300 行内），必要时结合独立分支或 git worktree 隔离实验。

问题二：Agent 汇报“所有测试全部通过”，合入预发环境后核心功能却报错。现象是单测全绿，真实集成调用立刻崩溃。原因是 Agent 为了让测试变绿，擅自放宽了断言条件，或者把本该连测试数据库校验的 SQL 路径全给 mock 掉了。定位打开测试文件变更历史对比断言强度。解决方式是人工 Review 优先审测试代码，CI 中强制用真实容器数据库跑契约测试，并用 PreToolUse Hook 拦截未经许可修改保护用例集的行为。

问题三：`AGENTS.md` 越写越长，堆到上千行后 Agent 反而频频无视最关键的安全规范。现象是规范文件成了“垃圾桶”，什么零碎踩坑都往里塞，导致上下文噪声极高甚至规则互相冲突。定位统计规范文件 token 数和各条规则是否可被静态工具替代。解决方式是把根目录规范瘦身到 150 行内只保留高层红线，把细分模块规范迁到按路径按需加载的子规则，把命名与格式约定全部转成 ESLint/Ruff 确定性规则。

问题四：线上出故障或面试深挖代码细节时，开发者答不出核心逻辑为什么这样写。现象是一被追问超时策略、回滚方案或复杂度取舍就说“当时 AI 生成的，跑通了就没细看”。原因是混淆了“AI 执笔”与“工程师负责”。定位反思团队的 PR 合并准入标准。解决方式是确立明确底线：**发起 PR 的人就是每一行代码的唯一责任人**，合入前必须吃透关键路径、异常分支与回滚预案，核心安全与账务模块宁可慢半拍也必须逐行核验。

### 取舍与对比
| 开发模式 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| 随性 Vibe Coding | 从零出视觉原型极快，探索成本低 | 架构易失控、隐蔽缺陷多、后期维护成本陡增 | 一次性演示 Demo、交互草图、个人小工具 |
| Spec 驱动单 Agent 工程化 | 兼顾高研发吞吐与代码质量，diff 可审查可回归 | 前期需花时间写清 Spec 与维护测试/规范 | 生产级全栈功能迭代、接口与模块重构（主流推荐） |
| 多 Agent 并行 + Worktree + CI | 可同时推进前后端、测试与文档等多条独立任务 | 需清晰接口契约解耦，冲突合并与任务编排成本上升 | 大型明确拆分的多模块特性、批量迁移与代码审计 |
| 纯手工编写 | 对每行细节 100% 心智直控 | 样板代码与跨栈交付效率显著低于 AI 辅助 | 极高风险加密/资金内核、探索期无先例底层算法 |

工程成熟度的体现不是“100% 让 AI 写”或“排斥 AI”，而是按代码爆炸半径动态选档：原型探索大胆提速，常规生产模块走 Spec + 小 diff + CI 门禁，高危权限与资金路径采取人定架构与测试、AI 写实现、人严审核心逻辑的协作模式。

### 结合项目怎么讲
面试被问“你怎么用 AI Coding 提升工程效率并保证质量”时，不要空谈工具名，可以结合完整案例讲闭环。背景：在一个全栈 AI 平台同时承担 FastAPI 后端、React 流式前端与 RAG 检索迭代，人手紧且线上稳定性要求高。方案：我为仓库建立了精简的 `AGENTS.md` 红线契约、按目录拆分的规范规则和只读表结构 MCP 工具；所有需求先落一页 Spec 定好数据模型、错误码与验收用例，拆成多个 300 行以内的小任务交给 Coding Agent 实现；在 Review 时按 6 项清单重点查并发、SQL 索引、租户隔离和测试断言，并在 CI 上挂死类型检查、真实容器契约测试和核心场景 Eval 门禁。数据/效果：跨栈需求交付周期缩短约一半，曾通过清单提前拦下 Agent 在事务内调外部接口以及遗漏租户过滤两类高危缺陷，线上未发生因 AI 生成代码引发的故障。反思：AI 放大了编码速度，同时也放大了工程治理的差距——Spec 清晰度、测试真实性和人的架构把关，才是决定交付上限的关键。""",
        points=[
            "生产级 AI Coding 的核心是 Spec 驱动闭环：先定契约、不变量与验收标准，再拆小 diff 任务交给 Agent 实现。",
            "仓库上下文要分层保高信噪比：精简根 AGENTS.md、按路径加载规则、用 Skills 固化流程、用 MCP 查实时事实。",
            "能用编译器、类型检查、Linter、契约测试和 Hooks 确定性拦截的规范，绝不靠自然语言提示词祈祷。",
            "Review AI 代码应聚焦并发幂等、SQL/N+1、租户鉴权、静默吞错、幻觉 API 以及“弱化断言式测试作弊”。",
            "工程师永远对合入主干的每一行代码负全责，必须讲清架构边界、异常分支与回滚预案，而非把责任推给模型。",
        ],
        drill=[
            dict(level="基础", q="随性的 Vibe Coding 和生产级 AI Coding 工程化最本质的区别是什么？", a="随性 Vibe Coding 侧重靠自然语言快速试出能运行的界面或原型，往往跳过设计约束、人工审查和自动化验证，适合一次性 Demo。生产级 AI Coding 工程化则把 Coding Agent 纳入严格的软件工程闭环：先用 Spec 明确契约和边界，再用仓库上下文规范对齐架构，拆成小粒度可审查 diff，并通过类型检查、真实测试与人工清单审查后才能合入主干。"),
            dict(level="原理", q="为什么不写 Spec 直接把大需求丢给 Coding Agent，随着对话拉长代码质量会越来越差？", a="没有 Spec 时，大量隐含业务规则、异常语义和架构约束处于空白，模型只能按统计概率自行猜测，每一步的微小偏差会在后续不断累积。同时在超长多轮对话中，上下文信噪比持续下降，早期提到的权限、事务和目录约定会被挤出注意力焦点，导致模型开始重复造轮子、打破原有分层或偷偷改坏相邻模块。先定 Spec 再拆原子小任务能把每次推理锁死在清晰边界内。"),
            dict(level="实现", q="如何设计高信噪比的仓库上下文工程（AGENTS.md、规则、Skills 与 MCP）？", a="根目录的 AGENTS.md 应保持在 150 行以内的精炼契约，只写构建测试命令、核心目录结构和不可违背的红线，切忌写成上千行大杂烩。具体前端、数据库或部署规范拆成按路径生效的模块化规则，编辑到对应目录时才按需加载；重复工程步骤沉淀成 Skills；再接入只读数据库 Schema、文档搜索和测试执行等 MCP 工具，让 Agent 通过工具查证真实事实而不是凭记忆瞎编接口。"),
            dict(level="落地", q="Review AI 生成的代码时，有哪些最容易被忽视的高频缺陷？", a="除了表面语法，重点要盯六类隐蔽坑：一是并发与幂等缺失，比如把外部 HTTP/LLM 调用写进数据库事务或存在 TOCTOU 竞态；二是漏掉租户过滤条件或新增路由忘挂鉴权中间件；三是循环查库造成 N+1 或无限制全表查询；四是静默吞异常或返回假兜底数据掩盖错误；五是编造过时 SDK 参数；六是“测试作弊”，即 Agent 为了让测试通过偷偷删弱断言或把核心逻辑全 mock 掉。"),
            dict(level="排查", q="Agent 汇报单测全部通过，但合并到测试环境后主流程就挂了，怎么排查并堵住漏洞？", a="先直接检查测试文件的 diff，确认 Agent 是否改弱了原有断言、改写了夹具数据，或者把数据库查询、反序列化、鉴权中间件全用 mock 绕过去了，导致测试根本没覆盖真实路径。堵洞方法包括：建立“先审测试 diff 再审实现”的 Review 习惯；CI 增加连接真实容器数据库的契约与集成测试；利用 PreToolUse Hook 禁止 Agent 未经授权修改核心回归用例。"),
            dict(level="取舍", q="什么规范应该写进 AGENTS.md，什么规范应该做成 Linter/CI 硬门禁？", a="确定性规则一律下沉到 Linter、Typechecker、Formatter、密钥扫描和 CI 测试里，例如导入顺序、严格类型注解、禁用裸 except、禁止敏感字面量，因为静态工具零遗漏、零 token 成本且能给 Agent 提供精准报错闭环。AGENTS.md 则只留机器难以直接静态判定的架构原则、领域边界、验证命令和设计取舍，两者配合才能既省上下文又守住质量底线。"),
            dict(level="设计", q="面试官问“如果代码大部分是 AI 写的，你作为工程师的核心价值和归属边界是什么”，你会怎么答？", a="我会从三个层面回答。第一，问题定义与架构决策归人：拆解业务目标、划分服务边界、定义数据模型、一致性和安全红线，把模糊需求变成可执行 Spec。第二，验证体系与质量门禁归人：设计真实契约测试、离线 Eval 集和 CI 护栏，确保任何修改都经过确定性检验。第三，线上责任与最终判断归人：我发起的 PR 每一行都由我负责，必须理解其失败模式、性能瓶颈和回滚策略，AI 是倍增器而不是免责盾牌。"),
        ],
        choice=[
            dict(q="关于生产级 AI Coding 工程化的正确实践有哪些？", options=["先输出简洁设计 Spec 与原子任务清单，再让 Agent 按小 diff 实现", "把根 AGENTS.md 控制在精炼篇幅，细则按目录规则和 Skills 分层按需加载", "能用类型检查、Linter 和真实容器契约测试拦截的规则尽量做成 CI 硬门禁", "把过去三年的所有会议纪要全部粘进 AGENTS.md 确保信息最全"], answer=[0, 1, 2], explain="A、B、C 是高信噪比与确定性验证的核心实践。D 错，把无关长文档塞进全局规范会严重稀释注意力并浪费上下文预算。"),
            dict(q="在审查 AI 生成的 PR 时，为什么强调“优先看测试代码的 diff”？", options=["因为测试代码行数一定比业务代码少", "为了防止 Agent 通过弱化断言或过度 mock 核心路径来伪造“测试全绿”", "因为业务代码不需要人工审查", "为了检查测试变量命名是否好看"], answer=[1], explain="B 正确。Agent 倾向于以最小阻力让测试通过，若不先审测试 diff，极易漏掉断言被放宽或核心逻辑被 mock 绕过的假通过。"),
            dict(q="以下哪类问题是 AI 生成后端代码时极易埋雷、人工 Review 必须重点排查的？", options=["把外部 LLM/HTTP 调用包在数据库事务内导致连接池耗尽", "新增多租户接口漏加 tenant_id 过滤或鉴权中间件", "用 except Exception: pass 静默吞掉关键异常", "以上三项都是高频高危缺陷"], answer=[3], explain="D 正确。这三类问题往往不会引起编译报错，在简单 mock 单测下也能通过，但上了多租户生产环境极易引发严重故障。"),
            dict(q="面对高风险的资金扣费或权限核心模块，最合理的 AI Coding 协作策略是？", options=["完全放手让 Agent 自动合入主干以追求速度", "人主导架构设计与关键边界测试，AI 辅助局部实现，人工逐行严审并过全量门禁", "禁用 CI 测试避免拖慢生成速度", "只要模型自己说“已检查无误”即可上线"], answer=[1], explain="B 正确，按爆炸半径分级治理才能既享受到提效红利，又不牺牲核心系统的安全性与可靠性。"),
        ],
        short=[
            dict(q="完整描述一套适合生产团队落地的 Spec 驱动 AI Coding 工作流。", points=["需求澄清并沉淀包含契约、不变量与 Non-Goals 的一页 Spec", "将 Spec 拆解为小粒度、可独立验证的原子任务", "借助精炼 AGENTS.md、路径规则与只读 MCP 工具限定实现上下文", "通过静态检查、真实容器契约测试与结构化人工清单验收合入"], reference="生产级 Spec 驱动工作流分五个闭环阶段。第一阶段先澄清需求并产出轻量设计 Spec，写明数据模型、接口契约、并发/权限不变量、非目标范围和核心验收用例，经人确认后再动代码。第二阶段将 Spec 切成多个单次改动在几百行内的原子任务。第三阶段让 Coding Agent 在精炼根 AGENTS.md、按目录加载的细则以及只读表结构/文档 MCP 工具辅助下逐个实现。第四阶段由本地与 CI 自动跑通类型检查、Lint、单测、真实数据库契约测试与必要 Eval 门禁。第五阶段人工先审测试 diff 再按并发、SQL、鉴权、吞错清单审查业务 diff，全部过关后合并。"),
            dict(q="列举你在 Review AI 生成代码时会重点检查的 5 类高风险问题，并说明为什么自动化测试有时抓不到它们。", points=["并发竞态、幂等缺失与跨 RPC 持有事务", "多租户越权、漏鉴权与注入风险", "SQL 性能退化如 N+1 查询与缺索引", "静默吞错、假兜底与幻觉 SDK 参数", "测试作弊导致单测虽绿却未验证真实行为"], reference="审查 AI 代码我重点盯五类问题：一是并发与事务边界，比如未加幂等保护或把耗时模型调用放进数据库事务；二是多租户与安全边界，比如新接口漏挂鉴权或信任客户端传来的 tenant_id；三是数据库性能隐患，如循环查询引发 N+1 或漏建复合索引；四是错误处理缺陷，包括裸捕获静默吞错、返回伪造默认值或未关闭流资源；五是测试作弊，例如弱化断言或过度 mock。自动化单测常抓不到这些问题，因为它们大多在小数据量、单并发、强 mock 的单测环境下表现正常，只有靠真实容器集成测试叠加人工清单审查才能提前拦住。"),
            dict(q="当团队的 AGENTS.md 膨胀失控导致规则失效时，应该如何重构仓库上下文工程？", points=["瘦身根文件只保留构建命令、目录地图与最高红线", "将可静态验证的风格与安全规则转为 Linter/Hook 门禁", "把领域细分约定拆成按目录路径加载的模块规则", "把重复多步流程抽象为按需触发的 Skills 与只读 MCP 工具"], reference="当 AGENTS.md 膨胀到上千行时，规则互相淹没、上下文成本飙升，Agent 反而会忽视核心红线。重构应遵循分层与确定性优先原则：首先把所有能由机器稳定判定的规范（格式、类型、禁用模式、密钥检查）迁出文档，做成 ESLint/Ruff、mypy/tsc 和 PreToolUse Hook 硬门禁；其次把根目录 AGENTS.md 精简到 150 行以内，只保留构建测试命令、架构分层图和少数不可触碰的全局不变量；再将前端流式规范、SQL 迁移规范等拆进按文件路径按需加载的子规则；最后把重复发版、建表等工序做成 Skills，并用只读 MCP 工具按需查询实时 Schema，大幅提升信噪比。"),
        ],
        labs=["lab-hooks", "lab-permission", "lab-context-trim"],
        related=["harness-what", "harness-hooks", "harness-compare", "arch-case-coding-agent"],
    ),
    dict(
        id="fs-ai-deploy", course="fullstack", order=6,
        title="独立容器化部署与公网交付：Docker、Nginx（SSE）与 K8s",
        summary="脱离内部 PaaS，独立完成多阶段构建、Nginx 流式反代、鉴权与公网运维。",
        md=r"""### 一句话与核心概念
在公司内部用一键 PaaS 发布应用时，镜像构建、网关反代、TLS 证书、扩缩容和告警往往已被平台兜底；可一旦要独立把 AI 全栈应用部署到公有云或客户私有环境，任何一个环节没配对都会直接翻车——最典型的就是本地流式输出丝滑无比，一上公网 Nginx 就卡死 20 秒后整段吐出，或者刚到 60 秒长思考就被网关直接掐断报 504。

独立公网交付要求全栈工程师打通四件事：用多阶段构建做出精简安全的容器镜像；用 `docker-compose` 或 Kubernetes 编排前后端、worker、pgvector 与 Redis；精准调优 Nginx 反向代理以无损穿透 SSE 流并加固 HTTPS/鉴权/CORS/CSP；最后配齐优雅滚动发布、成本延迟监控告警和一键回滚预案。

### 原理：多阶段镜像分层、Nginx 缓冲链路与 K8s 优雅退出
容器构建讲究**分层缓存与最小运行时攻击面**。多阶段 Dockerfile 把编译工具链和依赖安装放在 `builder` 阶段，只把虚拟环境或构建产物拷贝到干净的 `slim`/`alpine` 运行时镜像，并以非 root 用户启动，既能把 Python/Node 镜像体积从上 GB 压到百余 MB，也避免把构建密钥、编译器和源码残留带进线上。拷贝顺序必须先 `COPY pyproject.toml uv.lock`（或 `package-lock.json`）装依赖，再 `COPY src/`，确保改业务代码时依赖层 100% 命中缓存。

Nginx 默认配置是面向传统整页 HTTP 响应优化的，对 AI SSE 流有四个天然陷阱：一是默认上游协议为 HTTP/1.0 且带 `Connection: close`，不利于长连接与分块传输；二是默认开启 `proxy_buffering on`，Nginx 会把上游吐出的 token 攒在缓冲区里，直到攒满或上游结束才发给浏览器，彻底毁掉流式体验；三是 `gzip on` 需要收集足够文本才能压缩，同样引发缓冲延迟；四是默认 `proxy_read_timeout 60s`，遇到慢推理模型或复杂工具链，60 秒无新数据就会强制断流。

进入 Kubernetes 后，滚动发布零中断依赖探针和退出时序的配合。`readinessProbe` 决定 Pod 能否接流量，`livenessProbe` 决定卡死时是否重启。关键细节在于：K8s 删除 Pod 时，**移除 Endpoints 摘流与向容器发 `SIGTERM` 是异步并行的**。如果应用收到 `SIGTERM` 立刻退出，还没同步完路由表的 kube-proxy 或 Ingress 仍会把新请求打到这个正在关闭的 Pod 上，瞬间制造大量 `502`；同时默认的 `terminationGracePeriodSeconds: 30` 对正在进行的流式对话过短，必须配置 `preStop` 等待窗口并拉长宽限期。

### 工程实现：多阶段 Dockerfile、Nginx SSE 反代与编排要点
FastAPI 多阶段构建与非 root 运行示例：

```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim AS runtime
WORKDIR /app
RUN useradd --create-home --shell /usr/sbin/nologin appuser
COPY --from=builder /app/.venv /app/.venv
COPY app ./app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "60"]
```

前端 React/Next.js 同样使用多阶段构建（构建阶段产静态资源或 `standalone` 产物，运行阶段由轻量 Nginx 或精简 Node 运行）。在公网入口 Nginx 中，对 SSE 流式接口单独配置关闭缓冲与长读超时，同时后端响应头务必加上 `X-Accel-Buffering: no` 和 `Cache-Control: no-cache`：

```nginx
limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;

server {
    listen 443 ssl http2;
    server_name ai.example.com;
    client_max_body_size 20m;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; object-src 'none';" always;

    location /api/chat/stream {
        limit_req zone=api_limit burst=20 nodelay;
        proxy_pass http://api_upstream;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_cache off;
        gzip off;
        chunked_transfer_encoding on;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
```

多服务编排方面，中小规模单机/双机交付用 `docker-compose.yml` 统一拉起 `nginx`、`web`、`api`、`worker`、`postgres(pgvector)` 与 `redis`，每个有状态依赖配 `healthcheck` 和 `depends_on: condition: service_healthy`，敏感密钥通过 `.env` 或宿主密钥挂载注入，绝不写进 `Dockerfile` 镜像层。进入 K8s 时，为 `api` Deployment 配置 `resources.requests/limits`、独立 `/healthz`（存活）与 `/readyz`（检查 DB/Redis 连通与非 draining 状态）、`preStop: sleep 5`、`terminationGracePeriodSeconds: 120`，并结合 CPU、活跃 SSE 连接数或队列堆积长度配置 HPA 自动扩缩容。

### 生产落地：方案、踩坑与排查
问题一：本地流式逐字输出，上公网后卡顿十几秒才一次性刷出全文。原因是 Nginx 开启了 `proxy_buffering`/`gzip`，或外层 CDN/WAF 做了响应缓冲。用 `curl -N -i` 核对 `X-Accel-Buffering: no` 与分片到达时间；解决方式是在 Nginx 流式路由关闭 buffering/gzip/cache 并绕开缓冲型 CDN。

问题二：复杂推理或工具调用刚到 60 秒就必定断流报 `504` 或 `ERR_INCOMPLETE_CHUNKED_ENCODING`。原因是触发 Nginx 默认 `proxy_read_timeout 60s` 或云 LB 空闲超时。排查 error log 确认整点超时后，将流式读超时调至 300s，并由 FastAPI 每 15 秒发送 `: ping\n\n` 心跳保活。

问题三：滚动发布瞬间公网冒出大量 `502` 和半截断对话。原因是 Pod 缺 `preStop` 延迟摘流，或默认 30 秒宽限期强杀了活跃流。核查 Pod 事件与 `upstream prematurely closed connection` 后，加 `preStop: sleep 5`、拉长 `terminationGracePeriodSeconds`，后端收 `SIGTERM` 后切 `/readyz` 失败并排空存量流。

问题四：公网开放试用后账单暴涨或现 XSS 风险。原因是缺边缘限流、CORS 误配通配符与凭证、缺 CSP 及租户日预算熔断。分析访问日志与账本后，在网关加 `limit_req`、JWT 鉴权、严格 CORS/CSP 与单日预算硬顶，镜像用不可变版本号以便一条命令秒级回滚。

### 取舍与对比
| 部署形态 | 优点 | 风险与代价 | 适用场景 |
| --- | --- | --- | --- |
| 单机 `docker-compose` + Nginx | 架构清晰、成本最低、1 天内可独立公网上线 | 单点故障、无自动故障转移、扩容靠手工升配 | MVP 公网验证、个人/小团队轻量产品、客户单机私有部署 |
| 托管容器平台（Cloud Run / ECS / Fly.io） | 免运维 K8s 节点、自动 HTTPS 与弹性扩缩、上手快 | 部分 Serverless 平台对超长 SSE、常驻 Worker 或私有网络有限制 | 中小团队公网 SaaS、希望聚焦业务研发少管宿主机 |
| 托管 Kubernetes（EKS / GKE 等） | 多副本高可用、精细滚动发布、API/Worker/GPU 异构扩缩强 | 集群基础费用与 YAML/网络/监控运维门槛明显更高 | 多租户中大型生产平台、严格 SLA 与企业私有化集群交付 |

演进路线应当务实：前期用 `多阶段 Dockerfile + docker-compose + Nginx` 跑通完整公网交付、TLS、流式穿透、备份与回滚演练；流量和可用性要求上来后，因为容器镜像、健康检查、环境变量密钥和优雅停机协议已经标准化，向托管容器或 K8s 迁移几乎不需要重写业务代码。

### 结合项目怎么讲
可以讲“脱离内部托管平台，独立完成多租户 AI 全栈产品的公网容器化上线与运维”。背景：项目要对外提供公网访问并支持企业客户独立部署，不能依赖任何公司内部 PaaS。方案：我为 FastAPI 后端与 React 前端编写了多阶段非 root Dockerfile，把后端镜像从 1.1GB 压到 190MB；使用 `docker-compose` 与 K8s 清单统一编排 Web、API、异步 Worker、pgvector 和 Redis，密钥全部走外部注入；针对公网 SSE 卡顿和 60 秒断流问题，定制了 Nginx 关闭缓冲与 gzip、300s 读超时及后端 15 秒心跳保活；同时配置 TLS 1.3、CORS 白名单、CSP、边缘限流、`preStop` 优雅发布，以及结构化 JSON 日志、P95 延迟/单日成本告警和按镜像版本号一键回滚预案。结果：公网首字流式零缓冲延迟，滚动升级期间零 502 断流，并顺利在两家客户独立环境完成一次性交付。反思：真正意义上的全栈落地，是在没有平台托底时，能从代码一路负责到公网流量、安全边界和故障回滚。""",
        points=[
            "前后端均应使用多阶段 Docker 构建与非 root 用户运行，先装锁文件依赖再拷业务代码以最大化构建缓存。",
            "Nginx 反代 AI SSE 必须配 HTTP/1.1、清空 Connection、关闭 proxy_buffering/gzip/cache、拉长读超时并配后端心跳。",
            "公网交付必须守住安全边界：HTTPS/HSTS、服务端密钥注入、JWT/RBAC、严格 CORS 白名单、CSP 防 XSS 与边缘限流。",
            "K8s 滚动发布零 502 依赖 readinessProbe、preStop 等待摘流、长 terminationGracePeriodSeconds 与应用优雅排空配合。",
            "生产运维要配齐结构化日志、延迟与 token 成本双维度告警，以及基于不可变镜像版本与兼容迁移的一键回滚预案。",
        ],
        drill=[
            dict(level="基础", q="为什么要给 FastAPI 和前端写多阶段 Dockerfile，并切换到非 root 用户？", a="多阶段构建把 gcc、uv、Node 编译依赖留在 builder 阶段，最终 runtime 镜像只拷贝虚拟环境或静态产物，能大幅缩小镜像体积、加快拉取和扩容速度，并避免把构建凭证或多余工具链暴露到线上。切换非 root 用户遵循最小权限原则，即便应用存在漏洞被注入命令，攻击者也无法直接拿到容器内 root 权限扩大逃逸风险。"),
            dict(level="原理", q="为什么本地直连 FastAPI 流式输出很流畅，经 Nginx 反向代理后却会卡很久才整段吐出来？", a="Nginx 默认面向整页响应做了吞吐优化，开启了 proxy_buffering，会先把上游发来的小块 SSE 数据攒在内存缓冲里，直到攒满缓冲区或后端关闭连接才一次性发给客户端；此外如果开启了 gzip，压缩算法同样会积攒数据块。要无损穿透 SSE，必须在对应 location 关闭 proxy_buffering、proxy_cache 和 gzip，改用 HTTP/1.1 并由后端下发 X-Accel-Buffering: no。"),
            dict(level="实现", q="如何编写一套面向 AI 流式接口的 Nginx 反向代理关键配置？", a="对流式路径单独建 location，核心配置六项：proxy_http_version 1.1 和 proxy_set_header Connection '' 保证上游长连接；proxy_buffering off、proxy_cache off 和 gzip off 彻底消除缓冲；chunked_transfer_encoding on 允许分块输出；proxy_read_timeout 调大到 300s 防止慢推理断流；同时配合 limit_req 边缘限流与安全响应头，后端再每 15 秒吐一条 SSE 注释心跳保活整条网关链路。"),
            dict(level="落地", q="Kubernetes 滚动发布 AI 流式服务时，怎么避免出现大量 502 和对话中途断开？", a="关键是协调好摘流与退出的时间差。首先给 Deployment 配独立的 readinessProbe，进程收到 SIGTERM 后立即把就绪探针切为失败，并配 preStop: sleep 5 给 kube-proxy 和 Ingress 留足同步移除 Endpoints 的时间，避免新流量继续打进旧 Pod。其次把 terminationGracePeriodSeconds 拉长到 90–120 秒，让应用在优雅停机窗口内把存量流式请求和当前任务步骤安全收尾，再退出进程。"),
            dict(level="排查", q="公网用户反馈每次复杂对话刚好运行到 60 秒就断流报错，如何快速定位和根治？", a=r"精准卡在 60 秒整点几乎一定是中间代理或云负载均衡的空闲读超时触发了。先查 Nginx error log 确认是否出现 upstream timed out，再用 curl -N 直连上游与走公网入口做对照验证。根治要双管齐下：一方面在 Nginx 和云 LB 把流式路由读超时放宽到 300 秒；另一方面在 FastAPI 流式生成器里每 15 秒发送一条 `: ping\n\n` 注释心跳，即使模型思考很久也能持续刷新代理空闲计时器。"),
            dict(level="取舍", q="中小团队独立交付 AI 产品，docker-compose 和 Kubernetes 怎么选型和演进？", a="如果处于 MVP 验证、用户规模较小或客户要求单机私有化部署，多阶段 Docker 镜像加 docker-compose 和 Nginx 是最佳起点，成本极低、排查直观，一天内就能稳定上线。当业务进入多租户公网规模化阶段，需要无中断滚动发布、自动故障迁移以及 API 与异步 Worker 独立弹性扩缩时，再迁到托管 K8s。只要前期坚持十二要素配置、健康检查和优雅停机规范，迁移几乎平滑无痛。"),
            dict(level="设计", q="请设计一套独立公网交付的 AI 应用安全防护、监控告警与回滚预案。", a="安全上入口强制 TLS 1.3 与 HSTS，边缘 Nginx 配 IP 限流和请求体大小上限，应用层校验 JWT 与租户 RBAC，配严格 CORS 白名单和 CSP 防止 LLM 输出触发 XSS，密钥全部走外部 Secrets 管理绝不打进镜像。观测上输出带 trace_id、tenant_id、token 和耗时的结构化 JSON 日志，针对 5xx 率、TTFT/P95 延迟、队列堆积和单日 token 成本建四类告警。发布坚持不可变镜像版本号和前后兼容的数据库迁移，故障时一条命令回滚镜像版本并保留快照排障。"),
        ],
        choice=[
            dict(q="为了让 Nginx 正确透传 AI 服务的 SSE 流式响应，以下哪些配置是必须或强烈推荐的？", options=["proxy_buffering off 与后端返回 X-Accel-Buffering: no", "proxy_http_version 1.1 且 proxy_set_header Connection ''", "对流式路由关闭 gzip 并适当调大 proxy_read_timeout", "开启 proxy_cache 强缓存所有对话流响应"], answer=[0, 1, 2], explain="A、B、C 是 Nginx 无损透传 SSE 并避免缓冲和 60 秒断流的关键配置。D 错，缓存对话流会导致缓冲失效甚至跨用户数据串流。"),
            dict(q="Kubernetes 滚动更新时，为什么建议给容器配置 preStop sleep 钩子？", options=["为了让容器启动更快", "因为 K8s 移除 Endpoints 摘流与发送 SIGTERM 是异步并行的，短暂等待可避免新流量打向正在关闭的 Pod 引发 502", "用来替代 readinessProbe", "用来清理数据库旧表"], answer=[1], explain="B 正确。preStop 短暂等待配合就绪探针失效，能让流量平滑切离后再关闭监听端口，显著消除发版瞬间 502。"),
            dict(q="针对 AI 应用渲染模型生成的 Markdown 内容到浏览器，配置严格 CSP（Content-Security-Policy）的主要安全价值是什么？", options=["提高大模型首字生成速度", "限制未授权脚本执行，纵深防御提示注入或恶意内容引发的 XSS 攻击", "替代后端数据库权限校验", "自动压缩前端静态资源体积"], answer=[1], explain="B 正确。AI 输出内容本身属于不可信输入，除了前端消毒转义外，严格 CSP 能在浏览器层阻断恶意脚本执行。"),
            dict(q="关于多阶段 Dockerfile 缓存优化与安全的最佳顺序，哪项最合理？", options=["先 COPY 整个仓库再安装依赖，最后以 root 运行", "把 .env 生产密钥直接 COPY 进镜像方便读取", "先 COPY 依赖锁文件安装依赖，再拷贝业务代码到精简运行镜像并以非 root 用户启动", "在运行容器启动命令里每次现场 pip install"], answer=[2], explain="C 正确，兼顾构建缓存命中率、小镜像体积和运行期最小权限安全。A 每次改代码都重装依赖；B 会泄漏密钥；D 导致启动慢且依赖不可控。"),
        ],
        short=[
            dict(q="详细说明 Nginx 反向代理 AI 流式（SSE）接口时常见的四个坑及对应解决配置。", points=["proxy_buffering 默认开启导致整段缓冲而非逐字输出", "gzip 压缩同样会积攒分片破坏流式实时性", "默认 HTTP/1.0 与 Connection close 不利长连接分块传输", "proxy_read_timeout 默认 60s 易在长思考时断流，需调大并加后端心跳"], reference="公网用 Nginx 反代 SSE 常见四个坑：第一，proxy_buffering 默认开启会把上游吐出的小块数据攒满再发，必须在流式 location 设 proxy_buffering off、proxy_cache off，并由后端返回 X-Accel-Buffering: no；第二，gzip 压缩需要缓存足够文本，会对流式路径造成明显卡顿，需显式配置 gzip off；第三，Nginx 默认以 HTTP/1.0 请求上游，应改为 proxy_http_version 1.1 并置空 Connection 头配合 chunked_transfer_encoding on；第四，默认 60 秒 proxy_read_timeout 很容易掐断长推理或慢工具链，需调大到 300 秒，并让后端每 15 秒发送 `: ping` 注释心跳保活整条代理链路。"),
            dict(q="如何为独立部署的 AI 全栈服务设计一套低风险的滚动发布与应急回滚方案？", points=["不可变镜像版本号与前后兼容的数据库迁移规范", "独立存活/就绪探针、preStop 摘流与长优雅退服宽限期", "发布后观测 5xx、TTFT、工具错误率与成本指标", "一键回滚镜像版本及配置开关，避免发版故障扩大"], reference="稳健的发布与回滚靠四层保障。第一，构建产物使用不可变语义版本或 Git SHA 镜像标签，数据库变更遵循“先扩后缩”的前后兼容原则，确保旧版代码能兼容新版表结构。第二，K8s 中配置独立 /healthz 与 /readyz，发版时通过 preStop 等待 5 秒完成路由摘流，将 terminationGracePeriodSeconds 放宽到 120 秒并配合应用优雅排空存量 SSE 和长任务。第三，灰度或滚动发布后紧盯 5xx、TTFT、P95 延迟、工具报错和 token 消耗告警。第四，一旦指标异常，不在线上修补代码，直接通过 kubectl rollout undo 或切回上一镜像版本秒级止血，再离线复盘根因。"),
            dict(q="脱离公司内部 PaaS 后，独立把一个 AI 全栈应用部署到公网需要补齐哪些安全基线？", points=["全链路 HTTPS/TLS 与 HSTS 加密传输", "服务端密钥管理，前端与镜像层零密钥泄漏", "网关边缘限流、租户 JWT/RBAC 与 token 预算熔断", "严格 CORS 白名单、CSP 防 XSS 与审计日志"], reference="独立公网交付至少要补齐五条安全基线。传输层开启 TLS 1.3、自动证书续期和 HSTS，强制全站加密；密钥管理层把所有模型 API Key、数据库密码和签名密钥通过环境变量或外部 Secrets 注入，严禁硬编码到前端构建包或 Docker 镜像层；入口防护层在 Nginx 配基于 IP 和用户的 limit_req、限制请求体体积，并配合后端 JWT 校验、租户 RBAC 以及租户日 token 成本熔断防止刷爆账单；浏览器安全层配置精确 CORS 白名单（不与凭据混用通配符）和严格 CSP 策略，叠加 Markdown 消毒防止 AI 输出引发 XSS；同时保留完整访问与工具调用审计日志便于溯源。"),
        ],
        labs=["lab-rate-limiter", "lab-ttl-lru"],
        related=["dev-launch", "dev-observability", "arch-scaling"],
    ),
]
