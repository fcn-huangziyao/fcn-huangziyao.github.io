---
title: "上下文工程（二）：生产环境上下文踩坑复盘与全链路排查实战"
date: 2026-12-17
---
# 上下文工程（二）：生产环境上下文踩坑复盘与全链路排查实战

架构图画得再漂亮，放到线上高并发、多工具、长链路的真实流量里，依然会遇到各种意想不到的坑。相比第一篇侧重的分层与状态建模，这篇想聚焦**线上已经跑起来的上下文链路**，复盘几个典型故障场景，并沉淀一套能直接照着查问题的定位方法。

## 一、线上常见的四个上下文“暗坑”

### 1. 工具报错返回长堆栈，把有效信息挤出注意力焦点
很多内部微服务或数据库查询工具在报错时，会把完整的异常堆栈、SQL 语句甚至几百行配置 dump 回给 Agent。单次看几千字不算太大，但一旦遇到网络抖动、参数格式不对，模型连续重试三四次，上下文里就会堆满一万多字的红色报错。后续推理时，模型要么死磕同一个错误参数，要么把最初用户的核心限制条件给“淹没”掉。

### 2. 检索结果“看起来相关，实则带偏方向”
做代码或知识库辅助时，向量检索经常召回一批字面高度相似、但适用版本或业务域完全不同的片段。如果不做去重、排序截断和相关性过滤，直接把 Top-10 全塞进上下文，模型非常喜欢“强行圆谎”——把旧接口的用法套在新服务上，还解释得头头是道。

### 3. 异步回调与并发写状态导致的“时间线错乱”
当 Agent 同时触发多个并行工具，或者等待外部异步事件回填结果时，如果多个协程直接往同一份共享上下文列表里 `append`，消息顺序就可能乱掉。更隐蔽的是，工具 A 刚返回“处理中”，工具 B 随后返回“已完成”，结果因为异步完成顺序反转，上下文里先看到“已完成”再看到“处理中”，模型对当前任务阶段就会产生严重误判。

### 4. 多轮压缩后的“语义漂移”
做自动上下文压缩时，如果每次只用一小段 Prompt 让模型总结“目前进展”，跑个十几二十轮后，原本严谨的业务条件（例如“仅限华东区、已开票、金额大于 500 元的订单”）可能会被逐步模糊成“符合条件的订单”。这种漂移单看某一轮很难察觉，但积累到关键决策点就会引发越权或错算。

## 二、用“预算分配器 + 异常清洗”守住上下文底线

在生产链路上，我更倾向于把上下文拼装做成带硬预算和清洗规则的流水线：先做内容清洗（截断堆栈、剔除重复片段），再按各区块的 Token 预算分配额度，最后记录每段内容的来源与裁剪标记，方便事后审计。

下面是一个可运行的 Python 示例，展示带区块预算、堆栈清洗和去重能力的上下文组装器：

