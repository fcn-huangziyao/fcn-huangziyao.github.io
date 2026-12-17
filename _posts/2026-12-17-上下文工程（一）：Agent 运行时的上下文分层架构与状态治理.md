---
title: "上下文工程（一）：Agent 运行时的上下文分层架构与状态治理"
date: 2026-12-17
---
# 上下文工程（一）：Agent 运行时的上下文分层架构与状态治理

在把单轮问答的 Prompt 拼装升级为多轮、多工具、长周期的 Agent 系统后，团队里最先暴露出来的往往不是模型智商不够，而是上下文失控。早期我们习惯把系统指令、用户画像、历史对话、工具返回和检索片段一股脑塞进同一段文本里，结果随着会话轮数增加，首字延迟攀升、缓存命中率跳水，更糟糕的是模型开始“记混”早期工具输出里的过期状态。

后来翻看主流 Agent 框架的调度循环和推理引擎的 KV Cache 机制才意识到，**上下文工程本质上是一套面向 LLM 注意力窗口与推理缓存的内存与状态治理系统**。如果把大模型视作 CPU，上下文窗口就是它的寄存器加工作内存，上下文工程做的就是编排什么进内存、怎么换出、怎么保持一致性。

## 一、上下文分层：按生命周期与变更频率切分

把所有信息平铺在同一个 `messages` 列表里，最大的隐患是**不同生命周期的数据被绑死在同一条变更轨迹上**。一条工具调用返回的几千字 JSON 可能会在三轮之后失效，但它的出现却打断了前面整段前缀的 Prefix Cache 复用。

我们在内部实践里把运行时上下文拆成四个相对独立的层次，各自对应不同的刷新策略与存储介质：

1. **静态基座层（Static Base）**：包含核心角色定义、不可变的输出契约、安全红线与全局工具 Schema。这一层在单次部署版本内几乎不变，必须严格放在 Prompt 最头部，最大化命中推理侧的 Prefix Cache，同时避免把动态时间戳、用户 ID 或实验开关塞进这里。
2. **会话状态层（Session State）**：记录当前任务的目标、已确认的参数、中间变量与外部副作用句柄（例如已创建的工单号、事务状态）。这一层强调**结构化与幂等覆盖**，而不是无限追加自然语言流水账。
3. **episodic 轨迹层（Episode / Working Log）**：即常规的多轮对话与工具调用/观察记录。它是增长最快的区域，也是“上下文腐化（Context Rot）”的主发源地——长上下文里夹杂大量冗余重试、长堆栈或已过期的查询结果，会稀释模型对关键约束的注意力。
4. **按需检索层（Ephemeral Retrieval）**：RAG 片段、代码库符号、外部文档摘要等。这类内容生命周期最短，通常只在当前这一步推理需要时注入，用完即丢或按相关性淘汰，不应永久沉淀进主对话历史。

这里有一个容易踩的边界场景：**工具 Schema 的动态裁剪**。很多团队为了省 Token，会根据当前状态机动态增减 `tools` 列表。听起来很聪明，但在部分推理引擎和网关实现中，一旦工具定义数组发生变更，会导致整段系统前缀的缓存失效，甚至触发模型对先前轮次工具调用格式的困惑。更稳妥的做法是保持工具声明集合相对稳定，在系统提示或状态层里明确当前阶段允许调用的工具集，只在工具数量极其庞大、确实超出上下文预算时再做分桶路由。

## 二、状态治理：用“结构化快照 + 增量事件”替代纯文本滚雪球

纯靠 `messages.append(...)` 滚雪球式拼接历史，在短任务里没问题，一旦任务超过十几步、涉及多分支试错或人工介入，就会出现两个典型痛点：一是压缩摘要时把关键约束（比如“只退款不取消订单”“跳过已失败的校验节点”）弄丢；二是回滚或重试某个子步骤时，历史消息里残留的脏状态误导后续决策。

我们在状态治理上采用了一种折中方案：**外部维护一份强类型的 `State` 对象作为真源（Source of Truth），每次进入推理循环前，由 Context Builder 根据当前状态渲染出视图（View）**。历史消息依然保留，但对已经完成、且结果已沉淀到结构化状态中的长输出，允许做“观察值裁剪（Observation Masking / Compaction）”，即把几千字的原始工具输出替换为带关键摘要和引用 ID 的短占位。

下面是一个简化的可运行示意，演示如何把原始工具输出折叠为状态快照与轻量引用，同时保留最近几轮的完整细节：

