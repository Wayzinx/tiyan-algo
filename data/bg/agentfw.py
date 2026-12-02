CHAPTER = dict(
    id="agentfw",
    order=14,
    name="Agent 框架与编排",
    blurb="从主循环、LangGraph 到工具协议、多 Agent 与评测",
    map="""| 板块 | 必会问题 | 一句话答案 |
|---|---|---|
| 主循环 | Agent 怎么跑、什么时候停？ | 模型返回工具调用，程序执行并回填结果，再问模型；没有工具调用或撞上步数、预算上限就停。 |
| LangChain | 核心抽象有哪些？ | 模型、提示、消息、工具、解析器都实现 Runnable，用管道符组合，invoke、stream、batch 一套接口。 |
| LangGraph | StateGraph 怎么理解？ | 共享 State，节点返回部分更新，条件边按状态路由，reducer 决定字段怎么合并，允许有环。 |
| 持久化 | 怎么断点恢复和人工审批？ | checkpointer 按 thread_id 存每个超步的快照；interrupt 暂停，Command(resume) 恢复，被中断节点会重跑。 |
| 工具 | 工具怎么设计？ | 描述讲清适用边界，参数收窄，返回精简并带 ID，错误可行动，危险操作要确认。 |
| 协议 | MCP 和 A2A 是什么？ | MCP 让应用用统一协议接工具和数据；A2A 让 Agent 之间委派长任务，二者互补。 |
| 模式 | 工作流还是 Agent？ | 能画成流程图就用工作流；路径依赖中间结果才用 ReAct 或先规划后执行。 |
| 多 Agent | 什么时候拆、怎么编排？ | supervisor 分派汇总，handoff 转交控制权；工具太多、可并行、需隔离时才拆。 |
| 记忆 | 短期和长期记忆怎么做？ | 短期是 thread 内状态加裁剪摘要；长期是跨 thread 的 Store 加写入与检索策略。 |
| 选型 | 框架、厂商 SDK、低代码还是自研？ | 看复杂度、谁维护、可测试性和约束：低代码快验证，图框架管复杂流程，厂商 SDK 循环开箱即用。 |
| 可靠性 | 长任务怎么不崩？ | 压缩上下文、子 Agent 隔离、检查点恢复、分层重试、外部副作用幂等。 |
| 评测 | 怎么调试和验收？ | trace 看过程；结果、轨迹、单步三层评测；多次运行看成功率，接回归门禁。 |

**复习顺序**：先手写一遍三十行的工具调用循环，讲清停止条件；再用 LangGraph 把它改成 StateGraph，加上 reducer、条件边、checkpointer 和一个审批 interrupt。这一轮覆盖前四行，也是面试追问最密的部分。第二轮练工具设计和 MCP，拿自己设计过的 skill 逐个对照描述、参数和错误语义。第三轮看模式、多 Agent 和记忆，每个都准备一个“什么时候不该用”的反例。最后把选型、长任务和评测串成一个项目故事：为什么这样选、怎么保证不崩、怎么证明改动让它变好了。框架 API 变化快，背概念和取舍，具体类名以官方文档为准。""",
    cards=[
        dict(
            id="agentfw-loop",
            q="Agent 的主循环是怎么跑的？框架替你做了什么？",
            alt=["ReAct 是什么？和现在的 function calling 有什么关系？", "Agent 什么时候应该停下来？"],
            level=1,
            short="Agent 本质是一个循环：把消息和工具定义发给模型，模型要么直接回答，要么返回工具调用；程序执行工具，把结果带着调用 ID 回填进上下文，再问模型，直到不再调用工具或撞上步数、时间、预算上限。ReAct 是“想一步、做一步、看结果”，现在多由原生 tool calling 实现。框架替你做消息格式、工具 schema、循环与停止、持久化、流式和 trace。",
            points=[
                "循环：模型决定调用工具，程序执行并回填结果，直到不再调用",
                "ReAct 是推理与行动交替；原生 tool calling 取代了文本解析",
                "停止条件：无工具调用、最大步数、超时与预算、显式完成工具",
                "结果要带调用 ID 回填，工具报错也作为观察结果交给模型",
                "框架负责 schema、消息拼装、循环控制、持久化、流式和 trace",
            ],
            explain="""### 先手写一遍，就知道框架在包什么
下面是不依赖任何框架的最小循环，`llm.chat` 是示意接口，各厂商字段名不同：

```python
def run_agent(llm, tools, messages, max_steps=10):
    registry = {t.name: t for t in tools}
    for step in range(max_steps):
        reply = llm.chat(messages, tools=[t.schema for t in tools])
        messages.append(reply)                 # 助手消息，可能带 tool_calls
        if not reply.tool_calls:               # 模型不再要工具：正常结束
            return {"status": "done", "answer": reply.content}
        for call in reply.tool_calls:          # 一轮可能有多个调用
            tool = registry.get(call.name)
            try:
                result = tool.run(**call.args) if tool else f"未知工具 {call.name}"
            except Exception as e:             # 错误也是一种观察
                result = f"ERROR: {e}"
            messages.append({"role": "tool", "tool_call_id": call.id, "content": str(result)})
    return {"status": "step_limit", "messages": messages}   # 截停不能算成功
```

执行工具的是你的程序，不是模型。模型只输出“想调哪个工具、参数是什么”。OpenAI 风格的接口用 `finish_reason` 为 `tool_calls` 表示要调工具，结果用 role 为 tool 的消息回填；Anthropic 风格用 `stop_reason` 为 `tool_use`，结果作为 `tool_result` 内容块放进下一条 user 消息。细节以各家文档为准，但形状一样。

### ReAct 和 tool calling 的关系
ReAct（Reasoning + Acting）论文里，模型按文本格式输出 `Thought / Action / Observation`，程序用正则解析 Action 去执行，再把结果作为 Observation 拼回提示。格式一错就解析失败。现在主流模型都训练了结构化工具调用，参数是 JSON，解析问题基本消失；推理可以写在文本里，也可以在模型的思考过程里。所以今天说“ReAct Agent”，通常就是指这个工具调用循环：观察结果决定下一步。

### 什么时候停
- 正常停：模型本轮没有工具调用，给出最终回答。
- 硬上限：最大步数（LangGraph 里是 recursion_limit）、总耗时、token 或费用预算。
- 显式完成：提供一个 `submit_result` 工具或结构化输出 schema，模型调用它即结束，便于拿到固定格式。
- 外部打断：护栏检测到违规、需要人工审批、检测到同一工具同一参数反复调用。

返回值要区分“完成”和“被截停”，上层才能决定重试、人工接管还是放宽预算。

### 框架替你做了什么
从函数签名生成工具 schema；抹平各厂商消息格式；循环、停止和并行工具执行；状态持久化与断点恢复；人工审批的暂停与恢复；流式输出 token 和事件；重试与模型回退；回调与 trace。框架不替你做的：工具语义设计、权限边界、评测和门禁。

### 面试怎么说
先画循环：问模型、执行工具、回填结果、判断停止。再列停止条件，强调截停要单独上报。最后一句话说框架的价值在循环之外的持久化、审批、流式和观测。""",
            followups=[
                dict(q="模型一次返回多个工具调用怎么处理？", a="这是并行工具调用。彼此无依赖时可以并发执行，但每个结果都要带对应调用 ID 回填，并且下一次请求模型前要把这一轮的结果补齐；有写操作或先后依赖时应串行，或在描述里引导模型分步调用。"),
                dict(q="撞到最大步数时应该返回什么？", a="不能伪装成成功。返回明确的未完成状态、已完成的步骤和最后的中间结果，交给上层决定重试、人工接管还是放宽预算；评测统计里也要把截停单独计数。"),
                dict(q="工具报错应该抛异常还是返回给模型？", a="可恢复的错误（参数不对、资源不存在、限流）以结构化信息返回给模型，让它改参数或换路；不可恢复的错误（鉴权失败、违反策略）应终止循环并上报，而不是让模型反复撞墙。"),
            ],
            pitfalls=[
                "以为工具是模型自己执行的，实际执行和权限控制都在你的程序里。",
                "只靠模型自己说“完成了”来停，没有步数、预算和超时兜底。",
                "回填时丢了调用 ID，或一轮多个调用只回填了一部分，导致接口报错。",
            ],
            hook="测开视角：主循环的每一步都是可断言的事件，第几轮调了什么工具、参数是什么、出错后有没有换路、为什么停。如果做过“状态机 + 硬门禁”这类约束，它本质是在这个循环外加了一层确定性约束；面试时可以说“我把自由循环收敛成了带门禁的状态图”。",
            mnemonic="问模型、跑工具、回填结果、看停没停。",
        ),
        dict(
            id="agentfw-langchain",
            q="LangChain 的核心抽象有哪些？Runnable 是什么？",
            alt=["LCEL 的管道符到底做了什么？", "LangChain 和 LangGraph 是什么关系？"],
            level=1,
            short="LangChain 把 LLM 应用拆成可组合的组件：聊天模型、提示模板、消息、工具、输出解析器、检索器等，它们都实现 Runnable 接口，有 invoke、batch、stream 及异步版本，可用管道符串成链（LCEL），统一加重试、回退和回调。消息分 System、Human、AI、Tool，工具调用挂在 AIMessage 上。循环、状态和持久化交给 LangGraph，新版 LangChain 的 Agent 也构建在它之上。",
            points=[
                "Runnable 统一接口：invoke、batch、stream 及 a 前缀的异步版本",
                "LCEL 用管道符组合，字典自动变并行，普通函数可包成 Runnable",
                "消息类型：System、Human、AI（含 tool_calls）、Tool（带调用 ID）",
                "@tool 从函数签名和文档字符串生成 schema，bind_tools 绑定到模型",
                "with_retry、with_fallbacks、with_structured_output 等横切能力",
                "多轮记忆与带环流程交给 LangGraph 的 State 和 checkpointer",
            ],
            explain="""### 一张组件表
| 抽象 | 干什么 | 典型写法 |
|---|---|---|
| Chat Model | 统一不同厂商的聊天接口 | `init_chat_model(...)` 或各厂商的集成包 |
| Prompt Template | 把变量填成消息列表 | `ChatPromptTemplate.from_messages`，配 `MessagesPlaceholder` 放历史 |
| Message | 对话里的一条记录 | `HumanMessage`、`AIMessage`、`ToolMessage(tool_call_id=...)` |
| Tool | 带 schema 的可调用函数 | `@tool` 装饰器 |
| 输出解析 | 把文本变成对象 | `StrOutputParser`、`with_structured_output(PydanticModel)` |
| Retriever | 给查询返回文档 | `vectorstore.as_retriever()` |

### Runnable：一个接口，所有组件都能拼
```python
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

prompt = ChatPromptTemplate.from_messages([
    ("system", "你是测试用例评审助手，只输出问题列表。"),
    ("human", "{case}"),
])
chain = prompt | llm | StrOutputParser()     # 得到一个 RunnableSequence
chain.invoke({"case": "登录：输入正确密码应跳转首页"})
chain.batch([{"case": a}, {"case": b}], config={"max_concurrency": 4})
for chunk in chain.stream({"case": "..."}):
    print(chunk, end="")
safe = chain.with_retry(stop_after_attempt=3).with_fallbacks([backup_chain])
```
管道符之所以能用，是因为 Runnable 重载了运算符：上一步的输出就是下一步的输入，字典会被当成并行分支。统一接口的好处是“白送”的能力：batch 并发、流式、异步，以及 `config` 里的回调、tags、metadata 会一路传下去，tracing 平台能看到每一步。

### 工具与消息：Agent 的接口层
```python
from langchain_core.tools import tool

@tool
def get_case(case_id: str) -> dict:
    '''按用例 ID 查询用例详情，返回标题、步骤和最近一次执行结果。'''
    ...

llm_with_tools = llm.bind_tools([get_case])
ai = llm_with_tools.invoke("看一下 TC-1024 最近为什么失败")
ai.tool_calls   # 形如 [{'name': 'get_case', 'args': {'case_id': 'TC-1024'}, 'id': '...'}]
```
`bind_tools` 只是把 schema 发给模型，模型返回调用意图，执行仍要你（或 Agent 运行时）来做，结果包成 `ToolMessage` 回填。Message History 早期靠 Memory 类或 `RunnableWithMessageHistory` 按会话存取；现在官方更推荐把消息放进 LangGraph 的 State，用 checkpointer 按 thread 持久化。

### 和 LangGraph 的分工
LCEL 适合线性或有分支但无环的管道：提示、模型、解析，或检索加生成。需要循环、按状态分支、持久化、人工审批时，用 LangGraph。LangChain 1.0 之后把 `create_agent` 作为主要的 Agent 入口，底层跑在 LangGraph 上，并用中间件扩展；老的 Chain 和 AgentExecutor 归入遗留包。版本迭代快，具体入口以官方文档为准。

### 面试怎么说
“LangChain 是组件层加统一协议：所有组件都是 Runnable，所以能用管道组合，并统一获得批量、流式、异步和回调；工具和消息类型定义了模型与外部交互的格式；复杂编排交给 LangGraph。”""",
            followups=[
                dict(q="LCEL 链和直接写 Python 函数调用有什么区别？", a="逻辑上等价，但 LCEL 组件共享 Runnable 接口，自动获得批量并发、流式、异步、回调与 trace、重试回退等能力；代价是多一层抽象，报错栈更深。简单脚本直接写函数完全可以。"),
                dict(q="with_structured_output 是怎么保证结构的？", a="通常借助模型的工具调用或原生结构化输出能力，把 Pydantic 或 JSON Schema 交给模型，再解析校验返回值。它能大幅减少格式错误，但字段值对不对仍要业务校验，解析失败要有重试或兜底。"),
                dict(q="LangChain 的 Message History 现在怎么做？", a="早期用 Memory 类或 RunnableWithMessageHistory 按 session 存取；现在更推荐把消息放进 LangGraph 的 State，用 checkpointer 按 thread_id 持久化，再配合裁剪或摘要控制长度。具体 API 以官方文档为准。"),
            ],
            pitfalls=[
                "把 LangChain 和 LangGraph 当成竞品，其实一个是组件层，一个是编排运行时。",
                "背旧教程里的 LLMChain、AgentExecutor 当主流写法，不知道已转为遗留接口。",
                "以为 bind_tools 之后模型会自己执行工具，实际只返回 tool_calls。",
            ],
            hook="测开视角：Runnable 统一的 config 和回调让每一步都能打 tag、挂 trace，便于逐步断言和回放。面试时可以把自研平台里“步骤 + 统一执行器 + 统一日志”的设计对应到 Runnable + callbacks，说明你理解这层抽象为什么存在。",
        ),
        dict(
            id="agentfw-langgraph",
            q="LangGraph 的 StateGraph、节点、边和 reducer 怎么理解？",
            alt=["条件边和 Command 有什么区别？", "LangGraph 怎么防止 Agent 死循环？"],
            level=1,
            short="LangGraph 把 Agent 建模成状态机：先定义共享的 State（通常是 TypedDict），节点是读 State、返回部分更新的函数，普通边固定下一步，条件边用路由函数按 State 选下一步，可以形成循环。reducer 规定同一字段的多次更新怎么合并，比如消息用 add_messages 追加而不是覆盖。compile 之后得到 Runnable，可 invoke、stream，并挂 checkpointer。",
            points=[
                "State 是共享数据结构，节点只返回要改的字段",
                "普通边固定流转，条件边由路由函数按状态选下一个节点",
                "reducer 决定合并：默认覆盖，add_messages 或 operator.add 追加",
                "按超步执行，同一超步的节点可并行，写入经 reducer 合并",
                "允许循环，靠 recursion_limit 和路由里的硬上限防死循环",
                "compile 后是 Runnable，可 invoke、stream，可挂 checkpointer",
            ],
            explain="""### 用“生成用例 → 评审 → 打回重写”画一张图
```python
import operator
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

class State(TypedDict):
    messages: Annotated[list, add_messages]         # 追加，同 ID 则替换
    cases: list[str]                                # 无 reducer：后写覆盖
    review_log: Annotated[list[str], operator.add]  # 每轮评审意见拼接
    passed: bool
    attempts: int

def generate(state: State) -> dict:
    cases = draft_cases(state["messages"], state["review_log"])
    return {"cases": cases, "attempts": state["attempts"] + 1}   # 只返回改动

def review(state: State) -> dict:
    ok, issues = judge(state["cases"])
    return {"passed": ok, "review_log": issues}

def route(state: State) -> str:
    if state["passed"] or state["attempts"] >= 3:   # 业务上的硬上限
        return "end"
    return "retry"

builder = StateGraph(State)
builder.add_node("generate", generate)
builder.add_node("review", review)
builder.add_edge(START, "generate")
builder.add_edge("generate", "review")
builder.add_conditional_edges("review", route, {"retry": "generate", "end": END})
graph = builder.compile()
graph.invoke({"messages": [("user", "给登录接口写用例")], "review_log": [],
              "passed": False, "attempts": 0}, {"recursion_limit": 20})
```
注意路由函数是普通 Python：通过与否由 judge 给出，但“最多三轮”由代码决定，这就是“模型做判断，流转由确定性代码把关”。

### reducer 和超步
执行模型借鉴了 Pregel 的超步：一个超步里被触发的节点都跑完，它们返回的更新按字段的 reducer 合并进 State，再进入下一个超步。没有 reducer 的字段直接覆盖；如果同一超步里两个并行节点都写了同一个无 reducer 的字段，LangGraph 会报并发更新错误。`add_messages` 除了追加，还会按消息 ID 替换已有消息，并支持用 `RemoveMessage` 删除，所以裁剪历史也是靠它。checkpointer 正是在每个超步边界存快照。

### 条件边、Command 与 Send
- 条件边：路由逻辑和节点分开，图结构静态可见，可以导出 Mermaid 图做评审。
- `Command(update=..., goto=...)`：节点在返回更新的同时决定去哪，多 Agent 交接时常用；返回类型要标注可能的目标节点，图才能画出来。
- `Send(node, payload)`：在条件边里动态扇出，比如按模块数量生成 N 个并行任务，结果靠 reducer 汇总，即 map-reduce。

`recursion_limit` 限制超步数，超过会抛错，它是安全网，不是正常的结束条件。预制的 ReAct Agent（LangChain 的 `create_agent`，早期是 `langgraph.prebuilt` 里的 `create_react_agent`，以文档为准）本质就是“模型节点 + 工具节点 + 按有没有 tool_calls 路由的条件边”这张小图。

### 面试怎么说
“LangGraph 就是带共享状态的显式状态机：State 定义数据，节点做事并返回部分更新，边和条件边决定流转，reducer 决定并发写怎么合并。它和直接写循环的区别在于状态可持久化、可中断恢复、可视化。”然后用自己做过的状态机举例。""",
            followups=[
                dict(q="两个并行节点写同一个字段会怎样？", a="没有 reducer 时，同一超步内多次写同一个键会报并发更新错误；加了 reducer（比如 operator.add 拼接列表）就按 reducer 合并。设计 State 时要先想清楚哪些字段会被并行写。"),
                dict(q="条件边和在节点里返回 Command 怎么选？", a="路由只依赖状态、逻辑简单时用条件边，图结构清晰；需要在同一步里既更新状态又决定去向，比如多 Agent 交接时带上交接说明，用 Command 更顺手。两者都能表达循环。"),
                dict(q="LangGraph 怎么防止 Agent 死循环？", a="一是 recursion_limit 限制超步数，超过抛错；二是在 State 里记次数、在路由函数里写业务硬上限；三是检测重复的工具调用。撞上限要作为失败结果上报，而不是静默结束。"),
            ],
            pitfalls=[
                "节点返回整份 State 或原地修改 state，覆盖了别的字段或更新没生效。",
                "消息字段忘了加 add_messages，每轮历史被覆盖成只剩最新一条。",
                "把 recursion_limit 当正常终止条件，路由里没有业务上的结束判断。",
            ],
            hook="用“状态机 + 硬门禁”约束过 Agent 的话，这正是 LangGraph 的核心用法：模型只在节点内部做决策，状态流转由条件边里的确定性代码把关。面试时直接用 State、节点、条件边、reducer 复述你的设计，再强调门禁不交给模型判断。",
            mnemonic="State 装数据，节点改字段，边管去向，reducer 管合并。",
        ),
        dict(
            id="agentfw-tools",
            q="给 Agent 设计工具，参数、返回值和错误怎么定？",
            alt=["工具描述怎么写，模型才会用对？", "删除、发布这类危险工具怎么防误调用？"],
            level=1,
            short="工具是给模型用的 API，要按“模型能否用对”来设计：名字和描述讲清用途、何时用、何时不用；参数少而明确，用枚举、必填和格式约束；返回只给决策需要的字段，带上后续调用要用的 ID，大结果分页或截断并提示；错误返回可行动的信息并区分能否重试；写操作要幂等，删除、发布、付款这类危险操作走确认或人工审批。",
            points=[
                "名称和描述讲清用途、适用与不适用场景，必要时给示例",
                "参数用 schema 约束类型、必填、枚举和格式，少用自由文本",
                "返回精简高信号，带后续要用的 ID，大结果分页截断并提示",
                "错误可行动：说明原因与下一步，区分可重试与不可重试",
                "写操作幂等；危险操作需确认、预演或人工审批，权限最小化",
                "控制工具数量和职能重叠，宁可合并成少数任务级工具",
            ],
            explain="""### 工具不是把内部接口原样暴露
反例：给模型一个 `query_db(sql: str)`，再给一个 `list_all_cases()` 一次返回几千行。模型会写错 SQL，返回体还会挤爆上下文。更好的拆法是按任务设计：`search_cases(keyword, module, status, limit=20)` 返回摘要和 case_id，`get_case(case_id)` 再取详情。模型像一个新同事，只看名字、描述和参数说明来决定怎么用，所以这些文字本身就是“接口文档”。

### 一个写法示例
```python
from typing import Literal
from pydantic import BaseModel, Field

class RerunArgs(BaseModel):
    case_id: str = Field(description="用例 ID，形如 TC-1024；不知道时先用 search_cases 查")
    env: Literal["test", "staging"] = Field(description="执行环境，不支持生产环境")
    reason: str = Field(description="重跑原因，会写入审计日志")

def rerun_case(args: RerunArgs) -> dict:
    case = repo.get(args.case_id)
    if case is None:
        return {"ok": False, "error": "NOT_FOUND", "retryable": False,
                "hint": f"没有 {args.case_id}，请先用 search_cases 按关键字查 ID"}
    running = runner.find_active(args.case_id, args.env)
    if running:                                  # 模型重复调用时返回已有任务
        return {"ok": True, "job_id": running.id, "status": running.status,
                "note": "已有同一用例的任务在执行，不再重复提交"}
    job = runner.submit(case, args.env, reason=args.reason)
    return {"ok": True, "job_id": job.id, "status": "queued",
            "next": "用 get_job(job_id) 查询结果"}
```
环境参数用枚举把生产环境排除在 schema 之外，比在提示词里写“不要动生产”可靠得多。

### 错误语义：哪些给模型，哪些给程序
- 参数校验失败：把错误和正确格式返回给模型，让它改参数重试，很多框架会自动这样做。
- 业务错误（不存在、冲突、状态不允许）：结构化返回，附下一步建议。
- 瞬时错误（超时、限流）：先在工具内部或运行时退避重试，用尽再告诉模型，并标明可稍后再试。
- 致命错误（鉴权失败、违反策略）：终止循环、上报编排层，不让模型反复尝试。

MCP 的工具结果里也有 `isError` 标记，用来区分“工具执行失败”和“协议层出错”，思路一致。

### 返回体量与危险操作
大结果用分页游标或截断，并在结果里写明“共 N 条，已返回前 20 条，用 offset 继续”；可以提供 `detail` 参数让模型选择精简或详细；大文件落盘只回传路径。按风险把工具分三档：只读、可逆写、不可逆写。不可逆的要有确认（人工审批或 dry_run 先出计划）、环境白名单、最小权限凭证和审计日志。

### 面试怎么说
按“描述、参数、返回、错误、安全”五层答，每层给一句反例，再拿重跑用例这个工具串起来。最后补一句：工具描述的改动要用评测集回归，看选对率有没有变。""",
            followups=[
                dict(q="工具太多，模型老选错怎么办？", a="先合并职能重叠的工具、统一命名前缀，把描述里的适用边界写清；再按任务阶段只暴露相关子集，或拆给子 Agent。用评测集统计选错工具的比例，改描述后回归对比。"),
                dict(q="工具参数校验失败，要直接报错给用户吗？", a="一般不。把校验错误和正确格式说明作为工具结果返回给模型，让它自行修正参数重试；同时限制同一错误的重试次数，超过再上报，避免死循环。"),
                dict(q="幂等为什么不能只靠让模型别重复调用？", a="模型可能因为没看到结果、上下文被压缩或恢复重放而再调一次。幂等要由程序保证：用业务主键或运行时派生的幂等键去重，工具发现已有任务就返回已有结果，而不是再提交一次。"),
            ],
            pitfalls=[
                "把内部接口或原始 SQL 能力直接暴露给模型，参数自由度太高。",
                "工具返回整段原始 JSON 或几千条记录，把上下文挤爆。",
                "报错只返回 500 或空字符串，模型不知道该改参数还是换工具。",
                "危险工具没有确认和环境白名单，只靠提示词写“请谨慎”。",
            ],
            hook="设计过一批 skill 的话，可以直接按这张卡的维度复盘：描述怎么写、参数怎么收窄、错误怎么分类、哪些加了硬门禁确认。测开再补一句：每个工具都有“选对率、参数正确率、出错后能否自愈”的评测用例，改描述就跑回归。",
            mnemonic="说清用途、收窄参数、精简返回、错误可行动、危险要确认。",
        ),
        dict(
            id="agentfw-mcp",
            q="MCP 是什么？和 Function Calling、A2A 有什么区别？",
            alt=["MCP 的 tools、resources、prompts 分别是什么？", "什么时候用 MCP，什么时候直接写函数工具？"],
            level=1,
            short="MCP（Model Context Protocol）是 Anthropic 发起的开放协议，统一 AI 应用接入外部工具和数据：宿主应用里的 client 与 server 一对一连接，基于 JSON-RPC，server 暴露 tools、resources、prompts，传输用本地 stdio 或远程 Streamable HTTP。Function Calling 是模型输出调用意图的能力，MCP 解决工具如何被发现和复用。A2A 则是 Agent 之间委派任务的协议。",
            points=[
                "角色：host 应用内有多个 client，每个 client 连一个 server",
                "server 原语：tools 给模型调用，resources 提供数据，prompts 是模板",
                "基于 JSON-RPC 2.0：初始化与能力协商，再 tools/list、tools/call",
                "传输：本地 stdio，远程 Streamable HTTP，远程鉴权基于 OAuth",
                "Function Calling 是模型能力，MCP 是工具接入协议，两者配合",
                "A2A 管 Agent 间委派：Agent Card、任务生命周期、消息与产物",
            ],
            explain="""### 先分清三层
1. Function Calling / tool use：模型 API 的能力。给模型一组工具 schema，它输出“调哪个、参数是什么”，不关心工具在哪实现。
2. MCP：应用怎样用标准方式发现并调用外部进程提供的工具和数据。没有它，M 个 AI 应用接 N 个系统要写 M×N 套适配；有了它，各写一次 client 或 server 即可。
3. A2A：Agent 与 Agent 之间。对面是一个有自己模型、工具和判断的 Agent，你交给它的是任务，不是函数调用。

### MCP 的结构和一次调用
```text
Host（桌面客户端 / IDE / 你的 Agent 应用）
 ├─ MCP Client A ──stdio──────────── Server：本地文件与仓库
 └─ MCP Client B ──Streamable HTTP── Server：缺陷管理系统（远程，OAuth）
```
流程：client 发 `initialize`，双方协商协议版本和能力；client 调 `tools/list` 拿到工具名、描述和输入 schema，交给模型；模型决定调用后，host 让对应 client 发 `tools/call`；server 返回内容（文本、图片、资源引用，较新规范还支持结构化内容），工具自身失败用 `isError` 标出。工具列表变化时 server 可以发通知。

三类 server 原语按“谁来控制”区分：tools 由模型决定调用；resources 用 URI 标识，由应用或用户决定是否放进上下文；prompts 是可复用的提示模板，通常由用户主动选用，类似斜杠命令。client 侧也有能力，比如 sampling（server 借用宿主的模型生成内容）、roots（告诉 server 可访问的目录边界），较新规范还有 elicitation（server 向用户追问信息）。

用官方 Python SDK 写一个最小 server（以 SDK 文档为准）：
```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("case-tools")

@mcp.tool()
def get_case(case_id: str) -> str:
    '''按 ID 查询测试用例详情'''
    return repo.get(case_id).to_text()

if __name__ == "__main__":
    mcp.run()        # 默认走 stdio
```

### 什么时候用 MCP，什么时候直接写函数
直接写函数工具：只有你自己的 Agent 用，和 Agent 同进程，对延迟敏感，或需要读写编排状态，测试也最简单。用 MCP：同一能力要给多个宿主复用（比如 Claude Code、IDE 和自研 Agent 都要用），由另一个团队维护，跨语言，或想直接接现成生态。代价是多一个进程或网络跳、版本管理，以及安全面：第三方 server 的工具描述和返回内容都可能藏提示注入，权限可能过大。

### A2A 的定位
A2A 由 Google 在 2025 年发起，后交由 Linux 基金会托管。每个 Agent 发布一张 Agent Card，说明名称、能力、端点和认证方式；调用方发消息后形成一个 Task，有提交、处理中、需要补充输入、完成、失败、取消等状态；结果以 Artifact 返回，长任务可以流式推进度或推送通知。对面内部用什么模型、什么工具是不透明的。一句话：MCP 连接“Agent 与工具、数据”，A2A 连接“Agent 与 Agent”，一个远程 Agent 内部完全可以再用 MCP。

### 面试怎么说
先说三层区分，再画 host、client、server，讲三个原语和两种传输，最后给出“何时直接写函数、何时上 MCP”的判断和安全风险。""",
            followups=[
                dict(q="MCP 的 tool 和 resource 有什么区别？", a="tool 由模型决定调用，可以带参数、可能有副作用；resource 是用 URI 标识的上下文数据，通常由应用或用户选择是否放进上下文。需要模型按参数主动去查的数据，往往还是做成 tool 更合适。"),
                dict(q="接入第三方 MCP server 有哪些安全风险？", a="工具描述和返回内容都可能藏提示注入；server 可能权限过大或版本被替换；远程 server 还涉及令牌泄露和越权。做法是只接可信来源、锁定版本、最小权限、敏感调用人工确认，把返回内容当不可信输入处理。"),
                dict(q="A2A 和把另一个 Agent 包成 MCP 工具有什么不同？", a="包成工具是函数语义，调用方要给定参数、等结果；A2A 面向长任务，有任务状态、中途要求补充输入、流式进度和产物，对方实现不透明。短小确定的能力包成工具即可，长时、需要对方自主决策的协作更适合 A2A。"),
            ],
            pitfalls=[
                "把 MCP 说成替代 Function Calling，实际它依赖模型的工具调用能力。",
                "以为 MCP 只能走远程 HTTP，忽略本地 stdio 是最常见的接法之一。",
                "把 MCP 和 A2A 说成竞争关系，二者一个连工具、一个连 Agent。",
            ],
            hook="项目里用过 A2A 做 Agent 间协作的话，面试时可以对比讲：哪些能力做成 MCP 工具（确定、短、可复用），哪些做成 A2A 远程 Agent（长时、需要自主决策）。测开角度再补协议契约测试：tools/list 的 schema 回归、isError 语义、超时与断连恢复。",
            mnemonic="Function Calling 是嘴，MCP 是插座，A2A 是同事之间派活。",
        ),
        dict(
            id="agentfw-hitl",
            q="LangGraph 怎么做持久化、断点恢复和人工审批？",
            alt=["Checkpointer 和 thread_id 是什么？", "interrupt 恢复时节点从哪里继续执行？"],
            level=2,
            short="编译图时传入 checkpointer，LangGraph 在每个超步结束时把 State 快照存下来，按 config 里的 thread_id 归档，于是可以多轮对话、崩溃后从最近检查点继续、查看历史甚至回到某个检查点重跑。人工审批用 interrupt：节点里调用它暂停并把待审信息抛给调用方，人处理后用 Command(resume=...) 恢复；恢复时该节点从头重新执行，所以中断前的副作用必须幂等。",
            points=[
                "compile(checkpointer=...) 后按超步保存状态快照",
                "thread_id 标识一段会话或一次任务，状态按它隔离和恢复",
                "get_state、get_state_history 查看，update_state 人工改状态",
                "interrupt() 暂停并抛出待审数据，Command(resume=...) 恢复",
                "恢复时被中断的节点从头重跑，中断前的副作用要幂等或拆出去",
                "生产用数据库实现的 checkpointer，内存版只适合开发测试",
            ],
            explain="""### 一次审批的完整时序
场景：Agent 整理出“批量关闭重复缺陷”的计划，执行前要人确认。

```python
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import interrupt, Command

def approve(state):
    decision = interrupt({                 # 第一次执行到这里就暂停
        "action": "close_bugs",
        "ids": state["bug_ids"],
        "reason": state["reason"],
    })
    # 恢复时节点从头再跑一遍，这次 interrupt() 直接返回人给的值
    if decision["ok"]:
        return {"approved": True}
    return {"approved": False, "feedback": decision.get("comment", "")}

def execute(state):                        # 真正的副作用放在审批之后的独立节点
    if state["approved"]:
        tracker.close(state["bug_ids"], idem_key=state["run_id"])
    return {}

graph = builder.compile(checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "triage-42"}}
out = graph.invoke({"bug_ids": [101, 102], "reason": "重复提单", "run_id": "r-42"}, cfg)
# 返回里带着中断信息（字段以所用版本文档为准），前端据此展示审批卡片
graph.invoke(Command(resume={"ok": True}), cfg)   # 必须是同一个 thread_id
```

### 为什么“节点从头重跑”是最大的坑
恢复不是从 `interrupt()` 那一行接着往下走，而是重新执行整个节点，只是这一次 `interrupt()` 不再暂停，而是返回 resume 的值。所以如果在 interrupt 之前发了通知、写了库、调了一次大模型，恢复后都会再来一遍。做法：把副作用放到审批节点之后的独立节点；实在要放前面就保证幂等。一个节点里有多个 interrupt 时按出现顺序匹配恢复值，不要用条件让它们的顺序时有时无。

### Checkpointer 还能做什么
- 多轮对话：同一 thread_id 再次 invoke，State 里的消息历史接着用。
- 容错：节点执行中进程崩溃，用同一 thread_id、输入传 None 再次调用，从最近检查点继续；同一超步里已成功节点的写入会被保留，不必重跑。
- 时间旅行：`get_state_history` 列出历史检查点，选一个 checkpoint_id 从那里重新执行（形成分叉），或先 `update_state` 修正状态再继续，适合调试和复现。
- 静态断点：编译时设 `interrupt_before` / `interrupt_after` 在某节点前后停，偏调试用；业务审批用节点内的 `interrupt()`，能按条件触发并携带数据。

生产环境用 SQLite、Postgres 等持久化实现（以独立包提供，以文档为准）。快照里是完整 State，要关注体积、敏感信息和保留期限。新版 LangChain 也提供了在工具调用前插入人工审批的中间件，名称和参数以文档为准。

### 面试怎么说
“checkpointer 按 thread 存每个超步的快照，支撑多轮、恢复和回溯；interrupt 加 Command(resume) 实现审批，注意恢复时节点会重跑，所以副作用放在审批之后并做幂等。”再补审批的三种结果：通过、拒绝带意见回到模型、修改参数后继续。""",
            followups=[
                dict(q="thread_id 应该怎么设计？", a="一个 thread 对应一段需要连续状态的会话或一次长任务，比如“用户加会话 ID”或“任务 ID”。不要让多个并发请求同时写同一个 thread；跨会话要共享的信息放长期记忆 Store，而不是塞进同一个 thread。"),
                dict(q="进程在工具执行到一半时崩溃，恢复后会怎样？", a="从最近的检查点恢复，没完成的节点会重新执行，工具可能被调用两次。checkpointer 只保证图的状态可恢复，不保证外部世界只做一次，外部副作用要靠幂等键或执行前先查状态来防重复。"),
                dict(q="审批迟迟没人处理怎么办？", a="状态已持久化在检查点里，图不占用进程资源，可以等很久。业务上要有超时策略：到期自动拒绝或升级给其他审批人，由外部调度用同一 thread_id 发送恢复命令，并记录审计日志。"),
            ],
            pitfalls=[
                "以为恢复时从 interrupt 那行接着执行，在中断前做了发通知、写库等副作用。",
                "恢复时换了 thread_id 或没挂 checkpointer，找不到暂停时的状态。",
                "线上用内存版 checkpointer，进程一重启，审批中的任务全部丢失。",
            ],
            hook="测开视角：这张卡的测试点非常具体，在每个节点前后注入进程退出，验证恢复后状态一致、外部副作用不重复；审批通过、拒绝、修改参数、超时无人处理四条路径都要有用例。做过的硬门禁可以讲成“关键节点前的 interrupt 加人工或规则审批”。",
            mnemonic="按 thread 存快照，interrupt 停，resume 回，节点重跑要幂等。",
        ),
        dict(
            id="agentfw-patterns",
            q="固定工作流和自主 Agent 怎么选？常见的规划模式有哪些？",
            alt=["ReAct 和 Plan-and-Execute 有什么区别？", "Reflection（反思）模式怎么做？"],
            level=2,
            short="步骤能预先写清的任务用工作流：代码决定流程，模型只负责其中的生成或判断，更稳、更省、好测；步骤取决于中间结果、无法预先枚举时才交给自主 Agent。常见模式有提示链、路由、并行、编排者-工作者、生成-评估循环。规划上，ReAct 边想边做，灵活但容易绕；先规划后执行先产出计划再逐步执行，偏差大时重新规划；反思模式由评审给反馈再改。",
            points=[
                "能画成流程图的用工作流，路径依赖中间结果的才用自主 Agent",
                "工作流模式：提示链、路由、并行、编排者-工作者、生成-评估",
                "ReAct 每步依据观察决定下一步，灵活但步数和成本难控",
                "先规划后执行：计划可审查、可并行，偏离时要重新规划",
                "反思与评估循环要有外部信号和轮数上限，不能无限自改",
            ],
            explain="""### 先回答“需不需要 Agent”
Anthropic 在公开文章里把两者分开：工作流是模型和工具按预先写好的代码路径编排；Agent 是模型动态决定自己的流程和工具使用。对比两个任务：“每日构建失败后拉日志、分类、通知负责人”步骤固定，用工作流；“排查一个偶现失败”下一步查什么取决于上一步看到什么，才需要 Agent。

| 模式 | 结构 | 测试场景例子 |
|---|---|---|
| 提示链 | A 的输出经校验后给 B | 先从需求抽取测试点，再按测试点生成用例 |
| 路由 | 先分类再分发 | 失败按“环境问题 / 用例问题 / 产品缺陷”走不同处理链 |
| 并行 | 分片同时做，或多次投票 | 各模块并行生成用例；三个评审独立判断后投票 |
| 编排者-工作者 | 主模型动态拆子任务 | 按改动文件拆出影响分析子任务分给工作者 |
| 生成-评估 | 生成、评审、按意见改 | 用例生成后由 judge 按标准打回重写 |

### 三种规划方式
ReAct：想一步做一步，适应性强；缺点是短视、模型调用次数多、容易兜圈子。

先规划后执行（Plan-and-Execute）：规划器先出完整步骤，执行器逐步完成（执行器可以是更便宜的模型、一个 ReAct 子 Agent，甚至普通代码），每步后检查是否需要重新规划。好处是计划可以先给人审、无依赖的步骤能并行、大模型调用更少；风险是计划会过时。ReWOO、LLMCompiler 等变体进一步把计划写成带变量占位或依赖关系的图，以减少调用和并行执行。

```python
def planner(state):
    plan = llm_plan(state["goal"])   # 如 ["复现失败", "对比近期变更", "定位模块", "给结论"]
    return {"plan": plan, "step": 0}

def executor(state):
    task = state["plan"][state["step"]]
    result = react_agent.invoke({"messages": [("user", task)]})   # 单步内部仍可以是 ReAct
    return {"results": [result], "step": state["step"] + 1}       # results 配追加 reducer

def after_step(state) -> str:
    if off_track(state["results"][-1]) and state["replans"] < 2:
        return "replan"
    return "finish" if state["step"] >= len(state["plan"]) else "execute"
```

反思（Reflection）：生成后由同一模型或另一个模型按标准挑错，再改。Reflexion 一类方法还把反思结论写入记忆供下一次尝试使用。关键是评审要有抓手：测试是否通过、schema 是否合法、规则检查结果，比让模型自评“好不好”可靠得多。

### 选择的判断标准
需要可预测、可审计、成本可控的，偏工作流；决策点数量事先不知道的，偏 Agent。从最简单的开始：单次调用加检索能解决就不搭流程，流程能解决就不上 Agent。生产里最常见的是混合体：工作流骨架，中间少数节点是自主 Agent，节点之间用确定性门禁连接。

### 面试怎么说
先给判断标准，再列五种工作流模式各一个例子，最后对比 ReAct 和先规划后执行的取舍，并说明自己的项目落在哪种形态。""",
            followups=[
                dict(q="先规划后执行的计划错了怎么办？", a="每步执行后对照目标检查结果，偏离时进入重新规划节点，带上已完成步骤和失败原因，并给重新规划次数设上限。关键计划也可以执行前让人审一遍，把错误挡在执行之前。"),
                dict(q="生成-评估循环怎么避免越改越差？", a="评估尽量基于外部可验证信号，如测试通过、schema 校验、规则检查；LLM 评审要指出具体问题而不是给笼统分数。保留每一版结果并选最好的那版，而不是默认最后一版，同时设轮数上限。"),
            ],
            pitfalls=[
                "什么都上自主 Agent，本可以写死的流程交给模型决定，结果不稳又贵。",
                "反思循环只让模型自评“好不好”，没有外部信号，也没有轮数上限。",
            ],
            hook="测开视角：工作流的每个分支都能写确定性用例，自主 Agent 只能靠评测集做统计验收，所以“能工作流就不 Agent”本身就是质量策略。用状态机约束 Agent，就是把它收敛成“工作流骨架 + 少数自主节点”，这正是面试官想听的取舍。",
        ),
        dict(
            id="agentfw-multi",
            q="多 Agent 有哪些编排方式？什么时候才值得拆多个 Agent？",
            alt=["supervisor 模式和 handoff 模式有什么区别？", "多个 Agent 之间怎么传上下文？"],
            level=2,
            short="常见有三种：supervisor（主管把子任务派给专职 Agent，结果回到主管汇总决策）、层级（主管下面再挂小组主管）、handoff（当前 Agent 把控制权交给另一个 Agent，由它直接继续）。另有固定顺序的流水线和群聊式协作。值得拆的信号：工具太多一个 Agent 选不准、子任务可并行、需要隔离上下文或权限；代价是 token 成倍增加、调试变难、交接时丢上下文。",
            points=[
                "supervisor：主管分派并汇总，子 Agent 常被包装成工具",
                "handoff：控制权转移，接手的 Agent 直接继续处理",
                "层级：主管下挂小组主管，适合按领域切分的大任务",
                "收益：提示与工具更聚焦、可并行、上下文和权限隔离",
                "代价：token 与延迟增加、交接丢信息、错误级联、难调试",
                "先把单 Agent 做到极限，再按评测证据决定是否拆分",
            ],
            explain="""### 先把结构画出来
```text
Supervisor：
  主管 ──派活──> 检索 / 执行 / 审查 ──结果──> 主管（汇总并决定下一步）

Handoff：
  分诊 Agent ──交给──> 缺陷分析 Agent（接手者直接产出结果，也可以再交回）
             └─交给──> 环境排查 Agent
```
框架里的对应：LangGraph 用节点加 `Command` 或条件边实现主管路由，也有现成的 supervisor、swarm 扩展库；OpenAI Agents SDK 有 handoffs 和把 Agent 当工具调用的方式；CrewAI 有带管理者的层级流程；AutoGen 有群聊和按发言选择器调度。具体 API 以各自文档为准。

### supervisor 的两种实现
一是“Agent 即工具”：子 Agent 包成一个工具，主管传入任务说明，拿回结论。子 Agent 在自己独立的上下文里干活，探索过程不污染主管的上下文，Claude Code 的子 Agent 就是这种形态。二是图节点：主管节点决定下一个去哪，工作者写回共享 State 后回到主管。

```python
from typing import Literal
from langgraph.types import Command

def supervisor(state) -> Command[Literal["researcher", "tester", "__end__"]]:
    d = router_llm.invoke(state["messages"])          # 结构化输出：next 与 instruction
    if d.next == "FINISH":
        return Command(goto="__end__")
    return Command(goto=d.next, update={"task": d.instruction})

def tester(state) -> Command[Literal["supervisor"]]:
    out = tester_agent.invoke({"messages": [("user", state["task"])]})   # 独立上下文
    return Command(goto="supervisor",
                   update={"messages": [("assistant", "测试子任务结论：" + summarize(out))]})
```

### 上下文怎么传，是最容易出问题的地方
传全量历史：信息完整，但子 Agent 被无关内容干扰，token 也贵。只传一句任务：简洁，但子 Agent 不知道整体约束，可能做出和其他 Agent 矛盾的决定；有团队公开撰文提醒，多 Agent 系统最大的问题正是这种上下文割裂。比较稳的做法是交接时带上目标、约束、验收标准和相关产物，子 Agent 回传结构化结果和证据，主管校验后再采用。并行的子 Agent 最好做只读的调研类工作；会写同一资源的任务要串行，或划清范围并在汇总时检测冲突。

### 什么时候值得拆
值得：工具和规则多到一个提示词装不下、选择准确率明显下降；任务天然可以广度并行（多方向调研、多模块分析）；需要不同权限（只读分析与有写权限的执行分开）；探索过程很长，需要隔离上下文。不值得：步骤紧密耦合、每一步都依赖前一步的细节判断，比如实现同一个功能的连续修改。多 Agent 的 token 消耗通常是单 Agent 的数倍，要用评测证明成功率的提升值得这笔成本。

### 面试怎么说
先说三种结构和各自的控制权在哪；再讲上下文传递的取舍；最后给出“先单 Agent，按证据拆分”的原则，并说明每个子 Agent 都要能单独评测。""",
            followups=[
                dict(q="子 Agent 结果不可靠，主管怎么把关？", a="要求子 Agent 返回结构化结果和证据（来源、执行日志、测试结果），由主管或独立校验节点按验收标准检查，不通过就带着具体问题打回；关键结论可以用确定性规则或另一个模型交叉验证。"),
                dict(q="handoff 交接时要带什么？", a="至少带上用户目标、已确认的约束和关键事实、已经做过的动作，以及交接原因；接手方的系统提示和工具集要与其职责匹配，历史消息是否全量带过去要按需裁剪，避免把无关内容一并塞给对方。"),
                dict(q="多 Agent 出了错，怎么定位是哪一环的问题？", a="trace 里要能看到每一跳：主管为什么选这个子 Agent、给了什么任务说明、子 Agent 的轨迹和返回。评测上分层：路由准确率单测主管，子 Agent 各有回归集，再做端到端，出问题能落到具体一跳。"),
            ],
            pitfalls=[
                "为了显得高级，把一条顺序流程拆成多个 Agent，只多了交接和成本。",
                "子 Agent 只拿到一句任务描述，缺约束，各自做出互相矛盾的决定。",
                "没有单独评测每个子 Agent，出错时分不清是路由错还是执行错。",
            ],
            hook="用 A2A 做过 Agent 间协作的话，可以讲成跨进程的 supervisor 或委派模式；测开角度重点讲评测分层：路由准确率单测主管，子 Agent 各有回归集，端到端再看最终结果，出了问题能定位到是哪一跳。",
        ),
        dict(
            id="agentfw-memory",
            q="Agent 的短期记忆和长期记忆分别怎么做？",
            alt=["对话太长超出上下文怎么办？", "LangGraph 的 Store 和 Checkpointer 有什么区别？"],
            level=2,
            short="短期记忆是一次会话（thread）内的上下文：消息历史和任务状态，LangGraph 里放在 State、由 checkpointer 按 thread_id 持久化，变长后靠裁剪、摘要或清理旧工具结果控制。长期记忆跨会话保存用户偏好、事实和经验，LangGraph 用 Store 按命名空间存取，可配语义检索。难点在写入策略：记什么、何时写、怎么更新和过期，读时按需检索而不是全塞进提示词。",
            points=[
                "短期：thread 内的消息与状态，由 checkpointer 持久化",
                "控长度：按 token 裁剪、滚动摘要、清理旧的工具结果",
                "长期：跨 thread 的 Store，按命名空间隔离用户或组织",
                "记忆类型：语义（事实）、情景（经历）、程序性（做法与规则）",
                "写入：对话中即时写，或会话结束后后台提炼，要能更新删除",
                "读取：按需检索后注入，注意过期、冲突、隐私与投毒",
            ],
            explain="""### 先分三层，别把“记忆”等同于“存聊天记录”
| 层 | 范围 | 例子 |
|---|---|---|
| 上下文窗口 | 这一次模型调用看到的内容 | 本轮发给模型的消息 |
| 短期记忆 | 一个 thread 内，持久化可恢复 | 这次会话里用户说“只看登录模块” |
| 长期记忆 | 跨 thread、跨会话 | 用户的团队“接口用例统一用 pytest，环境叫 staging-2” |

短期记忆的问题是“越来越长”，长期记忆的问题是“记什么、怎么取”。

### 短期记忆：放在 State 里，控制长度
```python
from langchain_core.messages import trim_messages

def call_model(state):
    window = trim_messages(
        state["messages"],
        max_tokens=8000,
        strategy="last",          # 保留最近的
        token_counter=llm,        # 用模型的计数方式
        include_system=True,      # 系统提示始终保留
        start_on="human",         # 截断后从用户消息开始，避免留下孤立的工具结果
    )
    return {"messages": [llm.invoke(window)]}
```
裁剪只影响发给模型的内容，State 里仍有完整历史；要真正删除可以返回 `RemoveMessage`。摘要做法：超过阈值时把较早的消息总结成一段摘要存入 State，删掉原消息，保留最近几轮原文。无论裁剪还是摘要，都不能把一个工具调用和它的结果拆开，否则很多模型接口会直接报错。新版 LangChain 也提供了自动摘要类的中间件，以文档为准。

### 长期记忆：Store 和写入策略
```python
def remember(state, config, *, store):           # 注入方式随版本变化，以文档为准
    ns = ("memories", config["configurable"]["user_id"])
    store.put(ns, "test_style", {"text": "接口用例用 pytest，环境 staging-2"})
    hits = store.search(ns, query="用例框架", limit=3)   # 配了向量索引才支持语义检索
```
常用分类：语义记忆存事实和画像；情景记忆存过去成功的处理过程，可以当少样本示例；程序性记忆是做事的规则，比如根据反馈改写系统提示。写入时机有两种：对话中由 Agent 调一个“保存记忆”工具，及时但增加延迟和出错面；会话结束后后台任务提炼，不打扰主流程但有延迟。社区也有专门的记忆库（如 LangMem、Mem0、Letta），思路类似。

Claude Code 是很好的例子：项目里的 CLAUDE.md 在会话开始时加载，相当于程序性和语义记忆；上下文快满时自动压缩，相当于短期记忆摘要。

### 风险
旧记忆和新事实冲突要有更新规则；记忆要带来源和时间，用户能查看和删除；不同用户、租户的命名空间必须隔离；来自网页、文件等不可信内容的信息写入长期记忆前要审核，否则一次提示注入可能被“永久记住”。

### 面试怎么说
“短期靠 State 加 checkpointer，长度靠裁剪和摘要；长期靠跨 thread 的 Store，重点是写入策略和检索。”然后补风险和评测方法。""",
            followups=[
                dict(q="Checkpointer 和 Store 有什么区别？", a="Checkpointer 保存某个 thread 的完整状态快照，用于多轮对话、断点恢复和回溯，生命周期跟着 thread；Store 是跨 thread 的键值存储，可带语义检索，用于用户偏好、长期事实等需要在不同会话间共享的信息。"),
                dict(q="摘要压缩会丢信息，怎么减少损失？", a="摘要模板里明确要保留目标、约束、已做的决定、未完成事项和关键 ID；最近几轮保留原文不压缩；重要事实另外写进结构化状态或长期记忆，不只存在摘要的自然语言里。再用评测对比压缩前后的任务成功率。"),
                dict(q="长期记忆写错了怎么办？", a="每条记忆带来源和时间，允许用户查看、更正、删除；新信息和旧记忆冲突时，以更新、来源更可信的为准并记录变更；对可能来自不可信内容的写入做审核，防止被注入。"),
            ],
            pitfalls=[
                "把所有历史都塞进上下文，又贵又让模型被旧信息干扰。",
                "裁剪时把工具调用和对应的工具结果拆开，导致接口报错。",
                "长期记忆不分用户命名空间，或者没有删除和过期机制。",
            ],
            hook="测开视角：记忆功能要测“该记住的记住了、不该记的没记、过期的不再用、不同用户不串”。可以造多轮评测集，在第 N 轮写入偏好、第 M 轮检验是否生效，并用 LLM-as-Judge 对比压缩前后的任务成功率做回归门禁。",
        ),
        dict(
            id="agentfw-landscape",
            q="LlamaIndex、CrewAI、AutoGen 和厂商 Agent SDK 各是什么定位？",
            alt=["OpenAI Agents SDK 和 LangGraph 有什么区别？", "Claude Agent SDK 能做什么？"],
            level=2,
            short="LangGraph 是底层编排运行时，强在显式状态、持久化和可控流程。LlamaIndex 起家于数据接入与检索，Agent 和事件驱动 Workflow 围绕知识类应用。CrewAI 用角色、任务、团队的比喻快速搭协作。AutoGen 以多 Agent 对话为核心。OpenAI Agents SDK 用 Agent、handoff、guardrail、Runner 几个原语；Claude Agent SDK 把 Claude Code 的循环、内置工具和权限开放给开发者。",
            points=[
                "LangGraph：低层图运行时，显式 State、持久化、人机协同",
                "LlamaIndex：数据连接、索引、查询引擎，加事件驱动 Workflow",
                "CrewAI：Agent 角色加 Task 加 Crew，顺序或层级流程，另有 Flows",
                "AutoGen：多 Agent 对话与群聊，新版重构为事件驱动架构",
                "OpenAI Agents SDK：Agent、handoff、guardrail、Runner、内置 tracing",
                "Claude Agent SDK：内置工具、权限、hooks、子 Agent、上下文压缩",
            ],
            explain="""### 一张对比表
| 框架 | 核心抽象 | 擅长 | 要注意 |
|---|---|---|---|
| LangGraph | StateGraph、节点、边、checkpointer | 复杂、长时、需要审批的流程 | 代码量多，State 要自己设计 |
| LlamaIndex | Document/Node、Index、Retriever、QueryEngine、Workflow | 知识库问答、文档处理 | 重心在数据，复杂编排不是起家点 |
| CrewAI | Agent（role、goal、backstory）、Task、Crew、Process、Flow | 快速搭角色分工的原型 | 自由协作可控性弱，需用 Flow 收紧 |
| AutoGen | 会话式 Agent、群聊；新版分 Core 与 AgentChat | 多 Agent 对话、研究原型 | 版本跨度大，微软已推出整合 AutoGen 与 Semantic Kernel 的新框架，新项目先确认官方方向 |
| OpenAI Agents SDK | Agent、Runner、handoffs、guardrails、sessions | 轻量多 Agent、分诊转接 | 复杂流程控制和审批要自己补 |
| Claude Agent SDK | query 与 client、内置工具、权限模式、hooks、子 Agent、MCP | 读写文件、跑命令的自主任务 | 运行环境需要沙箱与权限控制 |

CrewAI 的风格一眼就能认出来：`Agent(role="测试评审", goal="找出用例遗漏", backstory="资深测试")`，`Task(description=..., expected_output=..., agent=...)`，`Crew(agents=[...], tasks=[...], process=Process.sequential).kickoff()`。LlamaIndex 的 Workflow 是事件驱动的：每个 `@step` 方法接收一种事件、产出下一种事件，从 StartEvent 到 StopEvent。

### 厂商 SDK 的手感
OpenAI Agents SDK（以官方文档为准）：
```python
from agents import Agent, Runner, function_tool

@function_tool
def get_case(case_id: str) -> str:
    '''按 ID 查询用例详情'''
    ...

bug_agent = Agent(name="缺陷分析", instructions="分析失败原因", tools=[get_case])
env_agent = Agent(name="环境排查", instructions="排查环境与配置问题")
triage = Agent(name="分诊", instructions="判断问题类型并交给对应专家",
               handoffs=[bug_agent, env_agent])
result = Runner.run_sync(triage, "TC-1024 在 staging 偶现超时")
print(result.final_output)
```
Claude Agent SDK（由 Claude Code SDK 更名而来，参数以官方文档为准）：
```python
import anyio
from claude_agent_sdk import query, ClaudeAgentOptions

async def main():
    opts = ClaudeAgentOptions(allowed_tools=["Read", "Grep", "Bash"])
    async for msg in query(prompt="找出 tests/ 下最近失败用例的共同原因", options=opts):
        print(msg)

anyio.run(main)
```

### 厂商 SDK 和 LangGraph 的本质区别
厂商 SDK 以 Agent 为中心：你配置指令、工具、交接对象，Runner 替你跑循环，抽象少、上手快，tracing 和自家模型特性集成得好；也能接其他模型，但最顺的是自家。Claude Agent SDK 更进一步，给的是一整套 Agent 运行外壳：文件读写、命令执行、上下文压缩、子 Agent、hooks 和权限，适合“像人一样操作仓库或电脑”的任务。LangGraph 以图为中心：控制流由你显式定义，模型无关，持久化和人工审批是一等公民。二者可以组合：外层用 LangGraph 管流程和审批，某个节点内部调用厂商 SDK 的 Agent。

### 面试怎么说
先用一句话给每个框架定位，再说清“以 Agent 为中心”和“以图为中心”的差别，最后说选型看流程复杂度、是否需要持久化与审批、模型是否锁定。""",
            followups=[
                dict(q="OpenAI Agents SDK 的 handoff 和把 Agent 当工具有什么区别？", a="handoff 是把后续处理交给另一个 Agent，由它接着对话并产出最终结果；把 Agent 当工具调用时，结果回到原 Agent，由原 Agent 继续决策。前者适合分诊转接，后者适合主管调用专家。"),
                dict(q="Claude Agent SDK 适合做什么，不适合做什么？", a="适合需要读写文件、跑命令、长时间自主探索的任务，比如代码修复、日志排查、批量文档处理，它自带工具、权限和上下文压缩。不适合流程固定、需要精细状态机和多模型混用的业务编排，这类用图框架或自研更可控。"),
                dict(q="面试官问你用过哪个框架，没用过怎么答？", a="如实说实际用过的，再用共通抽象对照：自研平台里的步骤、状态、门禁、委派，分别对应 LangGraph 的节点、State、条件边与 interrupt、子图或 A2A。表明你理解概念，换框架只是换 API，并说出你会怎么快速验证。"),
            ],
            pitfalls=[
                "把各框架的 API 细节背成考点，版本一变就错，应掌握共通抽象。",
                "把低层编排运行时和高层角色抽象放在同一维度比较“谁更好”。",
            ],
            hook="天天用 Claude Code、Codex 的话，可以说清它们就是“厂商 Agent 运行外壳”的形态：循环、内置工具、权限、子 Agent、上下文压缩。测开角度可以补：选框架时先拿同一组评测任务跑一遍，比较成功率、步数、成本和 trace 可观测性，而不是看热度。",
        ),
        dict(
            id="agentfw-lowcode",
            q="Dify、n8n 这类低代码平台和代码框架怎么选？",
            alt=["Dify 和 LangGraph 有什么区别？", "低代码 Agent 平台的短板在哪？"],
            level=2,
            short="Dify 是开源的 LLM 应用平台，拖拽搭对话流和工作流，自带知识库、模型管理、插件和 API 发布；n8n 是通用自动化工作流工具，集成大量 SaaS 节点，也有 AI Agent 节点；国内也有类似的低代码 Agent 平台。它们适合快速验证、业务人员参与、流程较标准的场景；需要复杂状态、精细错误处理、版本化测试和深度集成时，代码框架更可控。常见做法是混用。",
            points=[
                "Dify：可视化应用编排、知识库、模型与插件管理、API 发布",
                "n8n：通用自动化，触发器加大量集成节点，含 AI Agent 节点",
                "低代码优势：上手快、非开发人员能参与、自带运维界面",
                "短板：复杂分支与状态难表达，代码评审和单元测试弱",
                "选型看复杂度、谁来维护、合规与私有化、可测试性、锁定风险",
                "混合：平台管流程，复杂能力由代码服务以 HTTP 或 MCP 提供",
            ],
            explain="""### 先分清三类东西
| 类别 | 代表 | 本质 |
|---|---|---|
| LLM 应用平台 | Dify、国内的低代码 Agent 平台 | 面向 AI 应用：提示、知识库、Agent、工作流、一键发布 |
| 自动化工作流 | n8n 及同类工具 | 面向系统集成：触发器加节点，AI 只是其中一类节点 |
| 代码框架 | LangGraph、厂商 Agent SDK | 面向开发者：用代码表达状态和控制流 |

Dify 里常见两种应用：Chatflow 面向多轮对话，Workflow 面向单次执行的流程；节点有 LLM、知识检索、问题分类、条件分支、迭代、代码执行、HTTP 请求、Agent 等，做好的应用可以发布成网页或 API，也支持 Docker 私有化部署。n8n 擅长“某事件发生后，调一串系统”：定时或 webhook 触发，接邮件、表格、缺陷系统、聊天工具，AI 节点负责其中的总结、分类或带工具的 Agent，其 AI 能力建立在 LangChain 的 JS 版本之上。注意二者的许可证都不是标准的宽松开源协议，对外商用、做多租户服务前要读条款。

### 用三个场景做判断
- 场景 A：内部 FAQ 问答，运营同学维护知识库和提示词。选 Dify 一类平台，非开发能自己改，上线快。
- 场景 B：每天定时汇总失败用例、生成摘要、发到群里并建缺陷单。选 n8n 一类，核心是系统集成，AI 只做摘要。
- 场景 C：自动排查偶现失败，需要状态机、重试、断点恢复、人工审批和评测门禁。用代码框架，流程和质量都要能被代码评审和测试覆盖。

### 平台方案的质量风险
- 版本管理：Dify 可以导出 DSL 文件放进 git，但画布改动的 diff 不好评审。
- 测试：只能把应用当黑盒，通过 API 跑评测集；单个节点难以 mock 和单测。
- 错误处理：节点级的重试和失败分支有，但做不到代码里那样精细的分类处理。
- 迁移成本：流程绑定在平台 DSL 上，规模大了再迁出代价高。

迁出信号：画布里代码节点越来越多、分支多到难以维护、需要精细的重试和恢复、需要单测和代码评审保障质量。

### 面试怎么说
不说“哪个更好”，而是给判断维度：流程复杂度、谁来维护、可测试性、合规与部署、锁定风险。然后给混合方案：平台负责编排和运营可配置部分，复杂能力做成代码服务，通过 HTTP 或 MCP 接进平台。""",
            followups=[
                dict(q="Dify 上搭的应用怎么做回归测试？", a="把应用当黑盒服务，用它发布的 API 跑固定评测集，断言结构化输出和关键字段，再用 LLM-as-Judge 评开放回答；把导出的 DSL 纳入版本管理，每次改提示词或节点后先跑一遍回归再发布。"),
                dict(q="什么时候应该从低代码迁到代码框架？", a="当流程里出现大量代码节点、分支在画布上难以维护、需要精细的重试和状态恢复、或者需要单元测试和代码评审来保障质量时，说明复杂度已经超出平台舒适区；可以先把复杂部分抽成代码服务，再逐步迁移。"),
            ],
            pitfalls=[
                "把低代码平台一概说成“玩具”或“万能”，没有按场景给判断标准。",
                "忽略许可证和私有化部署条款，直接拿来做对外商用的多租户服务。",
            ],
            hook="测开视角：低代码平台最大的短板是可测试性，这恰好是测开的强项。可以讲如何把平台应用当黑盒服务做评测集回归、把导出的配置纳入版本管理，并用 LLM-as-Judge 门禁拦住提示词改动带来的退化。",
        ),
        dict(
            id="agentfw-build",
            q="做 Agent 项目，用开源框架还是自研编排？",
            alt=["为什么有团队不用 LangChain？", "自研 Agent 编排要解决哪些问题？"],
            level=2,
            short="核心循环本身很简单，几十行就能写；难的是周边：状态持久化与恢复、人工审批、并发与重试、流式输出、trace 与评测、多模型适配。框架把这些做成现成能力，适合快速起步、统一团队词汇；代价是抽象层厚、版本变化快、出问题要读框架源码。自研适合有特殊约束或已有平台设施的团队。务实做法是底层用轻量运行时或 SDK，领域层自己写，并保持可替换。",
            points=[
                "核心循环简单，难点在持久化、恢复、审批、并发、观测和评测",
                "框架收益：现成能力、生态集成、团队共享词汇、新人上手快",
                "框架代价：抽象厚、升级有破坏性变更、排错要读框架源码",
                "自研适合：特殊安全与合规约束、已有平台设施、深度定制控制流",
                "折中：领域逻辑与框架解耦，编排层可替换，接口层走标准协议",
            ],
            explain="""### 用一张能力清单比较，而不是凭感觉
| 能力 | 自研要做的事 | 框架里的对应 |
|---|---|---|
| Agent 循环 | 消息拼装、工具分发、停止条件 | 预制 Agent |
| 状态与恢复 | 状态序列化、存储、断点续跑 | checkpointer |
| 人工审批 | 暂停、持久化、恢复接口 | interrupt |
| 观测 | 每步日志、token、耗时、调用链关联 | 回调与 tracing 平台对接 |
| 多模型 | 各家消息与工具调用格式差异 | 统一模型接口 |
| 流式 | 增量 token、工具事件推送 | stream 模式 |

清单里“需要”的越多，框架省的事越多；如果只要一个循环加两个工具，引入框架反而多了一层要理解的东西。Anthropic 的公开建议也是先直接用模型 API 实现，很多模式几行代码就够；用框架时要弄清它底层做了什么。

### 什么时候自研更合理
- 已有平台已经有任务调度、状态机、权限和审计，引入框架会重复建设，或者两套状态互相打架。
- 安全合规要求逐个审查依赖，框架的依赖树和更新节奏是负担。
- 控制流有特殊要求，比如门禁必须是确定性代码、每一步都要落审计，或者有严格的延迟预算。
- 团队希望抽象最少，出了问题能直接看到发给模型的每一个字。

### 混合架构的一个样子
```text
领域层（自己写，框架无关）：工具实现与 schema、门禁规则、提示词及其版本、评测集
编排层（可替换）：LangGraph 图 / 厂商 SDK 的循环 / 自研状态机
模型层（适配器）：统一的 chat(messages, tools) 接口，可切换厂商
协议层：MCP 对外暴露和接入工具，A2A 对接其他 Agent
```
关键是领域逻辑不直接依赖框架类型：工具是普通函数加 Pydantic schema，既能挂到 LangGraph，也能通过 MCP 暴露给 Claude Code；测试主要覆盖领域层和评测集，换编排层时回归成本低。

### 面试怎么说
如果你的经验在自研平台上，先说约束（为什么当时自研），再用框架词汇描述设计，最后说“如果今天重做，哪部分我会换成 LangGraph，因为它的持久化和审批是现成的；哪部分我仍会自己写，因为门禁和评测是业务核心”。两边都懂，比站队更有说服力。""",
            followups=[
                dict(q="框架升级带来破坏性变更怎么办？", a="锁定版本，把框架调用收敛在薄薄的适配层里，领域逻辑不直接依赖框架类型；升级前在评测集和集成测试上跑回归，对比成功率、步数和成本，再灰度切换。"),
                dict(q="被问“你们为什么自研而不用 LangGraph”怎么答？", a="按事实讲约束：比如已有调度、权限和审计体系需要接入，门禁必须是确定性代码，依赖要过安全审查。再说清自研补齐了哪些框架能力、还欠哪些，比如断点恢复做到什么程度，以及若重做会怎么取舍。"),
            ],
            pitfalls=[
                "只说“框架太重所以自研”，却说不出自研补齐了哪些能力。",
                "领域逻辑和框架类型深度耦合，升级或换框架就要重写。",
            ],
            hook="经历主要在公司自研平台上的话，这张卡是把它讲成优势的地方：先用框架词汇描述你们的设计（状态、节点、门禁、委派、评测门禁），再讲为什么自研、取舍是什么，最后说换成 LangGraph 时哪些能直接对应、哪些需要补。",
        ),
        dict(
            id="agentfw-longtask",
            q="长任务 Agent 怎么做上下文压缩、失败重试和断点恢复？",
            alt=["Agent 要跑几个小时，上下文窗口不够怎么办？", "子 Agent 为什么能省上下文？"],
            level=3,
            short="长任务有三类问题：上下文会满、中途会失败、跑偏难发现。上下文靠压缩（接近上限时把历史摘要成目标、决定、进展和待办）、清理旧工具结果、把大产物写文件只留路径、用子 Agent 在独立上下文里探索只回传结论。失败靠分层处理：工具内对瞬时错误退避重试，步骤级用检查点恢复，外部副作用靠幂等。跑偏靠进度文件、阶段校验、预算上限和人工检查点。",
            points=[
                "接近上限时压缩：保留目标、约束、决定及原因、待办",
                "清理旧工具结果，大产物落盘，上下文里只留路径或摘要",
                "子 Agent 隔离探索过程，只把结论和证据交回主 Agent",
                "检查点或进度文件持久化，崩溃后从最近一步继续",
                "分层重试：瞬时错误退避，逻辑错误换路，副作用幂等",
                "阶段校验与预算：步数、时间、费用上限加人工检查点",
            ],
            explain="""### 上下文是长任务的第一个瓶颈
每次工具调用的结果都会累积在上下文里，一个日志查询可能就是几千行。上下文越长，成本和延迟越高，模型也越容易忽略埋在中间的信息。常用手段：

1. 压缩（compaction）：接近上限时把历史总结成一段摘要，用摘要加最近几轮重新开始。Claude Code 的自动压缩和 `/compact` 就是这个思路。
2. 清理工具结果：已经消化过的旧工具输出替换成一句占位说明，部分厂商的 API 已提供类似的上下文编辑能力。
3. 结构化笔记：让 Agent 维护进度文件或待办清单，压缩后先重读它再继续。
4. 子 Agent：把“翻遍几十个文件找原因”这种探索放到独立上下文里，只回传精炼的结论和证据。
5. 按需加载：上下文里只放路径、ID 这类引用，真正需要时再读内容。

```python
KEEP_RECENT = 6

def maybe_compact(state, limit_tokens: int):
    msgs = state["messages"]
    if count_tokens(msgs) < limit_tokens * 0.8:
        return {}
    old, recent = split_at_safe_boundary(msgs, keep=KEEP_RECENT)   # 不拆开工具调用与结果
    summary = llm.invoke(COMPACT_PROMPT.format(history=render(old))).content
    # COMPACT_PROMPT 要求输出：目标、约束、已做决定及原因、改动过的文件或资源、未解决问题、下一步
    save_progress("progress.md", summary)          # 落盘：崩溃恢复和人工检查都能用
    return {"messages": [delete_all(), task_brief(), note("此前进展：" + summary), *recent]}
```
任务说明和硬约束放在压缩不会动的位置（系统提示或固定的任务说明消息），不要只存在会被摘要的对话里。

### 失败与恢复，分层处理
- 工具层：超时、限流这类瞬时错误，在工具或运行时内部指数退避加抖动，次数有限。
- 步骤层：参数错误、资源不存在，把错误信息交给模型换路；同一错误连续出现几次就上报。
- 运行层：进程崩溃，从检查点（LangGraph 的 thread）或“进度文件 + 代码仓库状态”恢复；编码类 Agent 常按里程碑提交，恢复时以最近一次提交为起点。
- 副作用：执行外部写操作前后在状态里记“意图”和“完成”，恢复时先查外部真实状态再决定是否重做，配合幂等键。
- 模型层：接口失败重试，必要时切备用模型，但要知道不同模型的行为差异会影响后续步骤。

### 跑偏与预算
阶段之间放确定性校验：测试通过、schema 合法、产物存在，比让模型自己说“完成了”可靠。设定步数、时间和费用上限，超了先存检查点再请人决定。检测重复的工具调用模式，识别兜圈子。不可逆操作前设人工检查点。

### 面试怎么说
按“三个问题、三套手段”回答：上下文用压缩、清理、笔记和子 Agent；失败用分层重试、检查点和幂等；跑偏用阶段校验、预算和人工检查点。再用 Claude Code 的自动压缩、待办清单、子 Agent 举一个自己天天在用的例子。""",
            followups=[
                dict(q="压缩之后 Agent 忘了关键约束怎么办？", a="约束不要只放在会被压缩的对话里：放进始终保留的系统提示或固定的任务说明，以及结构化状态；摘要模板里显式要求保留约束；压缩后先重读进度文件再继续。再用包含压缩的长任务评测集验证效果。"),
                dict(q="子 Agent 隔离上下文有什么代价？", a="子 Agent 看不到主 Agent 的完整上下文，可能做出与整体决定冲突的选择；回传的摘要会丢细节；总 token 往往更多。所以任务说明要带清约束和验收标准，并优先把相对独立的检索、探索类子任务交给它。"),
                dict(q="怎么测试断点恢复是否可靠？", a="在各个节点和工具调用前后注入进程退出，用同一任务 ID 恢复，断言最终状态与不中断时一致、外部副作用没有重复、进度文件与检查点一致；还要覆盖恢复时外部状态已经被别人改过的情况。"),
            ],
            pitfalls=[
                "只指望更大的上下文窗口解决长任务，不做压缩和外部记忆。",
                "恢复后重放了已经执行过的写操作，因为没记录副作用的完成状态。",
                "摘要只写“做了很多工作”，没保留决定、原因和下一步。",
            ],
            hook="天天用 Claude Code、Codex 的话，手边就有现成例子：自动压缩、待办清单、子 Agent、按里程碑提交。测开视角再补可测性：为长任务设计“中途杀进程再恢复”和“强制压缩后继续”两类评测，对比成功率和副作用重复次数。",
            mnemonic="窗口靠压缩和隔离，失败靠检查点和幂等，跑偏靠校验和预算。",
        ),
        dict(
            id="agentfw-eval",
            q="Agent 怎么调试和评测？轨迹评测看什么？",
            alt=["LLM-as-Judge 评 Agent 有哪些坑？", "Agent 的 trace 里应该记录什么？"],
            level=2,
            short="调试靠 trace：把一次运行记成嵌套的 span，包括每次模型调用的输入输出、token 和耗时，每次工具调用的参数、结果和错误，路由决定和状态变化，可接 LangSmith、Langfuse 或 OpenTelemetry。评测分三层：最终结果、轨迹（工具选得对不对、顺序参数是否合理、有无多余或越界调用）、单步决策。确定性断言优先，开放质量再用 LLM-as-Judge，并多次运行看稳定性。",
            points=[
                "trace 记录模型调用、工具调用、路由与状态变化及 token 耗时",
                "评测三层：最终结果、轨迹、单步决策",
                "轨迹匹配：严格顺序、无序、子集、超集，参数可放宽比较",
                "确定性检查优先，LLM-as-Judge 要有细则并与人工校准",
                "同一用例多次运行，区分“至少成功一次”和“每次都成功”",
                "线上 trace 回流成评测集，改动后跑回归作为门禁",
            ],
            explain="""### 先把一次运行看清楚
```text
run: triage-TC-1024  (32s, 18.4k tokens)
├─ llm   计划              → tool_calls: search_logs
├─ tool  search_logs(case=TC-1024, since=24h)  → 312 行，已截断
├─ llm   分析              → tool_calls: get_recent_changes(module=login)
├─ tool  get_recent_changes → ERROR NOT_FOUND
├─ llm   换路              → tool_calls: get_recent_changes(module=auth)
└─ llm   结论              → “疑似 auth 模块超时配置变更”
```
有了这棵树，才能回答“为什么慢、为什么贵、在哪一步走错”。工具上，LangChain 系接 LangSmith 只需配置环境变量；Langfuse、Arize Phoenix 等可自部署；OpenAI Agents SDK 内置 tracing；想不绑定厂商可以按 OpenTelemetry 的生成式 AI 语义约定打点。调试时配合 checkpointer 的时间旅行：回到出错前的检查点，修改状态后只重跑后半段。

### 轨迹评测：看过程，不只看结果
只看结果的问题：答对可能是碰巧，答对但调了不该调的写工具，或者绕了十几步。轨迹评测把实际工具调用序列和参考序列比较：

```python
from collections import Counter

def trajectory_match(actual, expected, mode="superset"):
    act = [(c["name"], c["args"].get("module")) for c in actual]   # 只比关键参数
    exp = [(c["name"], c["args"].get("module")) for c in expected]
    if mode == "strict":      # 顺序和内容完全一致，适合必须按序的流程
        return act == exp
    if mode == "unordered":   # 调用集合相同，顺序不限
        return Counter(act) == Counter(exp)
    if mode == "subset":      # 实际调用都在允许范围内，没有越界调用
        return set(act) <= set(exp)
    if mode == "superset":    # 关键步骤都出现了，允许额外探索
        return set(act) >= set(exp)
```
开源的 agentevals 等库提供了类似的匹配模式（以文档为准）。另外统计步数、重复调用、错误后自愈率、禁止工具调用次数（应为零）和成本。开放路径的任务，可以把任务、轨迹和评分细则一起交给 LLM 评审“过程是否合理”。

### LLM-as-Judge 和非确定性
评审提示要有可判定的细则，先写理由再给结论，二元或少档位比十分制稳定；先用一批人工标注样本校准一致率；留意位置偏好、偏爱长答案、偏爱同源模型等偏差；固定评审模型版本和提示版本。Agent 每次运行结果不同，同一用例要跑 k 次：pass@k 衡量“至少一次成功”，适合探索能力；pass^k 衡量“k 次全部成功”，更接近线上可靠性。

### 接成回归门禁
评测集来源：手写关键场景、线上失败 trace 回流、对抗用例（提示注入、危险请求）。提示词、模型、工具描述任何一项变更都跑回归，与基线比较成功率、成本和禁止行为次数，安全类用例要求零失败。

### 面试怎么说
“trace 看过程；结果、轨迹、单步三层评测；确定性检查优先，Judge 要校准；多次运行看稳定性；接成门禁。”然后用自己做过的 LLM-as-Judge 门禁举例。""",
            followups=[
                dict(q="Agent 输出不确定，回归门禁的阈值怎么定？", a="每个用例跑多次，用成功率而不是单次结果；和基线比较时设容忍区间或看置信区间，安全类用例要求每次都通过；样本量不够时扩大评测集，而不是调低门槛。"),
                dict(q="LLM-as-Judge 自己不可靠怎么办？", a="先用一批人工标注样本校准，计算与人工的一致率；细则写成可判定的标准，优先二元判断；固定评审模型和提示版本并定期抽检；能用规则判断的部分不交给 Judge。"),
                dict(q="轨迹评测太死板，模型找到更好的路径也算错？", a="所以不要只用严格匹配：用超集模式检查关键步骤是否出现，用子集模式检查有没有越界调用，再配合结果评测；开放路径交给 LLM 按细则评判合理性，严格匹配只留给必须按序执行的流程。"),
            ],
            pitfalls=[
                "只评最终答案，不看是否调用了不该调的工具或绕了很多步。",
                "每个用例只跑一次就下结论，把随机波动当成改进或退化。",
                "LLM-as-Judge 不校准、不固定版本，评审标准自己在漂移。",
            ],
            hook="这是测开背景最能拿分的一张卡：做过 LLM-as-Judge 回归门禁的话，就用“trace 采集、三层评测、多次运行、基线对比、门禁”讲完整闭环，再把术语对齐到 LangSmith、Langfuse 里的 dataset、experiment、evaluator，说明换到公开框架也能直接落地。",
            mnemonic="trace 看过程，三层评结果，多跑看稳定，基线做门禁。",
        ),
    ],
)
