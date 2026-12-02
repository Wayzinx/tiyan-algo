PROFILE = dict(
    id="pgvector", order=13, name="PostgreSQL + pgvector", cat="关系与向量一体库", chapter="rag",
    one="给 PostgreSQL 加上向量类型和近似检索索引，让事务、权限过滤、全文和向量召回落在同一库里。",
    say="PostgreSQL 装上 pgvector 扩展后，可以在同一张业务表里同时存结构化字段、全文索引和 embedding 向量，用标准 SQL 做事务更新、权限过滤和向量近似检索。好处是不用多运维一套专用向量库，文档增删改和权限变更能跟向量在同一个事务里提交，天然没有双写同步延迟。代价是单机内存和算力有限：HNSW 索引图非常吃内存，高选择性条件过滤容易让 ANN 召回不足，大规模高频更新还会带来 MVCC 膨胀。中小规模 RAG、强权限过滤或初创项目首选它；向量涨到千万级以上、多租户隔离和高并发 QPS 压不住时，再迁专用向量库。",
    points=[
        "关系数据、元数据权限与向量同库同事务，文档删除和权限变更立即可见",
        "支持精确扫描、IVFFlat 分桶和 HNSW 构图，可用半精度 halfvec 省一半内存",
        "配合 tsvector 或 BM25 扩展（如 pg_search），一库实现向量加关键词混合召回",
        "WHERE 过滤叠加 ANN 易出现召回不足，需结合迭代扫描、分区或调大搜索宽度",
        "高频更新删除会产生死元组与索引膨胀，要关注 autovacuum 和 CONCURRENTLY 建索引",
        "几万到数百万级够用且运维最省；千万级以上高并发和独立扩缩容再迁专用向量库",
    ],
    features=[
        dict(name="向量类型与距离算子", desc="支持 vector（float32）、halfvec（float16）、bit 二值量化和 sparsevec 稀疏向量，提供 L2、余弦和内积算子；查询算子必须与建索引时的 operator class 一致才会走索引。"),
        dict(name="HNSW 与 IVFFlat 索引", desc="HNSW 构建多层近邻图，召回高、查询稳且支持空表直接建索引和增量写，但建图慢且吃内存；IVFFlat 按聚类分桶，省内存、构建快，但需先有代表性数据且分布漂移后要重建。"),
        dict(name="ACID 事务与原生 JOIN", desc="文档正文、版本号、权限表和 chunk 向量在同一事务内增删改，不会出现文档已删或权限收回后向量仍能搜到的窗口，也能直接与业务表 JOIN 过滤。"),
        dict(name="一库混合检索（BM25 + 向量）", desc="结合 PostgreSQL 原生 tsvector / GIN 或 pg_search 等 BM25 扩展做关键词检索，在一条 SQL（CTE + RRF）里融合向量召回，省掉额外的全文检索同步链路。"),
        dict(name="过滤检索与迭代扫描", desc="常规 ANN 先取有限近邻再做 WHERE 过滤，高选择性条件常导致返回不足 k 条；pgvector 0.8+ 提供 iterative_scan（strict / relaxed_order），过滤不够时自动扩大扫描范围。"),
        dict(name="表分区与部分索引", desc="按租户、知识库或时间建分区表，或为热点租户建部分索引（Partial Index），把单张巨大的 HNSW 图拆小，既保过滤召回又降低单次重建和清理成本。"),
        dict(name="在线建索引与会话级调参", desc="支持 CREATE INDEX CONCURRENTLY 减少建索引对线上写入的阻塞；查询时可按会话或事务动态调整 hnsw.ef_search、ivfflat.probes，在召回率与延迟之间权衡。"),
    ],
    pros=[
        dict(point="架构极简，免同步天然一致", why="文档、权限、chunk 和向量共处一库一事务，省掉 CDC、双写补偿和对账链路，小团队几乎零额外运维负担。"),
        dict(point="复杂权限与元数据过滤极强", why="直接复用关系表 JOIN、复合索引和行级安全策略（RLS），能在检索层严格落实按人、按部门、按有效期的访问隔离。"),
        dict(point="一库跑通混合检索和业务拼装", why="单条 SQL 即可完成关键词召回、向量召回、RRF 融合以及文档标题和权限拼装，减少跨组件网络往返与局部失败。"),
        dict(point="生态成熟，备份与排障工具现成", why="复用 PostgreSQL 现成的备份恢复、只读副本、连接池和 EXPLAIN 诊断体系，不必从零建立新存储的监控与值守规范。"),
    ],
    cons=[
        dict(point="HNSW 内存和建图开销高", impact="千万级高维 float32 向量加 HNSW 图动辄占用几十 GB 内存；一旦索引放不下 shared_buffers 与页缓存，随机磁盘 I/O 会让查询 P99 急剧恶化。"),
        dict(point="高选择性过滤下 ANN 容易漏召回", impact="当目标租户或条件只占全表 1% 以下时，常规后过滤会把近邻候选几乎滤空；开启迭代扫描能补召回，但会放大遍历量和尾延迟。"),
        dict(point="高频更新带来 MVCC 与索引膨胀", impact="文档反复重写会留下大量死元组，HNSW 图不会立即释放已删节点空间，长期运行既膨胀磁盘又拖慢扫描，依赖 autovacuum 与定期在线重建。"),
        dict(point="横向扩展受单机与主从架构限制", impact="计算与存储耦合在单主库和只读副本上，难以像专用向量库那样把亿级索引按分片拆到多台机器并行检索或按租户冷热分层卸载。"),
    ],
    use=[
        dict(scene="企业内部知识库与中小规模 RAG", why="几万到数百万 chunk，文档常更新且强依赖组织架构或角色权限过滤，一库搞定事务与召回性价比最高。"),
        dict(scene="AI 应用冷启动与早期上线", why="业务原本就有 PostgreSQL 存用户、会话和文档，直接装上 pgvector 即可交付，避免过早引入多套存储增加复杂度。"),
        dict(scene="结构化筛选 + 编号精确匹配 + 语义检索", why="如工单、合同或产品手册问答，同时按租户、状态、时间范围、关键词和语义相似度筛选，一库 SQL 融合最顺手。"),
        dict(scene="对删除和改权限有强一致可见要求", why="涉密文档下架或员工离职收回权限后必须立即不可检索，事务提交即生效比异步同步链路更可控。"),
    ],
    skip=[
        dict(scene="千万到亿级以上向量且要求高并发低延迟", alt="Milvus / Qdrant 等专用向量数据库", why="单机内存装不下全量图索引且跨节点分片并行受限，需要原生分布式分片、量化压缩与存算分离。"),
        dict(scene="重中文分词、同义词高亮与海量日志聚合", alt="Elasticsearch", why="PostgreSQL 原生全文在中文分词细调、高亮和海量日志聚合上弱于 ES，复杂文本搜索应优先评估 ES。"),
        dict(scene="数万租户各自独立知识库的大型 SaaS", alt="Qdrant / Milvus（多租户分区与按需加载）", why="在 PG 上建几万张分区或部分索引会拖垮系统目录与查询规划器，共享一张大图又易产生跨租户过滤干扰。"),
        dict(scene="资料总量只有几十份小文档且极少变动", alt="直接放长上下文或进程内精确扫描", why="总数据量极小时精确扫描仅需几毫秒甚至可直接进模型窗口，连建 ANN 索引和调参的复杂度都能省掉。"),
    ],
    decide=[
        "未来一年向量规模（chunk 数 × 维度 × 精度）是多少？换用 halfvec 后全量 HNSW 图能否放进目标机器内存？",
        "过滤条件的选择性有多严（例如单租户占比是否低于 1%）？实测带过滤的 Recall@k 与 P99 延迟能否达标？",
        "文档更新、删除和权限变更有多频繁？能否接受异步延迟，还是必须跟业务写入在同一事务里生效？",
        "中文关键词和编号精确检索占多大比例？PostgreSQL 的 tsvector 或 pg_search 扩展在真实语料上是否够用？",
        "团队是否已有成熟的 PG 运维能力？如果另上专用向量库，多出来的同步、对账、监控和故障演练由谁承担？",
    ],
    vs=[
        dict(other="Milvus / Qdrant", diff="pgvector 把向量融进关系库，强在 ACID 事务、复杂 JOIN 和零同步架构，适合百万级以内；Milvus / Qdrant 专为海量向量打造，在千万级以上分片扩展、多种量化、原生稀疏+稠密混合和多租户隔离上更有优势。"),
        dict(other="Elasticsearch", diff="ES 强在成熟分词、BM25 相关度调优、高亮和聚合统计，也支持向量检索；pgvector 强在关系事务一致、权限 JOIN 与低运维成本。已有 PG 且以中等规模 RAG 为主选 pgvector，重搜索重分词选 ES。"),
        dict(other="FAISS", diff="FAISS 是进程内算法库，不提供持久化、事务、网络服务和复杂元数据过滤，适合离线评测或只读内存服务；线上需要持久更新、权限过滤和并发查询时应选 pgvector 或专用向量库。"),
    ],
    test=[
        dict(area="执行计划与算子对齐", items=[
            "用 EXPLAIN (ANALYZE, BUFFERS) 检查带 ORDER BY embedding <=> $1 LIMIT k 的核心查询，确认走 HNSW / IVFFlat 索引扫描而非退化成全表 Seq Scan",
            "核对查询距离算子（<=> / <-> / <#>）与建索引 operator class 一致；验证带 WHERE 条件时规划器是否误选普通 B-Tree 导致向量排序扫全表",
        ]),
        dict(area="召回率与过滤检索验证", items=[
            "固定真实评测集，关闭索引（SET enable_indexscan = off）跑全表精确扫描作为基准，对比不同 m、ef_construction、ef_search 下的 Recall@10 与 P99",
            "构造低选择性过滤（目标租户仅占 0.5%～2%），复现常规后过滤返回不足 k 条或召回骤降，再开启 hnsw.iterative_scan 复测召回率与耗时增幅",
            "造其他租户或已失效版本的高度相似文档作负例，断言 WHERE 过滤与 RLS 策略下跨租户零泄露",
        ]),
        dict(area="事务一致性与增量更新", items=[
            "在单事务内更新文档正文、修改权限表并替换对应 chunk 向量，同时并发查询，验证提交前不可见、提交后立即可见、回滚后无残留",
            "删除某文档的全部 chunk 后立即按原问题检索，断言不再命中已删内容，验证无异步同步延迟窗口",
        ]),
        dict(area="混合检索与数据边界", items=[
            "准备含精确型号、错误码和同义改写的混合查询集，对比纯向量、纯 tsvector/BM25 与 CTE + RRF 融合的 Top K 命中率",
            "测试维度不匹配、空向量、NaN / Inf 和全零向量做余弦距离时的错误与边界行为，防止异常入库破坏索引",
        ]),
        dict(area="内存容量、膨胀与在线建索引", items=[
            "按生产目标量级灌数，对比 vector 与 halfvec 的索引体积、建图耗时和内存占用，实测索引超出内存后页缓存命中率下降与 P99 劣化曲线",
            "高并发读写期间执行 CREATE INDEX CONCURRENTLY，检查 pg_locks 是否阻塞业务写以及 maintenance_work_mem 是否够用",
            "模拟连续 30%～50% 文档批量删改重灌，监测 pg_stat_user_tables 死元组、autovacuum 进度、表与索引膨胀及查询延迟变化",
        ]),
    ],
    issues=[
        dict(symptom="加了 WHERE 过滤条件后，LIMIT 10 只返回两三条或漏掉明显相关块", cause="ANN 索引先取有限近邻再过滤，条件选择性过高把候选几乎全部筛掉", check="用 EXPLAIN (ANALYZE, BUFFERS) 看 Rows Removed by Filter；检查 hnsw.ef_search 与是否开启 hnsw.iterative_scan，或评估按租户建分区与部分索引。"),
        dict(symptom="明明建了 HNSW 索引，查询却依然慢且 CPU 打满", cause="距离算子与索引 operator class 不匹配、缺少 LIMIT、隐式类型转换或统计信息过期导致走 Seq Scan", check="跑 EXPLAIN (ANALYZE, BUFFERS) 核对实际走没走向量索引；对照距离符号与建索引语句，执行 ANALYZE 并核对列类型。"),
        dict(symptom="数据量增长后查询 P99 陡增，磁盘随机读 I/O 飙升", cause="HNSW 索引体积超出可用内存，图遍历频繁触发磁盘随机读", check="用 pg_relation_size 查索引体积，对照 shared_buffers 与空闲内存；查 pg_statio_user_indexes 命中率，评估切 halfvec、扩容或按租户分区。"),
        dict(symptom="文档频繁覆盖更新一段时间后，磁盘翻倍且检索越来越慢", cause="MVCC 积累大量死元组，autovacuum 未跟上，HNSW 图里残留大量指向死行的节点", check="查 pg_stat_user_tables 的 n_dead_tup 和上次 vacuum 时间；调低表级 autovacuum 触发比例，低峰期用 REINDEX INDEX CONCURRENTLY 瘦身。"),
    ],
    followups=[
        dict(q="pgvector 的 HNSW 和 IVFFlat 应该怎么选？", a="绝大多数线上场景优先选 HNSW：召回高、延迟稳，支持空表直接建索引和增量写入，代价是建图慢、内存占用大。IVFFlat 构建快、内存省，但必须先有一定规模数据训练聚类中心，数据分布变了还得重建。内存紧张时先考虑 HNSW 搭配 halfvec 半精度，比盲目退回 IVFFlat 稳得多。"),
        dict(q="为什么加了权限或租户 WHERE 过滤后，pgvector 召回会断崖式下跌？", a="因为传统 ANN 索引按向量距离排序吐出有限候选，再交由过滤条件筛选；当目标租户只占全表 1% 时，前几十个近邻可能几乎全属于其他租户。解决方式一是启用 pgvector 0.8+ 的迭代扫描让引擎自动扩大遍历，二是按租户建分区或部分索引，三是在租户极多且数据大时评估专用向量库。"),
        dict(q="怎么判断什么时候该从 pgvector 迁移到 Milvus 或 Qdrant？", a="看压测和运维指标而不是凭感觉：当向量索引（即便已用 halfvec 压缩）装不进单机合理内存、带真实过滤的 P99 或峰值 QPS 压测不达标、海量租户让分区维护失控，或离线大规模重刷向量开始影响线上主库事务时，就该把向量检索拆出去上专用向量库。"),
        dict(q="你怎么验证 HNSW 参数调优真的有效，没有牺牲召回率？", a="拿几百条带真实过滤条件的业务查询，先在测试库关闭索引跑全表精确扫描得到标准 Top K，再开启 HNSW 扫描多组 ef_search 与迭代扫描参数，画出 Recall@10 与 P99 延迟曲线；选出召回稳定达标（如 95% 以上）且尾延迟在预算内的拐点，固化进回归基线。"),
    ],
)
