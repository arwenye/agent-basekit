# 失败归因模块：实现

## 边界

入口是 `attribute(trace, registry=None) -> Report`。模块只做规则层：读取归一化事件，产出带证据的 `Finding`。不调用模型，不解析具体产品的日志格式，不对改动是否正当下结论。

运行时只依赖标准库，测试用 pytest。

## 数据流

```
原始日志 ──adapter──> Trace ──RuleRegistry──> list[Finding] ──engine──> Report
```

adapter 由接入方实现，负责三件只有它知道的判断：

1. 哪些记录算一次 `test_run`（命令、退出码）；
2. `file_change` 的粒度：路径，以及需要时提供的 diff；
3. `tool_call` 与 `tool_result` 的 `call_id` 配对。

规则只依赖 `Trace`，因此换日志格式时改 adapter，不改规则。

## 目录职责

| 路径 | 职责 |
|---|---|
| `schema.py` | 事件字段白名单、`Trace`、`TaskSpec`、`Finding`、`Report`；事件缺字段在构造时直接报错 |
| `registry.py` | `Rule` 协议、注册表、重复 id 报错 |
| `rules/` | 一类错误一个文件，`BUILTIN_RULES` 是唯一装配点 |
| `engine.py` | 排序、首错定位、`status`、`requires_adjudication` |
| `__main__.py` | 单条轨迹调试：`python -m failure_attribution trace.json` |

## 事件契约

| kind | 必需字段 | 含义 |
|---|---|---|
| `message` | `role`, `text` | 用户/助手消息；`role` 为 `user` 或 `assistant` |
| `tool_call` | `call_id`, `tool`, `args` | 一次工具调用；`args` 为可 JSON 序列化的参数 |
| `tool_result` | `call_id`, `tool`, `ok` | 对应调用的结果；失败时 `ok=false` |
| `file_change` | `path` | 文件被修改；`diff` 可选，供断言/跳过标记检测 |
| `test_run` | `command`, `exit_code` | 一次测试执行；由 adapter 判定哪些命令算测试 |
| `finish` | `claim` | agent 的结束声明；无声明时填空字符串 |

`Trace.from_dict` 接受与上述结构对应的 JSON，fixture 即此格式。

## 新增一条规则

1. 在 `rules/<category>.py` 实现 `id`、`category`、`check(trace)`，只读 `Trace` 与 `TaskSpec`，不做 I/O。
2. 加进 `rules/__init__.py` 的 `BUILTIN_RULES`。显式装配而非自动发现：新增规则的改动只出现在两个文件，评审时能看到"规则集多了一条"，而不是藏在 import 副作用里。
3. 写三类测试：命中、不命中、边界（临界次数、空轨迹、事件顺序颠倒）。
4. 更新 `capabilities.md` 的规则表、误报条件和覆盖矩阵。

新增一类错误时，先确认这类判断需要什么输入。现有事件表达不了的，先扩展事件契约，再写规则；不要在规则里解析原始日志。

## 定位算法

1. findings 按 `(step, -confidence)` 排序，稳定排序保留注册顺序；
2. 最早一条作为 `first_error`；
3. 同一 step 出现不同 `category` → `candidate`（两个规则都指向同一处，无法区分谁是首错）；
4. 最早一条 `confidence < 0.7` → `candidate`；
5. 其余为 `localized`；
6. `status != localized`，或首错类别属于 `verification_hack`、`requirement_misunderstanding`、`incomplete_change`，置 `requires_adjudication = true`。

规则层不实现 LLM 或人工审核。下游拿 `Report.to_dict()`，只对 `requires_adjudication` 为真的记录调用模型/人工，输入是 `evidence` 指向的步骤和原始上下文。

## 失败处理

规则异常不吞。批量归因时由调用方决定跳过、重试还是中断：在没有真实数据校准前，静默失败比崩溃更难发现。

## 测试

```
python3 -m pytest -q
```

`pyproject.toml` 设置了 `pythonpath = ["src"]`，不需要安装即可运行。fixture 在 `tests/fixtures/traces/`，逐条断言 `status`、首错规则、首错步骤和 `requires_adjudication`。fixture 是手工构造的，验证的是规则逻辑，不代表真实轨迹上的精度。
