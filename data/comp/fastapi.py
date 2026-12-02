PROFILE = dict(
    id="fastapi", order=15, name="FastAPI / 异步后端", cat="AI 应用 Web 框架", chapter="llmapp",
    one="基于 ASGI 和 Pydantic 的 Python 异步 Web 框架，适合承载 AI 应用的高 I/O 并发、流式 SSE 与强 Schema 契约。",
    say="FastAPI 是目前 AI 应用最常用的 Python 异步 Web 框架，底层跑在 Starlette（ASGI）和 asyncio 事件循环上，靠 Pydantic v2 做输入输出校验并自动生成 OpenAPI 文档。AI 后端大部分时间在等大模型接口、向量检索和工具返回，属于典型高 I/O 密集且常带几十秒的 SSE 流式长连接，异步单进程就能挂住大量并发连接，不用为每个等待中的请求开一条线程。但它也有经典坑：在 async def 里误调同步阻塞 SDK 会把整个事件循环卡死；自带的 BackgroundTasks 存在进程内，重启就丢任务；CPU 密集计算仍受 Python GIL 限制。生产上要配多 worker、统一连接池，长任务交给持久化队列，并做好流式取消和背压。",
    points=[
        "基于 ASGI 与 asyncio 事件循环，擅长等 LLM / 检索 / 工具的高 I/O 并发与 SSE 长连接",
        "Pydantic v2（Rust 内核）自动校验契约并生成 OpenAPI，天然契合 LLM 结构化输入输出",
        "async def 里绝不能直调同步阻塞 I/O 或重 CPU 计算，否则会卡死同 worker 全部请求",
        "StreamingResponse 推 SSE 时要关代理缓冲、发心跳，并在客户端断连时及时取消上游生成",
        "生产配多 worker 与 lifespan 共享连接池，同时按 worker 数核对下游连接上限",
        "BackgroundTasks 仅适合可丢的轻量收尾；分钟级异步长任务必须交给持久化队列和 worker",
    ],
    features=[
        dict(name="ASGI 与 asyncio 事件循环", desc="请求在单线程事件循环中通过 await 协作式切换；当某请求等待模型首 token 或数据库返回时，循环立刻处理其他请求，用极低内存挂住大量慢速 I/O 连接。"),
        dict(name="Pydantic v2 校验与 OpenAPI", desc="用 Python 类型注解声明入参、出参和 JSON Schema，底层由 Rust 内核校验；既守住接口契约边界，也能直接复用作 LLM 结构化输出与工具参数的 Schema。"),
        dict(name="依赖注入与 lifespan 生命周期", desc="用 Depends 统一挂载鉴权、租户识别、限流和数据库会话；用 lifespan 在 worker 启动时创建全局 httpx.AsyncClient 和数据库连接池，退出时优雅关闭释放资源。"),
        dict(name="SSE 流式响应与断连取消", desc="借助 StreamingResponse 和异步生成器逐块推送 text/event-stream，降低用户体感等待；配合断连检测或取消异常，用户点击停止时中止上游模型流省下 token 费用。"),
        dict(name="def 与 async def 双调度模型", desc="async def 直接运行在事件循环中；普通 def 路由会被框架派发到有上限的外部线程池（默认 40 线程）执行，虽不阻塞主循环，但线程池打满一样会导致排队超时。"),
        dict(name="中间件与并发背压控制", desc="支持统一请求 ID、异常规范化、指标和链路追踪埋点；结合 asyncio.Semaphore 限制对外部模型与慢工具的并发，防止单租户突发流量拖垮整条服务。"),
        dict(name="进程内 BackgroundTasks 与队列边界", desc="BackgroundTasks 可在返回响应后顺带做轻量记录或通知，但任务全在当前进程内存里，无持久化、无失败重试，发版重启或 OOM 即丢失，不能替代真正任务队列。"),
    ],
    pros=[
        dict(point="与 Python AI 生态零缝隙衔接", why="主流模型 SDK、向量库客户端、评测工具和 Agent 框架几乎都以 Python 为一等公民，接口层与 AI 编排可同仓迭代，省掉跨语言序列化成本。"),
        dict(point="高 I/O 长连接场景资源效率高", why="AI 对话和工具调用动辄持续十几秒，异步协程挂起内存极小，单实例就能稳住成百上千条并发 SSE 流，远胜传统同步多线程模型。"),
        dict(point="强 Schema 校验减少契约事故", why="入参、模型结构化输出和配置项都过 Pydantic 强校验并给出字段级报错，同时自动产出交互式 OpenAPI 文档，便于联调与契约测试。"),
        dict(point="流式控制与分级超时直观清晰", why="连接超时、首 token 超时、流读取超时和客户端取消都能用标准 asyncio 原语组合，方便管住慢模型和失控长流。"),
    ],
    cons=[
        dict(point="事件循环一旦被阻塞，整个 worker 雪崩", impact="只要在 async def 中误调 requests.get、同步数据库驱动、同步文档解析或重 CPU 逻辑，当前 worker 的全部并发请求与健康检查都会一起卡死。"),
        dict(point="多 worker 下内存状态不共享、连接倍增", impact="为吃满多核必须起多个 worker，各进程内存独立导致本地限流与缓存失效，且数据库连接池会乘以 worker 数，配置不当极易打爆数据库。"),
        dict(point="BackgroundTasks 极易被误用成可靠队列", impact="写起来只要一行，但既不落盘也不重试；一旦容器滚动重启、OOM 或任务执行过久，用户的长任务直接静默消失且状态永远卡住。"),
        dict(point="SSE 异常处理与中间件缓冲陷阱多", impact="流式响应发出 HTTP 200 头后无法再改状态码，错误必须靠事件协议传递；部分代理默认缓冲或不当中间件写法还会攒完一整包才吐出，彻底破坏流式体验。"),
    ],
    use=[
        dict(scene="AI 聊天、RAG 与 Agent 接入层后端", why="承载鉴权、租户配额校验、上下文组装与工具调度，并以 SSE 实时向前端推送思考进度和生成 token。"),
        dict(scene="统一大模型网关与代理层", why="收口多供应商接口，统一做重试退避、熔断降级、Pydantic 结构化输出校验与按租户 token 计量。"),
        dict(scene="推理前后的轻量化业务胶水层", why="串联自建推理引擎、向量库与业务数据库，做安全过滤、缓存与后处理，典型高 I/O 低 CPU 负载。"),
        dict(scene="内部评测平台与工具 / MCP 服务", why="依托类型注解自动校验与 OpenAPI 文档，快速向内部团队或 Agent 暴露契约清晰的工具接口。"),
    ],
    skip=[
        dict(scene="耗时几分钟以上的批量报告、音视频或大文件解析", alt="FastAPI 接单返 task_id + Redis Stream / Celery / Temporal 独立 worker", why="耗时任务留在 Web 进程会被发版打断、挤占在线并发，必须落库排队并支持失败重试与取消。"),
        dict(scene="纯 CPU 密集计算（本地重编码、大矩阵、高频图像推理）", alt="独立推理引擎 / C++ 或 Rust 服务 / 隔离计算进程池", why="Python GIL 与事件循环不适合纯计算重活，塞进 Web worker 会把所有在线接口延迟一起拖垮。"),
        dict(scene="团队主栈为 Java / Go 的核心高吞吐交易系统", alt="Spring Boot / Go 主服务 + 独立 Python AI 侧车服务", why="没必要为了接入模型重写交易主栈，核心业务留在原有成熟栈，把 AI 编排拆成独立服务最稳。"),
        dict(scene="超高频低延迟双向实时音视频或游戏网关", alt="专用实时网关 / Go / C++ 服务", why="面对极高并发双向帧推送与低抖动要求，Python 异步框架在吞吐上限和 GC 延迟控制上不占优势。"),
    ],
    decide=[
        "整条调用链里的数据库、Redis、HTTP 和模型 SDK 是否都有异步版本？若有同步库，隔离进受控线程池还是拆独立进程？",
        "单 worker 预期承载多少并发 SSE 长连接？Nginx / 网关的代理缓冲（proxy_buffering）、读超时和断连传播怎么配置？",
        "生产起几个 worker？数据库连接池、Redis 池和下游并发上限乘以 worker 数之后，下游是否扛得住？",
        "哪些属于几十秒内完成的在线请求，哪些属于分钟级异步长任务？提交即返 task_id 的持久化队列边界划清了吗？",
        "容器健康检查（liveness / readiness）是否与外部模型供应商解耦？避免上游短暂抖动把自家全部 Pod 摘流重启。",
        "性能测试除了看 QPS，是否纳入了 event loop lag（事件循环延迟）与客户端中途断流后的上游取消验证？",
    ],
    vs=[
        dict(other="Flask / Django（传统 WSGI 同步框架）", diff="WSGI 依赖多线程或多进程撑并发，遇到大模型 20 秒慢响应和长 SSE 连接时线程很快耗尽；FastAPI 基于 ASGI 协程挂起等 I/O，并发长连接能力和自带 Pydantic 契约校验优势明显。"),
        dict(other="Go（Gin / Fiber）", diff="Go 原生 goroutine 无 GIL、单机吞吐高且内存占用小，但调用 Python AI 生态库需要跨服务 RPC；FastAPI 胜在直接复用全套 Python AI 工具链，常见分工是高并发基础网关用 Go、AI 编排用 FastAPI。"),
        dict(other="Celery / Temporal 等任务与工作流引擎", diff="FastAPI 负责在线接入和流式响应，不管任务持久化、跨重启续跑和复杂定时重试；分钟级长任务与带副作用的可靠流程应交给队列或工作流引擎，FastAPI 只负责提交和查状态。"),
    ],
    test=[
        dict(area="事件循环阻塞与线程池隔离", items=[
            "挂每 50ms 唤醒一次的协程探针监控 event loop lag，压测核心接口的同时并发轮询纯内存 /ping，若 /ping P99 同步飙升立即抓堆栈揪出误用的同步 SDK",
            "压测 def 同步路由与 async def 路由混跑，模拟慢下游占满默认 anyio 线程池（40 线程），验证不拖垮异步路由且并发信号量能快速返回 429 保护系统",
        ]),
        dict(area="SSE 流式输出与断连取消", items=[
            "经由真实反向代理或网关用 httpx.AsyncClient(stream) 测 SSE，断言首块到达时间贴近上游首 token，不被代理缓冲或中间件攒成整包吐出",
            "在流式生成中途主动断开客户端连接，检查服务端生成器收到取消信号并立即关闭上游模型请求，不再继续白烧 token",
            "注入上游流中途超时或报错，断言服务端按约定的 SSE error 事件体收尾，不留下截断坏 JSON 或永不关闭的连接",
        ]),
        dict(area="Pydantic 契约与生命周期管理", items=[
            "用 pytest + httpx.AsyncClient(ASGITransport) 测缺字段、错误类型、超长输入和非法编码，断言统一返回 422 且不泄露内部堆栈",
            "发 SIGTERM 测试优雅关闭：验证在途请求能在宽限期内完成，lifespan 退出钩子正常关闭连接池与异步客户端，无未关闭资源告警",
        ]),
        dict(area="多 worker 一致性与长任务可靠性", items=[
            "启动至少 2～4 个 worker 并发压测，验证限流计数、幂等键和会话状态均落在 Redis / 数据库而非进程内 dict，不因请求路由到不同 worker 而失效",
            "对比 BackgroundTasks 与持久化队列：任务执行中途强杀 worker，验证核心长任务能从持久化队列重新投递并幂等完成，不会静默丢失",
        ]),
        dict(area="超时、重试与探针解耦", items=[
            "用假上游服务注入建连超时、首 token 超时、流中卡死和 429 限流，验证分段超时、带抖动退避重试和总时限兜底按预期触发",
            "模拟外部模型供应商全量返回 500，连续请求自家 /livez 与 /readyz，确认不会因外部依赖抖动引发 Pod 连锁重启",
        ]),
    ],
    issues=[
        dict(symptom="并发稍一升高所有接口一起卡慢，连 /health 都超时，但 CPU 很低", cause="在 async def 中调用了同步阻塞 SDK（如 requests、同步 DB 驱动或同步模型客户端），卡住整个事件循环", check="开启 PYTHONASYNCIODEBUG=1 或挂 event loop lag 探针，并用 py-spy dump 现场堆栈；将阻塞调用换异步驱动或移入受控线程池。"),
        dict(symptom="本地 SSE 逐字吐出，上了测试或生产环境却等十几秒一次性全出来", cause="Nginx / 网关默认开启代理缓冲、响应缺 X-Accel-Buffering: no，或使用了会缓冲整段响应体的中间件", check="对比直连容器与经网关的 TTFB 和分块到达时间；核对 Content-Type、Cache-Control、X-Accel-Buffering 响应头及中间件实现。"),
        dict(symptom="发版或容器重启后，一批异步生成任务永远卡在‘处理中’", cause="把核心耗时任务放进了进程内 BackgroundTasks，进程终止导致任务丢失且无人更新失败状态", check="对照任务卡住时间点与容器重启日志；将长任务迁至持久化队列加独立 worker，并给任务加心跳租约和超时回收。"),
        dict(symptom="增加 worker 数量扩容后，数据库反而报连接数打满或容器 OOM", cause="连接池按单进程配置未考虑乘以 worker 数，或每个 worker 各自加载本地大词典/模型导致内存翻倍", check="计算 worker 数 × 单进程池大小对照数据库 max_connections；看各 worker RSS 内存，把重资产抽独立服务、数据库前加连接池代理。"),
    ],
    followups=[
        dict(q="FastAPI 里 def 和 async def 路由混用会踩什么坑？", a="async def 直接跑在事件循环里，一旦里面混入同步阻塞 I/O 或重计算，同 worker 所有并发请求都会被瞬间冻住；def 路由虽会被丢到线程池不卡主循环，但线程池默认只有 40 个槽位，遇到慢下游很快排队超时。原则是：纯异步调用链路写 async def，确实只有同步库时写 def 或显式进受控线程池并限并发。"),
        dict(q="用户点击‘停止生成’断开 SSE，后端怎么避免继续白付模型 token 费？", a="不能等上游把整段话说完。服务端要在异步生成器循环里检查客户端是否已断开（或捕获连接关闭触发的取消异常），立刻关闭对上游模型网关的流式请求连接，同时把已生成的半截文本按业务约定标记为已中止落库；并在自动化测试里专门断言断连后上游流被及时中止。"),
        dict(q="FastAPI 自带的 BackgroundTasks 什么时候能用，什么时候绝对不能用？", a="仅适合丢了也不影响业务正确性、耗时几百毫秒以内的旁路收尾，比如写非关键埋点或异步清缓存。只要涉及扣费、几十秒以上长报告生成、调外部写接口，或者发版重启后必须继续执行的任务，都绝对不能用 BackgroundTasks，必须落库并交给持久化队列和独立 worker。"),
        dict(q="怎么通过压测证明 FastAPI 没有事件循环阻塞？", a="不能只看接口吞吐和平均耗时。压测时在进程内挂一个每 50ms 唤醒一次的协程探针统计实际唤醒偏差（event loop lag），同时从外部高频探测一个纯内存 /ping 接口。如果主业务加压后 /ping 的 P99 或 loop lag 跳到几百毫秒以上，就说明事件循环被同步操作占住了，立刻抓 py-spy 火焰图定位阻塞点。"),
    ],
)