```python
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Message:
    role: str
    content: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContextState:
    goal: str
    facts: dict[str, Any] = field(default_factory=dict)
    pending_actions: list[str] = field(default_factory=list)
    history: list[Message] = field(default_factory=list)


class ContextCompactor:
    def __init__(self, max_raw_tool_chars: int = 400, keep_recent_turns: int = 4):
        self.max_raw_tool_chars = max_raw_tool_chars
        self.keep_recent_turns = keep_recent_turns

    def build_messages(self, state: AgentContextState) -> list[Message]:
        system_view = self._render_state_header(state)
        compacted_history = self._compact_history(state.history)
        return [Message(role="system", content=system_view), *compacted_history]

    def _render_state_header(self, state: AgentContextState) -> str:
        facts_lines = [f"- {k}: {v}" for k, v in state.facts.items()] or ["- (none)"]
        pending_lines = [f"- {item}" for item in state.pending_actions] or ["- (none)"]
        return (
            "[WORKING STATE SNAPSHOT]\n"
            f"Goal: {state.goal}\n"
            "Confirmed Facts:\n" + "\n".join(facts_lines) + "\n"
            "Pending Actions:\n" + "\n".join(pending_lines)
        )

    def _compact_history(self, history: list[Message]) -> list[Message]:
        cutoff = max(0, len(history) - self.keep_recent_turns)
        result: list[Message] = []
        for idx, msg in enumerate(history):
            is_old_tool = (
                idx < cutoff
                and msg.role == "tool"
                and len(msg.content) > self.max_raw_tool_chars
            )
            if is_old_tool:
                ref_id = msg.meta.get("artifact_id", f"tool_msg_{idx}")
                preview = msg.content[:120].replace("\n", " ")
                result.append(
                    Message(
                        role="tool",
                        content=(
                            f"[Compacted artifact={ref_id}, len={len(msg.content)}] "
                            f"Preview: {preview}..."
                        ),
                        meta={**msg.meta, "compacted": True},
                    )
                )
            else:
                result.append(msg)
        return result


if __name__ == "__main__":
    state = AgentContextState(
        goal="排查订单 900182 支付超时并给出补偿方案",
        facts={"order_id": "900182", "payment_status": "TIMEOUT", "user_tier": "VIP"},
        pending_actions=["核对网关回调日志", "确认是否触发重复扣款"],
        history=[
            Message("user", "帮我查一下订单 900182 为什么支付超时"),
            Message("assistant", "我去拉取网关日志和账务流水。", {"turn": 1}),
            Message("tool", "LOG_LINE " * 120, {"turn": 1, "artifact_id": "art_gw_01"}),
            Message("assistant", "初步看到 14:02 存在一次上游 504。", {"turn": 2}),
            Message("tool", '{"tx_count": 1, "status": "PENDING"}', {"turn": 2, "artifact_id": "art_tx_02"}),
            Message("user", "顺便看下是不是用户余额不足导致的"),
        ],
    )
    compactor = ContextCompactor(max_raw_tool_chars=100, keep_recent_turns=2)
    for m in compactor.build_messages(state):
        print(f"--- {m.role.upper()} ---\n{m.content}\n")
```

这段代码的出发点很务实：**不是一上来就调 LLM 做全量摘要**。全量摘要不仅费钱费时，还容易把“没查到”写成“已确认不存在”。先把长工具输出折叠成带 `artifact_id` 的短占位，只有当历史长度真的逼近预算上限、且旧轮次里的结论尚未进入 `facts` 时，再触发有针对性的状态提炼。

## 三、边界场景与排查定位思路

在实际运行中，上下文架构出问题往往表现为“模型开始胡说八道”或“明明前面说过却忘了”。排查时不要盲目改 Prompt，建议按以下四步收敛根因：

1. **先看最终发给模型的完整 Payload，而不是看业务代码里的 State**：很多 Bug 源于序列化或拼装顺序错位，比如把上一轮失败的工具调用和下一轮的新指令拼成了冲突的上下文，或者 `system` 块被意外插到了 `assistant` 消息后面。
2. **比对相邻两轮的 Prompt 前缀差异（Prefix Diff）**：如果某几轮突然变慢或缓存命中率暴跌，检查是不是在静态层或历史头部塞入了动态字段（如请求 trace_id、实时时间、随机排序的检索结果）。哪怕开头多了一个空格，也可能让整段 KV Cache 失效。
3. **定位“信息丢失”发生在哪一跳**：如果模型遗忘了某个约束，按时间线回溯该约束首次出现的位置、历次 `compact` / 摘要的输入输出，以及 `state.facts` 的更新记录。常见原因是约束只存在于某条早期的 `assistant` 思考文本中，既没写进 `state`，又在压缩时被当成普通闲聊裁掉了。
4. **检查检索注入与指令边界是否混杂**：当外部文档或工具返回里包含类似系统指令的文本，或者检索片段太多把真实用户意图挤到“中间失忆区（Lost in the Middle）”时，模型容易把外部数据当成控制指令执行，或者忽略关键前提。把外部数据用明确的数据边界包裹并控制注入条数，能解决很大一部分这类诡异行为。
