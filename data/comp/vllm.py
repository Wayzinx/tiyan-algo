PROFILE = dict(
    id="vllm", order=17, name="vLLM / SGLang", cat="大模型推理引擎", chapter="llmapp",
    one="面向高吞吐生产部署的大模型推理引擎，通过 PagedAttention、连续批处理和前缀缓存榨干显存与 GPU 算力。",
    say="vLLM 和 SGLang 是私有化部署大模型最主流的两套生产级推理引擎，均暴露 OpenAI 兼容接口。直接用原生框架跑推理，吞吐会被三件事卡死：KV Cache 连续预分配产生大量显存碎片、静态批处理要等整批最慢请求结束、相同系统提示词每次都重复计算。vLLM 用 PagedAttention 把 KV Cache 像虚拟内存一样分页管理，配合连续批处理让新请求随时加入、完成即释放；SGLang 进一步用 RadixAttention 前缀树高效复用多轮对话、RAG 和 Agent 的共享前缀，并在结构化 JSON 约束解码上表现突出。代价是 GPU 集群运维、显存与抢占调参和闲置成本都要自己扛。有数据不出域合规、自有微调模型或高且稳定的持续流量时值得自建；低频波动流量或依赖闭源旗舰模型时，直接调商业 API 更划算。",
    points=[
        "Prefill 偏计算密集决定 TTFT，Decode 偏显存带宽密集决定 TPOT / ITL",
        "PagedAttention 按块分页管理 KV Cache，消除显存碎片并支撑块级前缀复用",
        "Continuous Batching 在 token 级动态组批，配 Chunked Prefill 缓解长输入阻塞解码",
        "Prefix Caching / SGLang RadixAttention 复用公共前缀 KV，大幅压低多轮和 Agent 的 TTFT",
        "张量并行（TP）与 FP8 / AWQ / GPTQ 量化决定显存能否装下模型权重与并发 KV 空间",
        "长上下文高并发下 KV 池打满会触发抢占重算，压测必须用真实长度分布看 Goodput",
    ],
    features=[
        dict(name="PagedAttention 分页 KV Cache", desc="把每个请求动态增长的 KV Cache 拆成固定大小的非连续显存块，用页表映射逻辑与物理块，几乎消除传统连续预分配的显存碎片，大幅提升单卡可承载并发数。"),
        dict(name="Continuous Batching 与 Chunked Prefill", desc="在每次 token 生成迭代中动态插入新请求、剔除已完成请求，摆脱静态批等最慢请求的浪费；开启 Chunked Prefill 后把超长输入切块与 Decode 混跑，平抑解码尾延迟毛刺。"),
        dict(name="Prefix Caching 与 RadixAttention", desc="缓存并复用相同 token 前缀对应的 KV Cache；SGLang 通过基数树（Radix Tree）和 LRU 策略管理多分支共享前缀，显著加速固定系统提示词、RAG 公共文档与多轮 Agent 循环。"),
        dict(name="并行切分与模型量化", desc="单卡装不下模型时用张量并行（TP）把层内权重切到多张高速互联 GPU，或用流水线并行（PP）跨机扩展；支持 FP8、AWQ、GPTQ 量化减小权重体积，为 KV Cache 腾出空间并加速解码。"),
        dict(name="结构化约束解码与投机解码", desc="通过有限状态机约束采样让模型严格输出合法 JSON Schema 或正则格式，SGLang 的压缩状态机跳转开销极低；也支持投机解码（Speculative Decoding）用小草稿模型加速长文本输出。"),
        dict(name="OpenAI 兼容接口与指标暴露", desc="开箱提供 /v1/chat/completions、流式 SSE、Tool Calling 解析和 Prometheus /metrics 端点，方便业务网关在商业 API 与自建模型间低成本切换或混合路由。"),
        dict(name="显存配额与抢占保护", desc="通过 gpu_memory_utilization、max_model_len、max_num_seqs 与 max_num_batched_tokens 管控显存和批规模；KV 池耗尽时调度器会抢占部分请求重算或换出，防止进程直接 OOM 崩溃。"),
    ],
    pros=[
        dict(point="同样显卡下吞吐与并发提升数倍", why="分页显存管理叠加连续批处理大幅提高 GPU 利用率，高并发下每秒输出 token 远超原生推理，直接摊薄单次请求算力成本。"),
        dict(point="多轮对话与 Agent 场景首字延迟骤降", why="命中 Prefix Cache / RadixAttention 后免去数千公共前缀 token 的重复 Prefill，显著压低 TTFT 并释放大量前向计算力。"),
        dict(point="数据不出域且模型版本完全可控", why="业务数据与私有微调权重全留在自有集群，不受外部供应商 429 限流、暗改模型快照或服务波动影响，便于长期锁版回归。"),
        dict(point="协议标准，易于落地混合模型路由", why="兼容 OpenAI 协议后，高频简单任务走自建开源小模型降本、疑难任务路由到外部大模型，上层业务代码几乎零改动。"),
    ],
    cons=[
        dict(point="GPU 基础设施与推理运维门槛高", impact="涉及驱动、CUDA、多卡 NCCL 通信、冷启动加载大权重（几十秒到数分钟）和按显存队列指标扩缩，缺乏专职运维极易踩坑。"),
        dict(point="KV 显存打满触发抢占会导致延迟雪崩", impact="高并发叠加长上下文耗尽 KV 池后，调度器频繁抢占重算在途请求，服务看似没报 OOM 但 TTFT 和 TPOT 瞬间飙升十倍。"),
        dict(point="量化与解析配置可能引入隐蔽质量退化", impact="激进低比特量化（权重或 KV 量化）以及不匹配的 chat_template / 工具解析器，会在复杂推理、代码生成和严格 JSON 上悄悄拉低准确率。"),
        dict(point="低流量或大波峰场景自建反而更贵", impact="GPU 实例按小时固定计费，半夜和低谷期空转一样烧钱；如果调用稀疏或峰值脉冲极高，自建总成本常高于按 token 付费的商业 API。"),
    ],
    use=[
        dict(scene="数据合规与隐私严苛的私有化场景", why="金融、政务、医疗或核心企业知识库不允许原文发往公有云 API，必须内网自建开源或私有模型。"),
        dict(scene="高且平稳的持续生产流量", why="如高频分类、结构化抽取、查询改写和内部 RAG 生成，GPU 长期保持高负载率时单百万 token 成本明显优于商业 API。"),
        dict(scene="部署自有微调模型或高前缀复用任务", why="承载自训全参/LoRA 微调权重，或共享超长系统提示词与工具定义的批量 Agent 任务，吃满前缀缓存和约束解码红利。"),
        dict(scene="对延迟 SLO 与模型快照锁定有刚性要求", why="不能接受外部供应商高峰 429 或静默更新权重，需要完全掌控版本灰度、配额隔离和尾延迟上限。"),
    ],
    skip=[
        dict(scene="项目冷启动验证、低频或波峰波谷极悬殊的小流量", alt="直接调用商业模型 API", why="按实际 token 付费零闲置成本，省去买卡、调优和值守人力，等月账单或合规要求明确后再评估自建。"),
        dict(scene="核心体验强依赖顶级闭源旗舰模型的复杂推理", alt="商业旗舰 API（可搭配自建小模型做路由分流）", why="若开源模型在业务评测集上能力差一截，省下算力钱换来答不准反而拖垮业务转化。"),
        dict(scene="本地个人开发调试或无并发的端侧离线运行", alt="Ollama / llama.cpp", why="本地开发更看重一键启动与本地 CPU / 单卡兼容，不必折腾面向生产多卡高并发的推理引擎。"),
        dict(scene="无实时延迟要求的超大规模离线批处理", alt="离线 Batch 推理任务", why="离线任务可以按最大批打满显卡、跑完释放资源，比常驻低延迟在线副本省得多。"),
    ],
    decide=[
        "算清 TCO 账：把真实波峰波谷下的 GPU 闲置率、存储网络与运维人力算进去，和同等能力的商业 API 账单比真的更划算吗？",
        "业务红线是 TTFT、TPOT 还是总吞吐？最大上下文与真实输出长度分布是多少，目标显卡放完权重还剩多少 KV 并发空间？",
        "vLLM 还是 SGLang？拿目标模型架构、量化格式、前缀复用比例和结构化 JSON 约束需求，在真实样本上跑同卡实测比对。",
        "如果为了省卡上 FP8 / AWQ 量化，是否在业务核心评测集上验过准确率、工具调用和长文提取无明显退化？",
        "多副本部署时网关是否支持前缀/会话亲和路由（Prefix-Aware Routing）？普通轮询会把各实例的前缀缓存打散失效。",
        "冷启动权重加载需要几分钟？混合长短输入时怎么设 max_model_len、Chunked Prefill 和单请求超时防长请求拖垮整卡？",
    ],
    vs=[
        dict(other="vLLM vs SGLang", diff="两者都是高吞吐生产级推理引擎：vLLM 社区最庞大、新模型和硬件适配最快、生态工具最全；SGLang 凭借 RadixAttention 前缀树和低开销结构化约束解码，在多轮 Agent 高前缀复用和 JSON 输出场景常有更优延迟与吞吐，选型应以目标模型实测为准。"),
        dict(other="商业模型 API", diff="商业 API 零运维、按量付费且能第一时间用到顶级闭源模型，但存在数据出域、高峰 429 和规模放大后费用线性增长的问题；自建 vLLM / SGLang 胜在数据可控、微调自由和高稳态流量下的低边际成本，代价是固定显卡与运维投入。"),
        dict(other="Ollama / llama.cpp", diff="Ollama 和 llama.cpp 偏本地开发和低配机器单人使用，上手极简；但在多卡张量并行、高并发连续批处理、PagedAttention 显存利用率和生产级监控吞吐上远不及 vLLM / SGLang。"),
    ],
    test=[
        dict(area="真实分布下的 TTFT / TPOT / Goodput", items=[
            "从真实业务抽样输入和输出长度分布（含 P50 / P95 / P99 长尾，而非固定短句），分档加压统计 TTFT、TPOT / ITL、端到端延迟和满足延迟红线下的有效吞吐（Goodput）",
            "构造‘短交互 + 超长文档请求’混跑，对比开关 Chunked Prefill 前后短请求的 TPOT P99，验证长 Prefill 不会把正常流式对话卡顿",
        ]),
        dict(area="KV 显存压力、抢占与输入越界", items=[
            "逐步拉高并发和上下文长度逼近 max_model_len，持续采集 /metrics 的 gpu_cache_usage_perc、num_requests_waiting 和 num_preemptions，标定发生抢占雪崩的临界并发",
            "发送超长输入（超过 max_model_len）和极端 max_tokens，断言服务快速返回 400 校验错误而非拖死或触发 OOM",
        ]),
        dict(area="前缀缓存命中与多副本路由", items=[
            "构造带 4K～8K 公共系统提示词或共享文档的多轮压测流，验证开启 Prefix Caching / RadixAttention 后的缓存命中率与 TTFT 降幅",
            "在多副本前对比普通轮询与前缀/会话亲和路由，实测缓存命中率差距，确认网关路由不会把前缀缓存优势打散",
        ]),
        dict(area="量化质量与协议兼容验证", items=[
            "拿同一份业务评测集分别跑原精度（BF16）与量化版本（FP8 / AWQ），比对业务准确率、长文细节召回、严格 JSON 合规率与 Tool Calling 成功率",
            "核对流式 SSE 协议细节：首尾 chunk 结构、finish_reason（stop / length / tool_calls）、usage 计数准确度以及客户端中途断连后显存及时释放",
        ]),
        dict(area="冷启动与多卡故障恢复", items=[
            "实测新容器从拉镜像、挂载加载大模型权重到 /health 就绪的完整冷启动耗时，据此校准 K8s startupProbe 窗口，防止权重没加载完就被误杀重启",
            "多卡张量并行下演练单卡异常或突发排队超载，验证请求超时熔断、错误清晰回传和节点重启恢复时间",
        ]),
    ],
    issues=[
        dict(symptom="并发刚一上去，TTFT 和每 token 间隔（TPOT）突然飙升十倍", cause="KV Cache 显存打满触发大量请求抢占重算，或超长 Prefill 请求独占算力阻塞了同批 Decode", check="查 /metrics 的 gpu_cache_usage_perc、num_requests_waiting 与 num_preemptions；检查 max_model_len、max_num_batched_tokens 配置与 Chunked Prefill 开关。"),
        dict(symptom="服务一启动就报 CUDA Out of Memory，或压测中途突然崩溃", cause="模型权重、激活值、CUDA Graph 与预留 KV（gpu_memory_utilization）总和超出单卡显存，或 max_model_len 设得过大", check="核对启动日志显存占用、TP 卡数与量化精度；适度调低 gpu_memory_utilization 或 max_model_len，排查宿主机是否有残留进程占卡。"),
        dict(symptom="开了 Prefix Caching，但线上多轮对话 TTFT 几乎没降", cause="提示词头部混入了动态时间戳或请求 ID 导致前缀无法匹配，或多副本随机负载均衡把同会话打散到不同节点", check="打印发往引擎的完整 prompt 核对公共前缀是否逐 token 一致，把动态字段移到末尾；查 /metrics 前缀命中率并在网关配置前缀/会话亲和路由。"),
        dict(symptom="切到自建量化模型后，结构化 JSON 解析或工具调用频频失败", cause="低比特量化导致指令遵循退化，或引擎启动参数里的 chat_template 与 tool-call-parser 和模型版本不匹配", check="抓引擎原始输出与渲染后的完整 prompt 对照 BF16 基线复测；核对 chat_template、tool-call-parser 及结构化约束解码配置。"),
    ],
    followups=[
        dict(q="TTFT、TPOT 和总吞吐为什么常常互相打架？压测时该怎么取舍？", a="Prefill 一次性处理整段输入，属计算密集型，决定首字延迟 TTFT；Decode 每步只吐 1 个 token 却要扫全量权重和 KV Cache，属显存带宽密集型，决定生成流畅度 TPOT。拉大并发批能提高总吞吐，但单批计算加重会同时拖慢 TTFT 和 TPOT。生产压测不能盲追极限总吞吐，应先定业务延迟红线（如 TTFT P95 和 TPOT 上限），在红线内求最大有效吞吐（Goodput）。"),
        dict(q="PagedAttention 到底解决了什么问题？和 Prefix Caching 有什么关系？", a="早期引擎按最大长度提前给每个请求划一块连续显存存 KV Cache，而真实输出大多远短于上限，造成大量内部碎片和预留浪费，严重限制并发数。PagedAttention 把 KV Cache 切成固定块按需分配、逻辑连续物理离散，几乎消除碎片；正因为 KV 成了块级管理，多个请求共享同一段系统提示词时就能直接复用同一批只读物理块，顺理成章衍生出 Prefix Caching。"),
        dict(q="为什么多副本部署后，Prefix Caching 的加速效果经常消失？", a="因为前缀 KV 缓存在每个推理实例各自的显存或本地主存中。如果网关用普通轮询把同一多轮会话或同一批共享背景的请求随机打到不同副本，每次都要从头重算 Prefill，缓存命中率会随副本数骤降。工程上需要在推理网关层配置按会话 ID 或公共前缀哈希的亲和路由，同时在目标副本过载时支持降级溢出到空闲副本。"),
        dict(q="老板问自建 vLLM / SGLang 能不能省钱，你怎么回答？", a="先分三条线算账：有硬合规数据不出域或跑自有微调模型，那是刚需直接自建；如果只是为了省钱，必须拿业务真实流量曲线算总成本——显卡按小时计费，低谷期空转和 GPU 运维人力都是固定开销。只有持续且平稳的高流量、且开源模型在业务评测集上质量过关时，自建单 token 成本才明显胜过商业 API；冷启动、大波峰或依赖闭源旗舰能力时，直接买 API 更省。"),
    ],
)
