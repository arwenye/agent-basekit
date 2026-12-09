# string_chain 模块：实现

## 边界

入口是 `locate(hops, reference=None, mode=None) -> Divergence` 和 `resolve(hops, mode=None) -> Resolution`。模块只做字符串保真比较：接收调用方采集到的逐跳取值，返回第一次分歧的位置与类别。

不做 I/O，不采集，不解析日志格式，不判断编辑是否正当，不依赖本仓库其他模块。

运行时只依赖标准库，测试用 pytest。

## 数据流

```
hops ──resolve──> Resolution（选 split / merged / custom）
     ──_canonical──> 撤销各跳声明的变换
     ──逐跳比较──> Divergence（first_mismatch, kind, offset, ...）
```

`resolve` 只决定"用哪条链路、有没有降级"；比较本身始终按调用方给定的顺序进行。链路名不参与比较，只参与校验与结果标注。

## 目录职责

| 路径 | 职责 |
|---|---|
| `string_chain.py` | `Hop`、`Resolution`、`Divergence`、`resolve`、`locate`、分类与归一化 |
| `__init__.py` | 导出 |
| `tests/test_string_chain.py` | 链路解析、降级、分类、边界 |

## 契约

### Hop

| 字段 | 类型 | 含义 |
|---|---|---|
| `name` | `str` | 跳名；split/merged 里是固定名，自定义链路里任意 |
| `value` | `str \| bytes` | 该跳记录到的取值 |
| `encoding` | `"raw" \| "json" \| "bytes"` | 该跳声明的一种预期变换，比较前撤销 |

`encoding` 是唯一的归一化入口。没声明的不动。

### 两条内置链路

**split（8 跳，默认首选）**

```
source_bytes → read_return → serialized → context
             → model_output → decoded_string → argument → match_input
```

**merged（7 跳，退路）**

把 `model_output` 与 `decoded_string` 折成 `generated`，其余不变。

### 链路的可用性

- split 可用 ⟺ 同时出现 `model_output`、`decoded_string`
- merged 可用 ⟺ 出现 `generated` 或 `model_output`
- 都不满足 → `custom`，按给定顺序比较，不校验

## 模式解析

优先级：`mode` 参数 > `AGENT_BASEKIT_CHAIN_MODE` > `"auto"`。取值 `auto` / `split` / `merged`。

`auto` 的两段判定：

```
names = {h.name}

若 {model_output, decoded_string} ⊆ names:   split,  degraded=False
否则若 "model_output" ∈ names:               merged, degraded=True, reason=缺 decoded_string
否则若 "generated"   ∈ names:                merged, degraded=False（调用方已合并）
否则:                                        custom
```

强制 `split` 但缺跳 → `ValueError`；强制 `merged` 但无生成跳 → `ValueError`；未知取值 → `ValueError`。

## 比较与分类

比较：`canonical(hop)` 逐跳与 `reference`（默认第一跳）比较，第一个不等的跳就是 `first_mismatch`。

分类顺序：`none` → `unicode_form` → `line_ending` → `over_unescaped` → `over_escaped` → `whitespace` → `content`。顺序有意义，见 [capabilities.md](capabilities.md)。

`offset` 是首个不同码点的位置。

## 用法

```python
from logger.string_chain import Hop, locate

d = locate([
    Hop("source_bytes", path.read_bytes(), encoding="bytes"),
    Hop("read_return", read_tool_output),
    Hop("serialized", text_sent_to_model),
    Hop("context", context_snapshot),
    Hop("model_output", raw_model_text),
    Hop("decoded_string", decoded),          # 拿不到就省略
    Hop("argument", args["old_string"], encoding="json"),
    Hop("match_input", tool_received),
])

d.first_mismatch, d.kind, d.suspect
```

自定义链路（视觉、语音等）传入自己的跳名即可，`resolve` 会落到 `custom`：

```python
d = locate([
    Hop("frame", png_bytes, encoding="bytes"),
    Hop("encoded", base64_text),
    Hop("asr_text", transcript),
])
```

## 失败处理

输入错误直接抛 `ValueError` / `TypeError`，不吞。空链路、重名跳、未知编码、未知模式都在构造阶段拒绝——保真比较的输入如果本身有误，静默返回"无分歧"比崩溃更危险。

## 测试

```
python3 -m pytest tests/test_string_chain.py -q
```

30 条，覆盖：链路解析与降级、环境变量覆盖、显式 mode 覆盖、六个分类类别、方向区分（多转义 / 多解码）、merged 歧义标注、输入校验。

用例是手工构造的，验证的是逻辑，不代表真实轨迹上的分类精度。
