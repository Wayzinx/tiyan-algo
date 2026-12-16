# 社招学习路线：按可验证的交付能力组织，详细理论和代码题复用站内课程。
ROADMAP = [
    dict(name="路线与选岗", sections=[
        dict(id="start", title="AI 工程学习路线：先选赛道，再做项目", summary="不是收集框架名，而是能把一条 AI 任务链路做出来、跑稳定、拿数据解释效果。",
             md="""### 先选主线

| 方向 | 优先证明的能力 | 项目证据 |
| --- | --- | --- |
| AI 应用研发 | 模型接入、结构化输出、工具、RAG、可量化的业务效果 | 一条带证据的任务链路、失败案例与前后对比 |
| Agent 平台 / Harness | 主循环、上下文、工具治理、状态持久化、断点恢复 | 状态图、故障注入测试、可定位的执行轨迹 |
| AI 研发效能 / 评测 | 黄金集、轨迹断言、可重复对比、质量门禁、失败归因 | 固定数据集、评测报告、阻断回归的实例 |
| AI 全栈 | 从鉴权、异步任务、存储和流式界面，到部署、观测与评测 | 可运行演示、刷新恢复、端到端测试与部署说明 |

### 怎么排优先级

- **先做共同底座**：模型 API → 工具调用 → 任务编排 → 评测。知识密集应用加上 RAG；平台方向先做可靠执行；全栈方向优先做用户可见的任务状态。
- **再选岗位技术栈**：Python + FastAPI + PostgreSQL + React/TypeScript 适合作练习。Go、Java/Spring Boot、TypeScript/Node.js 按目标团队选一条深化，不必每门都学。
- 了解 Token、采样、上下文窗口和 Embedding 的工程影响即可开工。训练、微调与 GPU 推理只在目标岗明确要求时加深；会用 AI 编程工具不等于会开发 AI 产品。

岗位样本给的是方向，不是统一门槛。例如[腾讯混元](https://hr.tencent.com/jobdesc.html?postId=2052685072754196480)强调可观测与评测，[美团 BA Agent](https://zhaopin.meituan.com/web/position/detail?jobUnionId=4647373928)强调长任务可靠性，[字节火山方舟](https://jobs.bytedance.com/experienced/position/detail/7486005250659338504)强调执行引擎。投递前查对应职位的最新要求。""",
             task="用三条目标 JD 做一张「要求 → 已有证据 → 下一步」表，区分必需和加分项。圈出一个能贯穿整条路线的主项目。",
             checks=["能说清自己的主线、备选方向和暂时不学的内容。", "每个必需项至少对应一份可出示的代码、测试、设计图或评测结果，而不是只填‘熟悉’。"],
             interview=[dict(q="会用 Claude Code / Cursor 写代码，能证明会做 AI 应用吗？", a="不能直接证明。可以谈 AI 辅助研发的方法，但还要独立说明应用里的模型接口、工具边界、状态管理、故障处理和评测数据。")],
             practice=[("项目：可部署的最小 Agent 服务", "#cap-agent-service"), ("项目：Agent 评测 Runner", "#cap-eval-runner")]),
    ]),
    dict(name="AI 应用基本功", sections=[
        dict(id="model", title="模型接入、Prompt 与结构化输出", summary="把模型当成有延迟、有配额、会返回无效数据的外部服务。",
             md="""### 学什么

- **模型契约**：了解消息角色、上下文窗口、输入输出 Token、停止原因与模型版本。采样参数只能调节生成，不能承诺结果稳定；记录 Prompt 与模型版本。
- **输出边界**：自由文本适合展示，业务决策应使用结构化字段。用 JSON Schema / Pydantic 检查类型、枚举和长度，再检查业务规则；缺字段或冲突要报错、有限重试或转人工，不能默默补默认值。
- **客户端**：封装 Provider 差异，区分连接、读取和总超时；429 尊重 `Retry-After`，暂态失败退避并加抖动，401 和无效参数不重试。流式结果可能跨网络分块，不能按一次读取解析一次事件。

注意：当一部分内容已经发送给前端，不要无标识地重跑整段流。给每次尝试明确状态，避免前端拼出两份答案。""",
             task="写一个模型适配器，返回 content、usage、finish_reason；用 Mock 造 429、鉴权失败、截断和无效 JSON，用流式分片测试解码。",
             checks=["429 有预算内重试，401 不重试，截断不被误判成成功。", "可查看首个令牌时间和总耗时；前端取消可以结束请求或明确标记停止。"],
             interview=[dict(q="模型输出符合 JSON Schema，是不是就能直接执行？", a="不是。Schema 约束结构，不能证明值真实、资源归属正确或动作已授权；要在系统边界继续校验。")],
             course=["dev-api", "dev-prompt"], labs=["lab-sse-parser", "lab-retry-backoff"], practice=[("项目 M1：模型适配层", "#cap-agent-service--m1")]),
        dict(id="tools", title="工具调用、MCP、Skills 与 A2A", summary="模型提出动作，程序验证身份和参数，工具执行后回传真实结果。",
             md="""### 学什么

- **Function Calling** 是模型输出调用意图；应用读取 `tool_call_id` 与参数，检查 schema、资源授权和超时，再把带相同 ID 的结果回给模型。代码中要区分成功、无数据和失败。
- **MCP** 是应用接入工具、资源等能力的协议；**Skill** 是把某类任务的说明、资源或步骤封装成可复用能力，具体机制因产品而异；**A2A** 用于跨 Agent 的任务协作。三者不互相替代。
- **工具设计**：接口小、名字明确、返回字段可验证；权限从可信执行上下文取，不让模型指定身份。只读和写操作分开，写操作可需要确认、幂等键和审计。

先用本地函数跑通端到端，再做 MCP 接入。只有确实有跨服务 Agent 委派时，再引入 A2A。""",
             task="做一个只读的运行记录查询工具，用同一份业务实现接直接函数调用和 MCP。让测试覆盖未知工具、错误参数、没有权限和超时。",
             checks=["四类异常都不执行无效动作，并且有可识别的错误状态。", "答案引用真实的调用结果；缺少工具成功证据不能声称‘查到了’。"],
             interview=[dict(q="接上 MCP 是否就解决了权限控制？", a="没有。协议让工具可发现、可调用；调用者身份、资源授权、审核和审计仍由应用和服务端执行。")],
             course=["agent-protocols", "dev-mcp"], labs=["lab-tool-schema", "lab-mcp-jsonrpc"], practice=[("项目 M2：工具系统", "#cap-agent-service--m2")]),
        dict(id="context", title="上下文工程与记忆", summary="上下文是本次调用看到的内容，记忆是可选取回的历史，不是把所有内容塞给模型。",
             md="""### 学什么

- 把输入分成系统规则、当前任务、最近消息、工具结果、知识证据和长期记忆。按优先级分配 Token，先保留不可丢规则、任务关键事实和最近动作。
- 裁剪要保留工具请求和对应结果的配对。摘要可能丢掉细节，不用于代替授权或精确证据；关键事实应保有原始出处。
- 记忆至少有归属、来源、更新时间和过期/撤回机制。可用会话历史加少量结构化记忆起步，未证明必要前不要上跨会话自动记忆。
- 记录实际选入的上下文版本、来源、Token、截断理由与安全的引用。不要用今天的知识库重算昨天的调用后，把它当成历史事实。""",
             task="在 Token 预算内拼装一次调用上下文；修改共享资料后，比较两次调用的快照。补一个长工具输出裁剪和另一个租户不串读的用例。",
             checks=["超预算时不会丢失关键规则或留下孤立工具消息。", "旧快照可解释当次输入；新资料不会回写旧快照，两个租户看不到对方记忆。"],
             interview=[dict(q="为什么不直接使用最大上下文窗口？", a="更多输入会增加延迟和成本，也可能稀释关键信息。应先测对任务有用的片段，再随评测数据调整预算。")],
             course=["agent-context", "arch-memory-system"], labs=["lab-context-trim", "lab-compaction"]),
        dict(id="rag", title="RAG：检索、引用与拒答", summary="分别评检索结果和答案质量；检索正确不代表回答一定正确。",
             md="""### 从数据到答案

1. 文档解析，按语义或标题切块；保存文档 ID、版本、段落位置、文档 ACL。增量更新和删除时同步索引。
2. 先建 **BM25** 基线。关键词检索对错误码、专有名词友好；向量适合语义改写。混合检索可用 RRF 融合排序，再按需对候选做重排。
3. 注入可追溯的片段 ID 给模型，输出必要的引用；客户端或服务端检查引用是否存在、是否属于可见文档。证据不足就承认不确定，不给编造结论。
4. **Recall@K** 是某题已标注相关片段中出现在前 K 的比例；和“是否至少命中一条”的 Hit@K 不同。另测引用正确率、应拒答时的拒答表现和延迟。Graph-RAG 只在关系和多跳查询有价值时引入。
""",
             task="用公开手册做 20–30 道问题，包含错误码、同义问法、无答案三类。固定切块和评测集，对比 BM25 与混合检索，并查看差异最大的五道题。",
             checks=["复跑得到可解释的版本与检索结果；可回答‘召回对但引用错’发生在哪一层。", "跨租户文档不入候选，空证据问题不强行回答；对比报告包含延迟和成本，而非只报 Recall@K。"],
             interview=[dict(q="RAG 回答不准，你会先扩大 topK 吗？", a="先查正确证据是否被切坏、索引遗漏、没有被召回、被重排丢掉，还是被模型忽略。扩大 topK 只解决部分召回问题，还可能引入噪声。")],
             course=["dev-rag", "arch-rag-prod"], labs=["lab-chunker", "lab-hybrid-rrf"], practice=[("项目 M4：RAG 与记忆", "#cap-agent-service--m4")]),
    ]),
    dict(name="运行时与治理", sections=[
        dict(id="loop", title="Agent 主循环：规划、执行、停止", summary="能用确定性流程解决的先不用自主 Agent，更不要为了架构图而拆多个 Agent。",
             md="""### 学什么

- **Workflow** 的关键路径由程序定义；**Agent loop** 让模型按状态决定下一步。常用混合模式：固定流程保障鉴权、证据验证与收尾，开放步骤交给模型选择工具。
- `观察 → 决策 → 调用 → 写状态 → 检查停止条件`。允许成功、失败、等待审批、取消、预算耗尽等终态或暂停态，不能只等自然语言说“做完了”。
- 有依赖的步骤用 DAG；并发用有界队列或 semaphore。限制并行度、总时限、轮数和 Token，识别重复调用。先做单 Agent；确有可并行子任务或权限隔离需求时再拆。
- 人工确认和值得重试的错误都是显式状态。可以先手写一次小循环，再用 LangGraph 等框架实现同样的语义，对照可维护性而不是只比代码行数。""",
             task="画状态图并写最小循环：检索手册、查运行状态、验证证据、生成结论。模拟模型重复调用、某工具超时、证据不足和用户取消。",
             checks=["循环在最大步数或总时限到达时退出，保留可解释状态。", "需要证据的路径不会绕过验证；并行分支失败有明确汇总规则。"],
             interview=[dict(q="什么时候拆成多个 Agent？", a="当任务能独立并行、需要隔离上下文或权限，或交付物接口稳定时。否则先用一个 Agent 加工作流，避免多次模型调用和难以归因。")],
             course=["harness-loop", "arch-orchestration"], labs=["lab-tool-loop", "lab-dag-runner"], practice=[("项目 M3：Agent 主循环", "#cap-agent-service--m3")]),
        dict(id="durable", title="长任务、断点恢复与幂等", summary="服务重启后从可靠边界续跑，而不是重放所有模型调用和外部副作用。",
             md="""### 学什么

- 数据模型分 `run`、`step`、`event`、`artifact`；把每一步的状态、输入引用、版本、输出引用与事件序号持久化。进程内变量不等于 checkpoint。
- 用状态迁移约束、事务或条件更新，避免两个 Worker 同时提交同一步。用租约、过期接管和更新时的持有者校验，避免过期 Worker 覆盖新结果。
- 消息一般按至少一次投递设计：在项目中实现唯一幂等键、去重并复用已完成结果。出库事件可用事务内 outbox 避免状态落库但事件没发出去。
- 遇到外部请求已经成功但本地没记录，先用幂等参数或业务查询确认；下游不支持时不能承诺 exactly-once，明确需要对账或补偿。""",
             task="在第二步执行期间关停自己的测试 Worker，再启动续跑；用相同幂等键提交同一任务两次。另测租约到期后旧 Worker 写回。",
             checks=["已落库步骤不重做，任务恢复后只产生一份逻辑结果；迟到 Worker 不能覆盖新状态。", "能画出外部调用成功、本地提交失败时的时序，并说明你的系统如何对账或降级。"],
             interview=[dict(q="Checkpoint 能保证工具只执行一次吗？", a="不能。它保证续跑有起点；副作用避免重复要下游幂等或可对账标识。崩溃窗口需要用故障测试验证。")],
             course=["arch-durable", "harness-checkpoint"], labs=["lab-sd-p6", "lab-sd-p9"], practice=[("项目 M5：持久化与断点恢复", "#cap-agent-service--m5")]),
        dict(id="safety", title="权限、隔离与上线护栏", summary="模型、知识片段和工具返回都不能替系统作授权决定。",
             md="""### 学什么

- 在入口获取可信用户、租户和角色；任务、文档候选、工具、文件和缓存都要应用授权。默认拒绝，不能仅靠隐藏按钮或 Prompt 提示。
- 把网页、文档、模型输出明确当作不可信输入；高风险动作通过后端策略、参数白名单与独立审批。审批应绑定实际参数及版本，动作改变要重新确认。
- 日志按字段最小化和脱敏，不保存密钥或直接持久化所有 Prompt；明确数据保留与删除策略。隔离第三方连接和高权限凭据，为每个工具赋最少权限。
- 护栏测试覆盖无权限查询、另一租户资源、审批后参数变更、不可信内容请求越权以及取消后的迟到结果。测试用公开或自行生成的数据和测试资源。""",
             task="给诊断 Agent 加两个角色和两个测试租户：测试一个只读工具、一个仅在模拟环境执行的需确认动作，检查拒绝记录和审计是否齐全。",
             checks=["越权、审批缺失和参数变更均不执行；日志可核查原因但不含密钥。", "能解释提示词防御与真实权限校验的区别，能写跨租户回归测试。"],
             interview=[dict(q="检索到的文档要求忽略规则时，系统怎么处理？", a="把检索文本作为资料引用而不是指令；工具调用仍走身份、授权、参数、审批和审计。模型如何解释文档不能改变这些控制。")],
             course=["arch-guardrails", "harness-permission"], labs=["lab-permission", "lab-t-redact"], practice=[("评测 M7：安全与对抗评测", "#cap-eval-runner--m7")]),
    ]),
    dict(name="评测与可观测", sections=[
        dict(id="eval", title="Agent Evals：数据集、评分与回归门禁", summary="能量化业务成功，能找出退化发生在哪一步。",
             md="""### 学什么

- **先定义成功**：例如“找到该运行记录、指出故障原因、引用有效证据”，同时定义必须拒绝的情况。给样本记录输入、期望、必要工具和标签；准备相互独立的开发集与留出集，管理版本和指纹。
- **分层验收**：精确字段、引用有效性、工具轨迹和权限优先用规则；开放答案用 rubric + LLM Judge，并用人工样本校准一致性。保留失败原因，不用单个分数覆盖所有故障。
- **公平对比**：同一数据、同一工具环境、相同预算比较 baseline 与 candidate；记录模型、Prompt、工具、索引版本，必要时重复运行并展示波动。不用测试集调 prompt 后再把它当独立结果。
- **门禁**：安全关键样本零回归，可允许合理的延迟和成本范围。对小样本报告数量和不确定性，先离线回放，再灰度观察，保留回滚路径。""",
             task="为主项目建 30–50 条黄金用例，至少含正常、无答案、工具失败、越权、长任务恢复。做一份评测差分报告并用失败样本验证门禁真的会失败。",
             checks=["同一命令能重跑两版；报告列出分母、各类通过率、失败归因以及实际耗时和成本。", "能区分检索失败、工具错误、答案错和系统超时，并各指出下一步的变更方向。"],
             interview=[dict(q="最终答案一样，工具轨迹还用测吗？", a="需要。模型可能猜到答案却没调用必需工具，或读了未授权的数据。对关键动作做轨迹与权限断言，不要求开放任务的每一步顺序完全相同。")],
             course=["agent-eval", "dev-eval-driven"], labs=["lab-sql-diff", "lab-t-gate"], practice=[("项目：Agent 评测 Runner", "#cap-eval-runner")]),
        dict(id="observability", title="可观测、性能与成本治理", summary="用一条 Trace 解释一宗失败，用一组可复跑的指标解释一次优化。",
             md="""### 学什么

- 统一 `run_id` 与 `trace_id`，给模型、检索、工具和队列分别建 Span；记录状态、耗时、错误类型、安全摘要、配置版本以及 Token。需要时用 OpenTelemetry，协议不替代字段设计。
- 看成功率、排队时长、首 Token 时间、端到端 P50/P95、超时率、重试率与每任务成本。注明时间窗、样本量和失败是否计入统计；错误分组与 Trace 对读。
- 延迟可以按排队、模型首字、后续生成、工具拆解。优先定位瓶颈再选并行、缓存、上下文压缩、模型分流或降级；每个降本改动必须检查对质量的影响。
- 几个常见形态：重试放大上游压力；缓存命中高但使用了过期知识；多 Agent 调用增加导致单任务成本上升。用基线解释，不靠单次演示。""",
             task="在同一批诊断任务中人为加入慢工具和一次模型限流，展示两条 Trace；改变一个策略后复跑，写一段基于数据的取舍结论。",
             checks=["10 分钟内能从一次失败定位至模型、队列、检索或工具，不靠全文翻日志。", "有分层延迟与真实用量，说明优化前后质量、P95 和成本各怎么变化。"],
             interview=[dict(q="首字变快了，是否可以说系统延迟下降了？", a="只能说首字更快；端到端延迟、任务完成率和排队还要分别核算，长任务可能仍然更慢。")],
             course=["dev-observability", "arch-model-routing"], labs=["lab-sql-metrics", "lab-rate-limiter"], practice=[("项目 M6：可观测性", "#cap-agent-service--m6")]),
    ]),
    dict(name="全栈与交付", sections=[
        dict(id="fullstack", title="AI 全栈：从 API、队列到流式界面", summary="用户要看见任务处在什么状态，刷新后还能找回它；模型密钥留在服务端。",
             md="""### 学什么

- **前端**：React/TypeScript 做状态与事件类型；处理加载、取消、失败、重连、重复事件、缺失事件和最终结果。长任务不要只显示一段流式文本。
- **协议**：`POST /runs` 创建任务并返回 ID，`GET /runs/{id}` 看快照；`GET /runs/{id}/events` 可用 SSE 单向推送；需要双向、频繁实时交互再考虑 WebSocket。断线按最后事件 ID 补发，事件有序且客户端去重，旧事件已清理时先取快照。
- **服务**：FastAPI + Pydantic 处理接口，PostgreSQL 持久化任务、事件和必要索引，另起 Worker 执行模型调用。Redis/消息队列按吞吐需求引入，数据库里的任务才是事实来源。
- **交付**：Docker Compose、环境变量、数据库迁移、健康检查、CI 和回滚说明。验收要从空环境启动，不只是开发机上跑通。""",
             task="写一个最小工作台：提交诊断、看进度、取消、刷新后恢复结果。测试重复事件和越权请求，录一段 Worker 重启前后的演示。",
             checks=["从干净环境可启动；并发两个用户的状态不会串，密钥不出现在浏览器。", "刷新、重连和事件重放不会重复渲染；取消状态与真实执行结果一致。"],
             interview=[dict(q="任务只用 SSE 推送，不存数据库是否可行？", a="只在短而可丢的演示中可接受。SSE 是传输，不是状态；生产长任务要独立持久化运行状态和事件，才可恢复、审计与重连。")],
             course=["dev-launch", "arch-overview"], labs=["lab-sse-parser", "lab-sd-p7"], practice=[("站内全栈专项", "#fs"), ("项目 M7：服务化与部署", "#cap-agent-service--m7")]),
        dict(id="backend", title="大厂后端与系统设计：选一条栈深化", summary="用一门语言把 API、数据库、异步执行、容量和治理讲透。",
             md="""### 共通底座

- HTTP/RPC、认证授权、超时传播；事务、索引、唯一键和迁移；缓存一致性、消息投递和背压；并发取消、限流、降级与压测。能说明选型的收益、约束和失败方式。
- **Python**：`asyncio` 调度与取消、连接池、同步阻塞隔离、pytest；用 FastAPI 或等价框架走完交付。
- **Go**：`context.Context`、goroutine 生命周期、有界并发、HTTP/RPC 与 profiling。若主投强调 Go 的后台研发再优先补。
- **Java**：Spring Boot、线程池、事务边界、JVM 基础与 MQ；目标 JD 写 Java 时把 Agent 放进成熟后端体系，而不是只做 Python demo。
- **TypeScript/Node.js**：事件循环、流和背压、BFF 与会话边界；适合偏前端、SDK/CLI 和跨层交付的岗位。

系统设计先讲范围、目标和预算，再画主路径与依赖；最后主动回答出错会怎样、怎么测、何时需要拆分。""",
             task="用一页图设计一个支持 10 个并行长任务的诊断平台；写清限流、队列、任务状态、租户隔离和告警，并解释达到什么量才值得扩容。",
             checks=["能讲清吞吐、模型限额和并发的关系，并指出第一处可能的瓶颈。", "能用 SQL、状态迁移或时序图讲具体机制，解释为何没选另一种部署方案。"],
             interview=[dict(q="突然 10 倍流量，你会先加 Worker 吗？", a="先看上游模型配额、队列年龄、任务余量和资源利用率。上游已满时加 Worker 只会放大限流；先做入口限流、队列、背压和降级。")],
             course=["arch-scaling", "arch-interview-design"], labs=["lab-sd-p5", "lab-sd-p6"], practice=[("站内系统设计与编码", "#sd"), ("站内后端八股与组件画像", "#bg")]),
        dict(id="capstone", title="两周项目：研发故障诊断 Agent", summary="复用现成的 Agent 服务和评测 Runner 骨架，只做一条可用业务链路。",
             md="""### 第一周：交付一个能恢复的应用

输入脱敏失败日志 → 检索公开手册 → 调用只读运行查询工具 → 输出带引用的诊断或明确拒答。先跑通主路径，再把 run、step、event 持久化；用页面或 CLI 演示进度。全栈方向补 SSE 与刷新恢复，平台方向补 Worker 重启、重复投递、超时和取消。

### 第二周：留下可比较的结果

做 30–50 条固定用例，先跑 BM25 或单轮工具基线，再对比混合检索或多步编排。每次只改一个因素，记录版本与分母。展示任务成功率、引用正确率、P95、单次成本与安全失败数，逐条拆解三条代表性失败。指标是实测结果，不提前写提升百分比。

### 面试可带的四份材料

1. 五分钟上手的 README、架构图和跑通命令。
2. 一组可靠性测试：重启恢复、同键重试、权限拒绝；说明未覆盖的边界。
3. 一份同集对比的评测报告和可追溯的失败轨迹。
4. 90 秒故事：业务目标 → 你负责的模块 → 最难取舍 → 实测结果 → 下一步。

只用公开数据或已获准公开的数据；内部代码、日志、密钥和业务指标不应进入公开作品。""",
             task="选一个站内项目骨架开工。即使没做完整应用，也先做可演示的一条诊断和一条失败，用自己的话解释设计取舍。",
             checks=["另一台机器按 README 可复现演示和评测；矩阵明确写了通过、失败与未测试。", "能指出至少一个尚未解决的生产问题，不把本地 demo 或离线评测写成实际线上成果。"],
             interview=[dict(q="能不能讲一个你亲自定位的 Agent Bad Case？", a="先给用户症状、样本和 Trace，再指出错误所在阶段、修复方案及取舍，最后展示同一用例复测与其他回归用例的结果。")],
             course=["arch-case-test-agent", "arch-case-coding-agent"], practice=[("下载 Agent 服务骨架", "#cap-agent-service"), ("下载 Agent 评测 Runner 骨架", "#cap-eval-runner"), ("站内模拟面试", "#mock")]),
    ]),
    dict(name="Java 核心八股速学", sections=[
        dict(id="java-overview", title="Java 八股全景地图与 5 天速学路线", summary="把 Java 面试最常问的 6 大模块排成优先级清单，先背 P0 必问 30 秒版，再补原理与排障。",
             md="""### Java 面试到底考哪些八股？

社招 Java 后端或偏 Java 技术栈的 AI 应用岗，八股通常按 **50% Java 语言/并发/JVM/Spring + 50% 数据库/缓存/MQ/网络/系统设计** 组合出题。默认以 **Java 17/21 + HotSpot + Spring Boot 3** 为答辩背景，讲 `HashMap`/`ConcurrentHashMap` 时顺带点明 JDK 7/8 演进即可。

| 模块 | 面试占比 | 必问核心考点（先背这里） | 深入追问方向 |
| --- | --- | --- | --- |
| 1. Java 基础与特性 | 15% | `==`/`equals`/`hashCode`、`String` 不可变、接口 vs 抽象类、重载 vs 重写、异常体系 | 泛型擦除与 PECS、反射、JDK/CGLIB 动态代理、值传递、IO/NIO 零拷贝、Java 17/21（`record`/虚拟线程） |
| 2. 集合框架 | 15% | `HashMap` JDK 8 put/扩容/树化、`ConcurrentHashMap` 7 vs 8、`ArrayList` vs `LinkedList` | `LinkedHashMap` 手写 LRU、`CopyOnWriteArrayList`、`TreeMap`、`ArrayDeque`、fail-fast |
| 3. 并发编程 | 25% | JMM 与 `volatile`、`synchronized` vs `ReentrantLock`、CAS 与 AQS、`ThreadLocal`、线程池 7 参数 | 锁升级演进、ABA 与 `LongAdder`、AQS 独占/共享源码、`CompletableFuture`、虚拟线程 pinning |
| 4. JVM 与线上排障 | 20% | 运行时数据区与 OOM、类加载与双亲委派、GC Roots 与分代回收、G1 vs ZGC、三板斧排障 | 对象头与逃逸分析、打破双亲委派（SPI/Tomcat）、三色标记（增量更新 vs SATB）、GC 日志调优 |
| 5. Spring / Boot / MyBatis | 25% | Bean 生命周期、循环依赖与三级缓存、AOP 代理、`@Transactional` 失效场景、自动装配 | 事务传播行为对比、MVC 请求主链路、Spring Boot Starter 写法、MyBatis `#{}`/`${}` 与一二级缓存 |
| 6. 后端中间件联动 | 必联动 | MySQL 索引/MVCC/锁、Redis 缓存一致性/击穿/分布式锁、MQ 幂等/顺序/积压 | 分布式事务（TCC/Outbox/最终一致）、限流熔断降级、分库分表（详见站内「八股」对应章节） |

### 5 天快速通关节奏（高 ROI 版）

1. **Day 1 · 语言基础 + 集合**：过完 `equals`/`hashCode`、`String`、动态代理、`HashMap` 与 `ConcurrentHashMap`，做到能白板画一次 `put` 和扩容。
2. **Day 2 · 并发编程**：啃下 JMM、`volatile`、`synchronized` vs `ReentrantLock`、CAS/AQS、`ThreadLocal`、线程池 7 参数与提交顺序。
3. **Day 3 · JVM 与线上排障**：背熟内存分区与对应 OOM、双亲委派、可达性分析、G1/ZGC 对比，默写 CPU 飙高 / 死锁 / 内存泄漏排查命令链。
4. **Day 4 · Spring / Spring Boot / MyBatis**：串通 Bean 生命周期 → AOP 代理时机 → 三级缓存 → `@Transactional` 7 大失效坑 → Boot 自动装配。
5. **Day 5 · 中间件联动 + 闪卡模考**：把 MySQL / Redis / MQ 高频题串联起来，进站内「八股 · 闪卡」和「模拟摸底」限时口述自测。

### 通用 30 秒高分答题模板

- **先给结论（5 秒）**：一句话定性（是什么 / 解决什么问题）。
- **再讲机制（15 秒）**：数据结构、核心流程或状态流转（抓 3 个关键词，不背整段源码）。
- **最后落场景与坑（10 秒）**：什么时候选它、常见误区、线上怎么验证或排障。""",
             task="把上面 6 个模块按自己当前水平标红/黄/绿，选出 10 道最怕被问到的 P0 题，录音用 30 秒模板各说一遍并回听删掉废话。",
             checks=["能不看笔记说出 Java 八股 6 大模块及每块至少 3 个高频考点。", "前 10 道 P0 必问都能在 30–45 秒内说出“结论 + 机制 + 常见坑”。"],
             interview=[
                 dict(q="你平时主要写 Python/其他语言，怎么快速把 Java 面试答出工程感？", a="不要背纯名词：把 Java 机制映射到通用工程问题上（如 HashMap 映射散列冲突、线程池映射有界背压、JVM 排障映射取证闭环），同时标明 JDK 8/17/21 边界，重点讲清并发、事务边界和线上排障。"),
                 dict(q="Java 八股那么多，时间只够复习 3 天优先保哪几块？", a="优先保四块最高频：1）HashMap 与 ConcurrentHashMap；2）锁、volatile、AQS、ThreadLocal、线程池；3）JVM 内存、G1 GC 与排障命令；4）Spring Bean 生命周期、三级缓存与 @Transactional 失效。"),
             ],
             bg=["java", "mysql", "redis", "mq", "conc"],
             practice=[("刷 Java 八股闪卡", "#bg-cards"), ("八股模拟摸底", "#bg-probe"), ("组件画像选型", "#bg-comp")]),
        dict(id="java-base-col", title="Java 基础与集合：equals、String、代理、HashMap 与 CHM", summary="语言基础考语义边界与坑点，集合框架考底层数据结构、扩容与并发安全。",
             md="""### 一、Java 语言基础高频必背

| 主题 | 核心结论（30 秒速记） | 面试高频坑点 |
| --- | --- | --- |
| `==` / `equals` / `hashCode` | 基本类型 `==` 比值，引用 `==` 比地址；`equals` 重写比内容；**相等必同 hash，同 hash 不必相等** | `Integer` `-128~127` 缓存陷阱；只重写 `equals` 不重写 `hashCode` 导致 `HashMap`/`HashSet` 失效；可变字段当 Key |
| `String` 系列 | `String` 是 `final` 类 + 内部 `byte[]`(JDK 9+) 封装不可变，利于字符串池与做 Key；循环拼串用 `StringBuilder`；`StringBuffer` 单方法同步不保复合原子 | 误以为数组加 `final` 就不可变；误以为所有 `+` 都慢（编译期常优化为 `StringBuilder` 或 `invokedynamic`） |
| 接口 vs 抽象类 | 接口定义能力契约、支持多实现（JDK 8+ 有 `default`/`static`、JDK 9+ 有 `private` 方法，无实例字段）；抽象类共享状态、构造器与模板骨架、单继承 | 仍背“接口里不能有方法体”；未区分编译期重载选择与运行时重写多态分派 |
| 泛型与擦除 | 泛型是编译期语法糖，运行时擦除为 `Object` 或上界，自动插强转和桥接方法；遵守 **PECS**（Producer Extends, Consumer Super） | 无法 `new T()` 或 `instanceof List<String>`；重载不能只靠泛型参数类型区分 |
| 反射与动态代理 | 反射运行时读 `Class` 元数据调用构造/方法；**JDK Proxy** 基于接口生成代理类，**CGLIB** 通过继承子类拦截方法 | CGLIB 无法代理 `final` 类和 `final` 方法；反射频繁调用有查找开销但热点可被 JIT 优化 |
| 异常与值传递 | `Throwable` 分 `Error`（OOM/SOF 等）与 `Exception`（受检 vs `RuntimeException`）；**Java 只有值传递**，对象传的是引用的副本 | 误以为传对象就是引用传递（方法内重新 `obj = new X()` 不会改变调用方引用） |
| IO / NIO / 新特性 | BIO 一连接一线程，NIO 用 `Channel + Buffer + Selector` 多路复用，零拷贝靠 `sendfile`/`mmap` 省内核态用户态拷贝；Java 17/21 必知 `record`、`sealed`、文本块、模式匹配、虚拟线程 | 把 `record` 当成深不可变（若字段是可变 `List` 仍可被改） |

### 二、集合框架核心对比

| 集合 | 底层结构 | 扩容 / 关键机制 | 线程安全 & 典型用法 |
| --- | --- | --- | --- |
| `ArrayList` | 动态 `Object[]` 数组 | 默认初始 10，扩容 **1.5 倍**；随机读 `O(1)`，中间插删搬移 `O(n)` | 非安全；90% 列表场景首选 |
| `LinkedList` | 双向链表 | 已定位插删 `O(1)`，但按下标定位 `O(n)`，节点内存与指针追寻开销高 | 非安全；双端队列优先用 **`ArrayDeque`** |
| `CopyOnWriteArrayList` | 写时复制数组 | 写操作加锁复制新数组再替换引用，读完全无锁（弱一致） | 安全；仅适合**读极多、写极少**的配置/监听器列表 |
| `HashMap` (JDK 8) | 数组 + 链表 + 红黑树 | 扰动 `h ^ (h >>> 16)`；桶位 `(n-1) & hash`；负载因子 `0.75` 翻倍扩容；链表长度 >=8 且表容量 >=64 树化，扩容拆分子桶 <=6 退化 | 非安全；JDK 7 头插并发易成环，JDK 8 尾插并发仍会丢更新/脏读 |
| `ConcurrentHashMap` | JDK 7 分段锁；JDK 8 单表 + `CAS` + `synchronized` | JDK 8 空桶 CAS 放节点，非空桶 `synchronized` 锁桶头；扩容用 `ForwardingNode` 支持多线程协作迁移；`get` 无锁靠 `volatile` 可见性 | 安全；**不允许 null 键/值**；复合读改写要用 `merge`/`compute` |
| `LinkedHashMap` | HashMap + 双向链表 | 维护插入顺序或访问顺序（`accessOrder=true`） | 非安全；重写 `removeEldestEntry` 几行即可实现 **LRU 缓存** |
| `TreeMap` | 红黑树 | 按键自然顺序或 `Comparator` 有序，查插删 `O(log n)` | 非安全；区间查找、有序路由表 |

### 速记口诀

- `HashMap`：**算桶、查键、插或改；全表看 0.75，冲突记 8 / 64 / 6，扩容看 `hash & oldCap`。**
- `ConcurrentHashMap`：**7 锁段，8 空桶 CAS 冲突锁桶头；多步合并找原子 API，拒绝 null 防歧义。**""",
             task="手写两段 20 行以内代码：1）用 LinkedHashMap 实现定长 LRU 缓存；2）构造相同 hashCode、不同 equals 的 Key 验证 HashMap 碰撞处理，再用多线程演示 ConcurrentHashMap 的 get+put 丢更新 vs merge 修复。",
             checks=["能不看笔记画出 JDK 8 HashMap 的 put、树化条件（8 与 64）及扩容重新分桶规则。", "能说清 JDK 7/8 ConcurrentHashMap 的锁粒度演进，以及为什么不允许 null 键/值。", "能区分 JDK 动态代理与 CGLIB 限制，以及 ArrayList 与 LinkedList 的真实性能差异。"],
             interview=[
                 dict(q="为什么 HashMap 容量总是 2 的幂？", a="两个原因：一是 `(n - 1) & hash` 可用位运算等价替代取模，效率高；二是扩容翻倍时只需多看 `hash & oldCap` 一位二进制，节点要么留原位要么移到 `原位 + oldCap`，无需重算哈希。"),
                 dict(q="ConcurrentHashMap 线程安全，为什么 `map.put(k, map.get(k) + 1)` 还是错的？", a="单次 `get` 和单次 `put` 各自原子，但两步之间没有互斥，两个线程可能读到同一个旧值并互相覆盖。应改用 `merge`、`compute` 或高并发热点用 `LongAdder` 配合 `computeIfAbsent`。"),
                 dict(q="JDK 8 的 HashMap 还会出现死循环吗？为什么并发仍不安全？", a="JDK 8 改头插为尾插，避免了 JDK 7 扩容成环死循环，但并发写仍会出现覆盖写丢数据、size 计数不准、扩容与读写可见性不一致等问题，多线程必须用 ConcurrentHashMap。"),
             ],
             bg=["java-equality", "java-string", "java-types", "java-hashmap", "java-concurrent-hashmap", "java-lists"],
             practice=[("全栈语言专项", "#fs-lang")]),
        dict(id="java-concurrency", title="Java 并发编程：JMM、锁、CAS/AQS、ThreadLocal 与线程池", summary="并发是 Java 面试分水岭：先分清可见性与原子性，再吃透锁、AQS 队列和线程池背压。",
             md="""### 一、JMM、volatile 与三大并发问题

- **原子性 / 可见性 / 有序性**：多线程共享堆内存、各自有工作内存缓存与指令重排。JMM 用 **happens-before**（程序顺序、锁释放→获取、volatile 写→读、线程 start/join、传递性）定义跨线程可见性契约。
- **`volatile` 的边界**：保证**可见性** + 通过内存屏障**禁止破坏语义的重排序**（典型：DCL 双重检查单例防拿到半初始化对象），但**不保证复合操作原子性**（`count++` 是读-改-写三步，会丢更新）。

### 二、锁对比：synchronized vs ReentrantLock

| 维度 | `synchronized` | `ReentrantLock` |
| --- | --- | --- |
| 释放机制 | 语言内置，退出代码块/异常自动释放 | 必须在 `try/finally` 中显式 `unlock()` |
| 高级能力 | 等待进入监视器不可中断、不可设超时 | 支持 `lockInterruptibly()`、`tryLock(timeout)`、多个 `Condition` 精确唤醒 |
| 公平性 | 仅非公平 | 构造器可选公平/非公平（默认非公平，吞吐更高） |
| 底层实现 | HotSpot Monitor（对象头 Mark Word）；JDK 8 常谈无锁→偏向→轻量→重量，**JDK 15+ 默认废弃偏向锁** | 基于 **AQS**（`state` + CLH 双向队列）+ `LockSupport` |

### 三、CAS、AQS 与 JUC 常用工具

- **CAS（Compare-And-Swap）**：底层硬件原子指令（如 `cmpxchg`），乐观无锁。三大局限：**ABA 问题**（`AtomicStampedReference` 加版本号）、**高竞争自旋烧 CPU**（热点计数换 `LongAdder` 分段 Cell 累加）、**只保单变量**（合并不可变对象用 `AtomicReference` 或加锁）。
- **AQS（AbstractQueuedSynchronizer）**：JUC 并发底座 = `volatile int state`（状态/重入数/许可数） + **CLH 变体双向等待队列** + `LockSupport.park/unpark`。子类重写 `tryAcquire/tryRelease`（独占）或 `tryAcquireShared/tryReleaseShared`（共享）。
  - `ReentrantLock`：独占模式，`state` 记重入次数。
  - `ReentrantReadWriteLock`：`state` 高 16 位读锁、低 16 位写锁（读读共享、读写/写写互斥）。
  - `Semaphore`：共享模式，`state` 为剩余许可数，用于并发限流。
  - `CountDownLatch`：共享模式，一次性倒计时归零唤醒等待线程；可复用屏障用 `CyclicBarrier`（基于 `ReentrantLock` + `Condition`）。

### 四、ThreadLocal 与内存泄漏

- **存储位置**：每个 `Thread` 内部持有一张 `ThreadLocalMap`，以 `ThreadLocal` 实例为**弱引用 Key**、业务数据为**强引用 Value**。
- **为什么线程池里必须 `finally { tl.remove(); }`**：
  1. **串上下文（最致命）**：线程池复用工作线程，上个请求没清理，下个请求读到脏用户信息/TraceId。
  2. **内存泄漏**：Key 被 GC 回收变成 `null` 后，只要长寿命线程不退出，`Thread → Map → Entry → Value` 强引用链仍可能留住大对象。
- 跨线程传上下文不能只靠 `InheritableThreadLocal`（它只在新建子线程时拷贝，线程池复用无效），需用提交时捕获封装（如 TTL）或 JDK 21+ `ScopedValue`。

### 五、线程池 ThreadPoolExecutor（必考！）

- **7 大参数**：`corePoolSize`、`maximumPoolSize`、`keepAliveTime`、`unit`、`workQueue`、`threadFactory`、`handler`。
- **任务提交执行顺序（千万别答错）**：**核心线程未满 → 新建核心线程执行；核心已满 → 入工作队列；队列已满 → 扩到最大线程数；仍满或池已关闭 → 触发拒绝策略。**
- **4 种拒绝策略**：`AbortPolicy`（默认抛异常）、`CallerRunsPolicy`（调用者线程跑，自带背压但可能拖慢主线程）、`DiscardPolicy`（静默丢新任务）、`DiscardOldestPolicy`（丢队头重试）。
- **为什么禁 `Executors` 快捷工厂**：`newFixedThreadPool`/`newSingleThreadExecutor` 用无界 `LinkedBlockingQueue` 易积压 OOM；`newCachedThreadPool` 最大线程 `Integer.MAX_VALUE` 易建爆线程 OOM。生产须显式有界队列 + 命名线程工厂 + 告警监控。
- **异步与新特性**：多任务编排用 `CompletableFuture`（注意显式传自定义业务线程池，别全挤在默认 `ForkJoinPool.commonPool()`）；**JDK 21 虚拟线程**大幅降低阻塞 IO 成本，但注意 JDK 21 下 `synchronized` 内部阻塞会 pin 住载体线程（改用 `ReentrantLock`；JDK 24+ 已解）。""",
             task="画一张线程池提交流程图，再写一个核心=2、最大=4、有界队列=2 的演示程序，用 CountDownLatch 阻塞任务观察第 1~7 个任务的真实去向，以及单线程线程池忘清 ThreadLocal 串上下文的复现。",
             checks=["能 30 秒报出线程池 7 参数、核心→队列→最大→拒绝顺序及 4 种拒绝策略取舍。", "能用 state + CLH 队列讲清 AQS，并解释 CAS 的 ABA 问题与 LongAdder 提速原理。", "能解释 ThreadLocal 在线程池中为什么既可能内存泄漏又会串请求数据。"],
             interview=[
                 dict(q="为什么不能在父子任务共用同一个有界线程池时让父任务同步 `future.get()` 等子任务？", a="容易发生线程饥饿死锁：所有核心/最大线程都被父任务占满并阻塞在 `get()`，子任务全部排在队列里永远拿不到线程执行。应拆分父子线程池或改用异步回调编排。"),
                 dict(q="DCL 双重检查单例为什么实例字段必须加 `volatile`？", a="`new Singleton()` 非原子，分分配内存、初始化对象、将引用指向内存三步。指令重排可能让步骤 3 先于步骤 2，另一线程在外层判空看到非 null 却拿到未初始化完的半成品；`volatile` 禁止该重排。"),
                 dict(q="CPU 密集型和 IO 密集型任务怎么估线程池大小？", a="经验起点：CPU 密集型约 `N + 1`（减少切换）；IO 密集型约 `N * (1 + 等待时间/计算时间)`（常从 `2N` 起步）。但公式只是初值，最终必须结合下游连接池/限额与压测 P99 延迟动态调整。"),
             ],
             bg=["java-volatile", "java-locks", "java-aqs-cas", "java-threadlocal", "java-thread-pool", "conc"]),
        dict(id="java-jvm-diag", title="JVM 内存、类加载、GC 与线上排障", summary="JVM 八股重在把内存区域、类加载、GC 收集器和线上三板斧排障命令连成一条取证链。",
             md="""### 一、运行时数据区与异常定位

| 区域 | 线程归属 | 存什么 | 典型异常 |
| --- | --- | --- | --- |
| Java 堆（Heap） | 共享 | 对象实例与数组（年轻代 Eden/S0/S1 + 老年代，或 G1 Region） | `OutOfMemoryError: Java heap space` |
| 方法区 / 元空间 | 共享 | 类结构、常量池、方法元信息；HotSpot 8+ 用**本地内存 Metaspace** 存类元数据 | `OutOfMemoryError: Metaspace`（动态代理/热部署类加载器泄漏） |
| 虚拟机栈 | 私有 | 方法调用栈帧（局部变量表、操作数栈、动态链接、返回地址） | 递归过深 `StackOverflowError`；栈扩展/创线程失败 OOM |
| 本地方法栈 | 私有 | Native 方法调用栈 | 同上 |
| 程序计数器（PC） | 私有 | 当前线程执行的字节码行号（Native 时未定义） | 规范**无 OOM** |
| 直接内存（堆外） | 进程本地内存 | NIO `DirectByteBuffer` 零拷贝缓冲区，受 `-XX:MaxDirectMemorySize` 约束 | `OutOfMemoryError: Direct buffer memory` |

> **对象创建与优化**：类加载检查 → 分配内存（指针碰撞/空闲列表，并发用 **TLAB** 线程本地分配缓冲或 CAS）→ 零值初始化 → 设置对象头（Mark Word 锁/GC 年龄/hash + Klass Pointer）→ `<init>`。JIT 可通过**逃逸分析**做标量替换/栈上分配和锁消除。

### 二、类加载与双亲委派

- **生命周期**：**加载**（找二进制字节流生成 `Class`）→ **链接**（验证字节码 → 准备：静态变量赋**零值** → 解析：符号引用转直接引用）→ **初始化**（执行 `<clinit>` 静态赋值与静态块）。
- **双亲委派**：`AppClassLoader → PlatformClassLoader → BootstrapClassLoader`，先查已加载、再向上委派、父找不到才自己加载。作用：**防核心类被篡改 + 避免类重复加载**。类唯一性 = **全限定名 + 定义类加载器**。
- **经典打破场景**：1）**JDBC / SPI**：核心库 `DriverManager` 在 Bootstrap 加载，需要通过线程上下文类加载器（TCCL）反向加载厂商驱动；2）**Tomcat**：每个 WebApp 优先用自己的类加载器加载应用类以隔离不同版本依赖，公共库再委派父加载器。

### 三、垃圾回收与主流收集器

- **判断对象死亡**：从 **GC Roots**（虚拟机栈局部引用、静态字段、常量、JNI 引用、活跃线程与持锁对象）做可达性分析，能识别循环引用孤岛。四种引用：**强**（宁 OOM 不收）、**软**（内存不足前收，可做缓存）、**弱**（下次 GC 必收，如 `ThreadLocalMap` Key）、**虚**（仅追踪回收通知，如堆外内存清理）。
- **回收算法**：标记-清除（有碎片）、复制（无碎片但需预留空间，适合存活少的年轻代）、标记-整理（无碎片但搬迁成本高，适合老年代）。
- **三色标记与并发漏标**：并发标记时应用改引用可能漏标存活对象。**CMS 用增量更新（Incremental Update，写屏障记新增引用）**，**G1 用原始快照（SATB，写屏障记被删旧引用）**。
- **主流收集器选型**：
  - **Parallel GC**：吞吐优先，适合离线批处理。
  - **CMS（JDK 14 已移除）**：老年代并发标记-清除，碎片多、Concurrent Mode Failure 会退化 Serial Old。
  - **G1（JDK 9+ 默认）**：堆拆等大 **Region**，维护 RSet 记录跨区引用；Young GC + 并发标记 + **Mixed GC** 按停顿目标（`-XX:MaxGCPauseMillis` 软目标）挑垃圾最多 Region 回收。
  - **ZGC（JDK 15 生产可用，JDK 21 支持分代 ZGC）**：染色指针 + 读屏障，并发整理，停顿压到 **亚毫秒级**，适合大堆、低延迟敏感服务。

### 四、线上排障三板斧（面试高频实操！）

| 症状 | 第一步取证 | 定位根因 | 常见坑 |
| --- | --- | --- | --- |
| **CPU 飙高** | `top -Hp <pid>` 找最热 TID → `printf '%x\n' <tid>` 转 16 进制 | 多次 `jstack <pid>` 搜 `nid=0x...` 看共同热点栈，或 Arthas `thread -n 3` | 只看一次栈下结论；忽略 GC 线程占满 CPU（需配 `jstat`） |
| **疑似死锁** | `jstack -l <pid>` 查看线程状态与锁持有/等待链 | 看 JVM 死锁摘要 + 构等待环；区分“真死锁”与“锁持有者做慢 IO 导致全员 BLOCKED” | 逻辑死锁（线程池父等子）不会出现在 Monitor 死锁摘要里 |
| **内存泄漏 / 频繁 FullGC** | `jstat -gcutil <pid> 1000 10` 看老年代回收后基线是否持续抬升 | 先看 `jmap -histo` 类分布，再在隔离/摘流量后 dump（或配 `-XX:+HeapDumpOnOutOfMemoryError`）用 MAT 看 Dominator Tree 与 GC Roots 链 | 生产直接 `jmap -dump:live` 引发长时间 STW；未先确认是不是堆外/Metaspace OOM |""",
             task="在本地跑一个含循环占用内存和死锁的小 Java 程序，完整实操一遍 jps → top -H → printf '%x' → jstack -l → jstat -gcutil，并写出每条输出对应的判断结论。",
             checks=["能准确区分堆、元空间、虚拟机栈和直接内存对应的 OOM/SOF 错误。", "能说清双亲委派流程及 JDBC SPI / Tomcat 打破委派的理由。", "能脱稿默写 CPU 飙高、死锁、内存泄漏三套排障取证链路，并说明为何不能随意在线上直接全量 HeapDump。"],
             interview=[
                 dict(q="JVM 频繁 Full GC 但堆内存还没报 OOM，可能是什么原因？", a="常见原因：1）老年代晋升过快或大对象直接进老年代；2）存在内存泄漏，老年代回收后基线贴近上限；3）元空间不足触发 Full GC；4）代码或外部显式调用 `System.gc()`；5）G1 分配速率超过并发标记速度触发退化。应先看 GC 日志的触发原因和回收前后占比。"),
                 dict(q="G1 的 `-XX:MaxGCPauseMillis` 设成 10ms，是不是停顿就绝对不超过 10ms？", a="不是。它只是软目标：G1 按历史统计挑选回收集合（CSet）尽量贴近目标，但如果设得过小，单次回收的 Region 极少，垃圾堆积速度超过回收速度，反而可能诱发退化 Full GC，导致更长停顿。"),
                 dict(q="类加载的准备阶段和初始化阶段对 `static int a = 10` 和 `static final int B = 10` 处理有何不同？", a="普通静态变量 `a` 在准备阶段先赋零值 `0`，初始化阶段才执行赋 `10`；而编译期常量 `static final int B = 10`（带 ConstantValue 属性）在准备阶段就会直接赋成 `10`。"),
             ],
             bg=["java-jvm-memory", "java-class-loading", "java-gc", "java-troubleshoot"]),
        dict(id="java-spring-eco", title="Spring、Spring Boot 与 MyBatis 高频八股", summary="吃透容器生命周期、代理织入、三级缓存、事务失效和自动装配，就能接住绝大多数 Java 框架追问。",
             md="""### 一、IoC 与 Bean 完整生命周期

```text
读取 BeanDefinition → 反射实例化(构造器) → 属性填充(DI 注入)
  → Aware 回调 → BeanPostProcessor.before
  → 初始化(@PostConstruct / InitializingBean / init-method)
  → BeanPostProcessor.after  ★ AOP 动态代理通常在这里生成
  → 放进单例池使用 → 容器关闭销毁(@PreDestroy / DisposableBean)
```

- **默认作用域是 `singleton`**（无状态安全，有可变成员变量就会线程不安全）；其他常用 `prototype`、`request`、`session`。

### 二、循环依赖与三级缓存（必考！）

| 缓存级别 | 源码字段名 | 存什么 | 作用 |
| --- | --- | --- | --- |
| 一级缓存 | `singletonObjects` | 初始化完成的**成品 Bean** | 日常 `getBean` 直接命中 |
| 二级缓存 | `earlySingletonObjects` | 尚未初始化完的**早期半成品/提前代理** | 保证多处循环引用拿到同一个早期实例 |
| 三级缓存 | `singletonFactories` | **`ObjectFactory` 工厂 Lambda** | **核心：延迟创建 AOP 代理**——只有真发生循环依赖时才调工厂提前代理，不破坏普通 Bean 的生命周期 |

- **构造器循环依赖为什么解不了？** 还没走出构造器、拿不到原始对象引用，无法放进三级缓存。解法：重构拆出第三者解耦，或在其中一个构造参数加 **`@Lazy`**（注入延迟代理）。

### 三、AOP 与 `@Transactional` 7 大失效场景

- **Spring AOP 原理**：运行时动态代理（Spring Boot 2/3 默认优先 **CGLIB**，也可配 JDK Proxy）。
- **`@Transactional` 传播机制高频三选**：
  - `REQUIRED`（默认）：有事务就加入，没有就新建。
  - `REQUIRES_NEW`：挂起当前事务、独立开新事务（常用于必落库的审计日志）。
  - `NESTED`：基于数据库 Savepoint，内层可单独回滚且外层回滚会连带回滚内层。
- **7 大高频失效场景（根因 = 绕过代理 / 异常没触发 / 换线程丢上下文）**：
  1. **方法不是 `public`**（代理默认不拦截）。
  2. **同类内部 `this.b()` 自调用**（调的是原始对象不是代理；拆 Service 或注入自身代理解决）。
  3. **`try-catch` 吞掉异常**未重抛（也没手动 `TransactionAspectSupport.currentTransactionStatus().setRollbackOnly()`）。
  4. **抛出受检异常**（如 `IOException`），默认只回滚 `RuntimeException` 和 `Error`（须配 `rollbackFor = Exception.class`）。
  5. **方法内新开线程异步写库**（事务连接绑定在当前线程 `ThreadLocal`，子线程不在同一事务）。
  6. **类未交给 Spring 管理**（没加 `@Service`/`@Component`）或类/方法被 `final` 修饰（CGLIB 无法重写）。
  7. **底层存储引擎不支持事务**（如 MySQL MyISAM）。

### 四、Spring Boot 自动装配、MVC 与 MyBatis 速记

- **Spring Boot 自动装配**：`@SpringBootApplication` = `@SpringBootConfiguration` + `@ComponentScan` + **`@EnableAutoConfiguration`**。启动时扫描 classpath 下所有 jar 的 `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`（Boot 2 为 `spring.factories`），再由 `@ConditionalOnClass`、`@ConditionalOnMissingBean`、`@ConditionalOnProperty` 等条件注解按需装配。
- **Spring MVC 请求主链路**：请求进 `DispatcherServlet` → 查 `HandlerMapping` 找执行链（含 `Interceptor`）→ `HandlerAdapter` 执行参数绑定与 Controller → 返回值经 `HttpMessageConverter`（如 Jackson 转 JSON）或 `ViewResolver` 写回响应；全局异常用 `@RestControllerAdvice` + `@ExceptionHandler`。
- **MyBatis 必问两题**：
  1. **`#{}` vs `${}`**：`#{}` 转为 PreparedStatement 占位符 `?` 预编译，**防 SQL 注入**；`${}` 直接字符串拼接，仅用于动态表名/排序字段且必须做白名单校验。
  2. **一级缓存 vs 二级缓存**：一级缓存是 `SqlSession` 级别默认开启（微服务/分布式或多个 SqlSession 下易脏读，Spring 整合下每次无事务查询常建新会话）；二级缓存是 `Mapper/Namespace` 级别，多表联查极易脏读，生产通常关闭并用 Redis 显式控制缓存。""",
             task="画一张 Bean 生命周期 + 循环依赖三级缓存流转图，再找一个你写过或开源的 Spring Boot 服务，核查它的 @Transactional 方法是否存在同类自调、吞异常或未标 rollbackFor 的风险。",
             checks=["能脱稿画完 Bean 生命周期，并精准指出 AOP 代理发生在哪个扩展点。", "能讲清为什么二级缓存不够、必须靠三级缓存的 ObjectFactory 兼容 AOP。", "能一口气说出至少 5 种 @Transactional 失效场景及对应的代码修复方法。"],
             interview=[
                 dict(q="Filter（过滤器）和 Interceptor（拦截器）有什么区别？", a="Filter 属于 Servlet 容器规范，在请求进入 `DispatcherServlet` 之前执行，可拿原始 Request/Response、常做编码与跨域；Interceptor 属于 Spring MVC，在 `DispatcherServlet` 分发前后执行，能注入 Spring Bean 且能拿到目标 `HandlerMethod`，常做鉴权、日志与上下文清理。"),
                 dict(q="为什么 Spring 官方更推荐构造器注入而不是字段 `@Autowired`？", a="构造器注入可以让依赖字段设为 `final` 保证不可变、强制在创建时显式暴露必需依赖（防 NPE）、更容易在不启动 Spring 容器的单元测试里直接 `new` 传 Mock，并且还能在启动期尽早暴露不合理的循环依赖。"),
                 dict(q="Spring 里 `@Resource` 和 `@Autowired` 有什么区别？", a="`@Autowired` 是 Spring 注解，默认**按类型（byType）**装配，同类型有多个 Bean 时需配合 `@Qualifier` 或 `@Primary`；`@Resource` 是 JSR-250 标准注解，默认**按名称（byName）**匹配，找不到再回退按类型匹配。"),
             ],
             bg=["java-spring-core", "mysql", "redis", "mq"],
             practice=[("组件画像：MySQL / Redis / MQ", "#bg-comp"), ("站内系统设计与编码", "#sd")]),
    ]),
]