```python
from dataclasses import dataclass, field


@dataclass
class ContextChunk:
    section: str  # "system" | "state" | "retrieval" | "history"
    text: str
    priority: int = 50
    source_id: str = ""
    truncated: bool = False


@dataclass
class AssemblyReport:
    final_prompt: str
    used_chars: dict[str, int] = field(default_factory=dict)
    dropped_sources: list[str] = field(default_factory=list)


class BudgetedContextAssembler:
    def __init__(self, section_budgets: dict[str, int]):
        # 这里用字符数作轻量预算示意；生产环境建议替换为对应模型的 tokenizer 计数
        self.section_budgets = section_budgets

    @staticmethod
    def sanitize_error_trace(text: str, max_lines: int = 8) -> str:
        lines = text.splitlines()
        if len(lines) <= max_lines:
            return text
        head = lines[:4]
        tail = lines[-3:]
        omitted = len(lines) - len(head) - len(tail)
        return "\n".join([*head, f"... ({omitted} traceback lines omitted) ...", *tail])

    def assemble(self, chunks: list[ContextChunk]) -> AssemblyReport:
        report = AssemblyReport(final_prompt="")
        seen_texts: set[str] = set()
        grouped: dict[str, list[ContextChunk]] = {k: [] for k in self.section_budgets}

        for ch in chunks:
            cleaned = self.sanitize_error_trace(ch.text) if ch.section == "history" else ch.text
            norm_key = " ".join(cleaned.split())
            if norm_key in seen_texts:
                report.dropped_sources.append(ch.source_id or "duplicate_chunk")
                continue
            seen_texts.add(norm_key)
            if ch.section in grouped:
                grouped[ch.section].append(
                    ContextChunk(
                        section=ch.section,
                        text=cleaned,
                        priority=ch.priority,
                        source_id=ch.source_id,
                        truncated=cleaned != ch.text,
                    )
                )

        rendered_sections: list[str] = []
        for sec, budget in self.section_budgets.items():
            items = sorted(grouped[sec], key=lambda x: x.priority, reverse=True)
            used = 0
            kept_texts: list[str] = []
            for item in items:
                remain = budget - used
                if remain <= 0:
                    report.dropped_sources.append(item.source_id or f"{sec}_over_budget")
                    continue
                if len(item.text) <= remain:
                    kept_texts.append(item.text)
                    used += len(item.text)
                else:
                    kept_texts.append(item.text[:remain] + "...[TRUNCATED]")
                    used = budget
                    report.dropped_sources.append(item.source_id or f"{sec}_partial")
            report.used_chars[sec] = used
            if kept_texts:
                rendered_sections.append(f"<{sec.upper()}>\n" + "\n---\n".join(kept_texts) + f"\n</{sec.upper()}>")

        report.final_prompt = "\n\n".join(rendered_sections)
        return report


if __name__ == "__main__":
    assembler = BudgetedContextAssembler(
        section_budgets={"system": 200, "state": 200, "retrieval": 250, "history": 300}
    )
    sample_chunks = [
        ContextChunk("system", "你是资深 SRE 助手，结论必须基于已核实的日志证据。", 100, "sys_base"),
        ContextChunk("state", "incident_id=INC-409; service=billing-api; env=prod", 100, "state_01"),
        ContextChunk("retrieval", "billing-api 502 常见原因为连接池耗尽或下游超时。", 80, "doc_1"),
        ContextChunk("retrieval", "billing-api 502 常见原因为连接池耗尽或下游超时。", 70, "doc_dup"),
        ContextChunk(
            "history",
            "\n".join([f"Traceback line {i}" for i in range(1, 20)]) + "\nTimeoutError: upstream 504",
            90,
            "tool_err_1",
        ),
    ]
    out = assembler.assemble(sample_chunks)
    print("Used chars:", out.used_chars)
    print("Dropped:", out.dropped_sources)
    print("\n" + out.final_prompt)
```

这套组装器把“清洗—去重—预算分配—丢弃审计”显式落在了代码里。即使线上出了错，也能直接从 `AssemblyReport` 看到哪条文档被去重了、哪段历史因为预算不足被截断了。

## 三、线上故障排查定位思路：从现象反推上下文快照

当线上出现回答不稳定、漏条件、乱调用或延迟突增时，建议按下面这套排查路径快速定位，尽量避免靠猜改提示词：

1. **绑定单次请求的 `run_id` 与 `step_id`，还原 exact input**：在上下文拼装出口处打结构化日志（或存入对象存储采样），记录每一次 LLM 调用实际收到的消息列表、各段长度以及被丢弃/压缩的条目清单。没有 exact input 的排查，本质上都是在盲猜。
2. **用“反事实裁剪法”做最小复现**：拿一条线上出错的真实请求快照，做两组对照试验：
   - 把检索片段或旧工具输出删掉一半再跑，看错误是否消失；如果消失，说明是**噪声干扰或上下文过载**。
   - 把系统约束和关键状态单拎出来放在最前面，看模型是否恢复正常；如果恢复，说明是**位置衰减或压缩丢失**。
3. **检查工具契约与返回格式的“边缘输入”**：很多模型行为异常，根源不在主流程，而在某个冷门工具返回了 `null`、空数组、HTML 错误页或超大 JSON。顺着调用链看每个工具在正常、空结果、超时、报错四种状态下的输出形态，把脏输出挡在进入上下文之前。
4. **建立回归测试集固化每一次踩坑**：每次定位出一个由上下文引发的线上问题，就把当时触发问题的精简上下文快照和断言规则存进回归用例。这样下次调整分块策略、检索阈值或压缩逻辑时，能立刻知道有没有把老问题重新带回来。
