PROFILE = dict(
    id="langgraph", order=16, name="LangGraph / Agent 编排", cat="Agent 编排引擎", chapter="agentfw",
    one="把 Agent 抽象为带持久化状态的有环图，支持断点恢复、人工审批中断、状态流式输出与可控循环。",
    say="LangGraph 是面向有状态、多步骤 Agent 的图编排引擎。它把流程拆成共享的强类型 State、只返回局部更新的 Node，以及按状态路由的条件边，原生允许有环，因此既能表达固定工作流，也能表达 ReAct 工具循环、反思重试和多 Agent 协作。它最核心的工程能力是内置 Checkpointer：每个超步结束后按 thread_id 落库保存状态快照，既支持进程崩溃后断点续跑和回放排障，也能配合 interrupt() 暂停任务等待人工审批，再用 Command(resume) 恢复执行。代价是抽象变重、中断节点恢复时会重跑要求副作用幂等、存量快照还要面对 State 结构演进。复杂长流程、需人工确认或跨请求恢复时选它；两三步线性调用或简单循环，手写几十行 Python 更干净。",
    points=[
        "StateGraph 由共享 State、局部更新 Node、Reducer 合并规则和条件边组成，原生支持有环循环",
        "Checkpointer 按 thread_id 在每个超步后持久化快照，实现断点续跑与时间旅行回放",
        "interrupt() 挂起执行等待人工审批，Command(resume) 唤醒时会从被中断节点开头重跑",
        "重跑机制决定外部写操作必须幂等，且高危副作用应与审批中断拆分成独立节点",
        "必须用 recursion_limit、超时和预算护栏防死循环，不能指望模型自己停下来",
        "简单流程手写 Python 状态机最透明，运营轻应用看低代码，复杂有状态长流程再上 LangGraph",
    ],
    features=[
        dict(name="State、Node 与 Reducer", desc="用 TypedDict 或 Pydantic 声明全图共享状态；每个节点只需返回增量字典，靠 Reducer（如 add_messages 追加消息、默认覆写标量）合并状态，天然适配多分支并行汇合。"),
        dict(name="条件边与可控循环", desc="除固定顺序边外，可根据当前 State 动态路由到工具执行、反思改写、人工兜底或终止节点；原生支持有环图，解决传统 DAG 链无法反复观察和修正的问题。"),
        dict(name="Checkpointer 与 thread_id 持久化", desc="每个超步（Superstep）完成后将快照持久化到 PostgreSQL / SQLite 等后端，按 thread_id 隔离会话，实现服务重启后断点续跑和按历史快照复现线上问题。"),
        dict(name="Human-in-the-Loop（interrupt 与 resume）", desc="在高危动作前调用 interrupt(payload) 挂起执行并落库现场，等待数分钟甚至数天由人工确认或修改参数，再用 Command(resume=...) 注入结论恢复运行。"),
        dict(name="多粒度流式事件", desc="支持按需消费 messages（逐 token 流）、updates（每步节点增量）、values（完整状态快照）和 custom 自定义进度事件，方便前端实时呈现步骤条与对话流。"),
        dict(name="子图与多 Agent 协作", desc="可将专职子 Agent 封装成 Subgraph 嵌入主图，以 Supervisor 调度汇总或 Handoff 移交控制权，隔离各角色私有上下文，防止主对话被中间噪声撑爆。"),
        dict(name="长期记忆 Store 与运行护栏", desc="除单个 thread 内短期状态外，提供跨 thread 的持久化 Store 管理用户偏好与经验；结合 recursion_limit 最大步数和节点级重试策略兜底稳定性。"),
    ],
    pros=[
        dict(point="复杂 Agent 状态显式、可观测、可回放", why="每一步跑过什么节点、路由依据是什么、上下文快照长什么样都持久化留痕，比隐式回调和黑盒链更易定位异常与回归验证。"),
        dict(point="长流程挂起与人工审批开箱可用", why="不用从零手写状态表、挂起唤醒调度和断点恢复逻辑，跨小时甚至跨天的审批流只需配好 Checkpointer 与 interrupt 即可跑通。"),
        dict(point="确定性工作流与自主 Agent 自由混编", why="合规校验、审批和收尾走确定边保证不跑偏，开放检索与工具探索局部放进循环节点，兼顾业务可控性与模型能力。"),
        dict(point="支持时间旅行调试与单步局部重跑", why="线上某一步答歪后可直接拉出对应 checkpoint 调整提示或状态并从该步重放，排障和单步回归效率极高。"),
    ],
    cons=[
        dict(point="interrupt 恢复会重跑当前节点，易重复触发副作用", impact="唤醒时不是从 interrupt() 下一行继续，而是从该节点入口重新执行；若中断前直接发邮件、扣款或调非幂等接口，极易造成重复执行事故。"),
        dict(point="存量 Checkpoint 的 Schema 演进维护难", impact="线上若挂着大量未完结或待审批线程，直接修改 State 字段类型、删改节点名或大改拓扑会导致老 thread_id 反序列化或恢复崩溃。"),
        dict(point="引入抽象层与框架升级成本", impact="Reducer 合并规则、图编译、异步流协议和框架版本迭代都有学习与升级成本，简单需求强行套图反而把几十行直白代码写重。"),
        dict(point="只管图内状态，不兜底外部幂等与并发锁", impact="Checkpointer 不会替你保证下游写接口幂等，也不能自动阻止同一 thread_id 被连点并发写入造成状态竞争，仍需应用层补齐护栏。"),
    ],
    use=[
        dict(scene="带人工审批确认的高危 Agent 流程", why="如退款操作、工单变更、发布审批或数据导出，敏感动作前挂起等待人确认或修改参数，再安全继续。"),
        dict(scene="多步检索、验证、反思与回退的长链路任务", why="如先检索再核查证据充分性、不够则改写重搜、多路并行汇总并校对引用，有明显环路和状态收敛需求。"),
        dict(scene="需要崩溃续跑和全轨迹审计的生产任务", why="长任务要扛得住发版重启不从头重跑，同时要求留存每一步状态快照供事后排障与合规审计。"),
        dict(scene="受控的多 Agent 分工协作", why="把规划、检索、执行、复核拆成子图隔离上下文，由主图按明确规则路由、限步并汇总。"),
    ],
    skip=[
        dict(scene="单次问答、固定两步检索生成或极简线性管道", alt="普通 Python 函数 / 直接调模型 SDK", why="没有环路、没有挂起审批也无断点恢复需求，引入图引擎纯属增加依赖和排查复杂度。"),
        dict(scene="逻辑明确且强定制的小型工具循环", alt="手写 30～80 行 Python 状态机 + 业务表落状态", why="代码完全透明、零框架绑定，数据库表结构演进和并发锁策略都能按自家工程规范自主掌控。"),
        dict(scene="非研发运营人员快速搭内部轻工具和可视化工作流", alt="Dify / n8n 等低代码编排平台", why="拖拽画布和现成连接器试错极快，适合频繁调整、无需深度代码复用与精细自动化测试的场景。"),
        dict(scene="纯确定性后台核心业务长事务（如支付履约）", alt="Temporal / 业务状态机 + MQ", why="确定性交易工作流更看重严格代码版本控制、定时补偿与分布式事务语义，无需围绕 LLM 状态建模的图抽象。"),
    ],
    decide=[
        "业务里真的存在有环循环、跨请求断点续跑或人工审批中断吗？如果都是线性步骤，普通函数或手写状态机更轻。",
        "谁来长期维护和迭代这套编排？研发走代码评审、Git 版本与自动化测试选 LangGraph；运营自助拖改选 Dify / n8n。",
        "生产环境的 Checkpointer 落哪个数据库（严禁把 MemorySaver 带上线）？历史快照保留多久、怎么归档清理？",
        "节点是否拆清了推理与外部写副作用？interrupt 恢复重跑和节点重试时，外部写接口有没有按 thread_id + 步骤做幂等键？",
        "发版改动 State 字段或图结构时，存量待审批的老 thread 怎么处理（向后兼容默认值、按版本路由还是先排空）？",
        "同一 thread_id 被用户连点或回调并发到达时，接入层有没有按 thread_id 加互斥锁防止并发状态覆盖？",
    ],
    vs=[
        dict(other="手写 Python 状态机", diff="手写代码零黑盒、无框架升级风险、数据库字段完全自主，适合 3～5 步清晰循环；LangGraph 把超步持久化、多粒度流式、interrupt 挂起恢复和时间旅行回放做成标准件，复杂长流程更省心。"),
        dict(other="LangChain 传统链（LCEL）", diff="LCEL 擅长无环流水线（Prompt → LLM → Parser）的声明式拼接；一旦需要工具循环、失败反思重试、多字段共享状态和跨请求挂起审批，就需要用 LangGraph 的有环图与 Checkpointer。"),
        dict(other="Dify / n8n 等低代码平台", diff="低代码可视化拖拉拽上手快、内置连接器丰富，适合原型验证和运营维护；但在复杂代码逻辑复用、Git Diff 评审、单元与轨迹回归自动化测试以及细粒度状态控制上不如代码态的 LangGraph。"),
    ],
    test=[
        dict(area="节点确定性与防死循环护栏", items=[
            "注入假模型（Fake LLM）和确定性桩工具，单测每个节点的 State 增量返回、Reducer 合并行为（防止消息列表被覆写清零或翻倍复制）及全部条件分支",
            "构造工具持续报错、模型死磕同一参数的对抗样例，断言撞上 recursion_limit 或预算上限后受控终止并返回兜底结果，不陷入无限循环",
        ]),
        dict(area="Checkpointer 续跑与时间旅行", items=[
            "用真实持久化 Checkpointer（PostgresSaver / SqliteSaver，而非仅靠 MemorySaver）跑图，在中间节点模拟进程强杀重启后按同一 thread_id 续跑，验证无状态丢失",
            "拉取历史 checkpoint 列表并从指定历史快照分叉重放，验证能复现原分支行为且不污染主线程最新快照",
        ]),
        dict(area="人工审批中断与重跑幂等性", items=[
            "覆盖审批通过、拒绝、修改参数后继续和审批超时取消四条路径，断言 interrupt() 载荷完整且 Command(resume=...) 后状态流转正确",
            "专门测试中断节点重跑：在 interrupt() 之前挂调用计数器或外部幂等桩，验证 resume 重跑该节点时不会重复扣款、重复发通知或重复写库",
        ]),
        dict(area="流式输出与并发冲突防护", items=[
            "订阅 messages 与 updates 流式事件，验证节点切换事件和逐段 token 按序吐出，流中途异常或客户端取消时资源及时回收",
            "向同一 thread_id 并发发两条请求，验证接入层互斥锁或串行排队能阻止并发写覆盖，消息与状态不交错错乱",
        ]),
        dict(area="快照 Schema 演进与轨迹回归", items=[
            "用旧版图代码落下一批挂起待审批的 checkpoint，切到新版代码（如新增带默认值字段或升级路由）后执行 resume，验证存量快照的兼容边界",
            "在核心任务评测集上跑多轮端到端回归，分别校验最终结果、关键工具调用轨迹、步数分布与 token 消耗，防隐性退化",
        ]),
    ],
    issues=[
        dict(symptom="人工点击审批通过后，下游通知发了两遍或写操作重复执行", cause="把外部写操作和 interrupt() 放在同一个节点里，Command(resume) 恢复时节点从头重跑引发重复副作用", check="审查含 interrupt 的节点是否包含非幂等调用；将外部写动作拆到审批后的独立节点，或接入基于 thread_id 与步骤编号的幂等键。"),
        dict(symptom="任务频繁报 GraphRecursionError，或单次会话烧掉十几倍 token", cause="工具报错太含糊导致模型反复重试同一参数，或条件边缺少收敛退出分支形成死环", check="从 Checkpointer 拉出该 thread_id 的完整步骤轨迹定位循环节点；让工具返回可行动错误信息，并补齐重试计数与兜底退出边。"),
        dict(symptom="发版后，发版前挂起等待审批的老任务一恢复就崩溃报错", cause="删改了 State 字段类型或重命名/删除了原节点，导致数据库里旧 checkpoint 无法兼容加载", check="核对异常栈里的节点名和状态字段变更；线上坚持向后兼容字段变更，大改拓扑时按业务记录的 graph_version 路由旧版图跑完老任务。"),
        dict(symptom="服务一重启对话进度全丢，或用户连点两条消息导致上下文错乱", cause="误把内存版 MemorySaver 用到了生产，或同一 thread_id 缺少并发互斥锁导致状态竞争覆盖", check="检查生产配置的 Checkpointer 后端与连接串；确认接口层已按 thread_id 加分布式锁并记录并发冲突告警。"),
    ],
    followups=[
        dict(q="LangGraph 里 interrupt() 恢复时为什么会重跑当前节点？怎么防重复扣款或发消息？", a="因为 Checkpointer 持久化的是超步边界的 State 快照，不是 Python 协程调用栈，唤醒时引擎只能从该节点入口重新执行并把 resume 值传给对应的 interrupt 调用。防护关键有两点：一是把审批中断和真正产生外部副作用的写操作拆到不同节点，二是对所有外部写调用加基于 thread_id 与步骤的幂等键。"),
        dict(q="什么时候该手写 while 循环，什么时候才值得上 LangGraph？", a="如果只是单轮 ReAct 工具循环、没有跨请求挂起审批也不需要断点续跑和回放，直接手写几十行 Python 状态机更透明、零框架升级负担。只有当流程里出现复杂多分支环路、需要挂起数小时等人工审批、进程重启要断点续跑以及多粒度状态流式输出时，自研持久化状态机成本太高，LangGraph 才划算。"),
        dict(q="State 里用列表存消息，没有配好 Reducer 会出什么事故？", a="字段默认 Reducer 是直接覆盖。如果节点只返回本次新生成的 1 条消息却忘了挂追加型 Reducer（如 add_messages），之前全部对话历史会被一把清零；反过来如果节点把整段历史都原样返回同时又挂了追加 Reducer，消息列表会每步翻倍复制，几轮就撑爆上下文窗口。"),
        dict(q="线上挂着几千个待人工审批的老任务，要大改图结构或 State 字段怎么安全发布？", a="小改动坚持向后兼容：只增带默认值的可选字段，不直接改老字段类型和节点名。如果必须大改拓扑，不要原地覆写，而是给图定义加版本号，创建线程时把 graph_version 存在业务表里，旧 thread 恢复时继续路由到旧版本图跑完，新流量走新版图，等存量自然排空再下线旧版本。"),
    ],
)
