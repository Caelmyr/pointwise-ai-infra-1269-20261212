# 校辊台接入说明

所有操作返回一个 JSON 值。CLI 参数 `--file` 接收 UTF-8 JSON 文件，`--json` 接收内联 JSON。HTTP 的路径为 `/v1/<操作>`。POST 接收 `application/json`。查询操作也接受带等价字段的 GET。进程以退出码 2 表示输入错误，HTTP 对格式问题返回 400，对不存在的资源返回 404，对状态冲突返回 409。单据和窗口标识限 64 位 ASCII 字母、数字、点、下划线和连字符，首位用字母或数字。

| 操作 | 请求字段 | 用途 |
|---|---|---|
| `install` | `raw` | 一次登记工作台、读头、见证员、行程和固定档距 |
| `stations` | 无 | 读回登记配置 |
| `limits` | `name,position` | 读当前刻度可用相对行程 |
| `capture` | `station,window,blocks` | 收取带输运掩码的正反面扫描 |
| `reading` | `station,window,pair,face` | 查指定扫描槽 |
| `inventory` | `station,window` | 查看读头覆盖和未完成的判读对 |
| `witness` | `station,window,raw` | 接收见证单数组 |
| `coverage` | `station,window` | 查最新见证与扫描的匹配状态 |
| `timeline` | `station,window,pair` | 查看见证修订历史 |
| `summarize` | `station,window` | 保存当前台面摘要并返回摘要编号 |
| `report` | `key` | 按摘要编号读回历史摘要 |
| `reports` | `station,window` | 查窗口已存摘要 |
| `outliers` | `station,window,count` | 查偏离台面均值的原始扫描，最多 100 条 |
| `mount` | `station,bay,serial` | 登记零位架件，重复登记保留当前刻度 |
| `readback` | `station,bay` | 读回物理架位 |
| `locate` | `station,serial` | 按滚筒查架位 |
| `rack` | `station` | 查所有架位及累计停台 |
| `manual-card` | `station,bay,card,delta` | 准备有符号相对动作卡 |
| `report-card` | `station,bay,card,report` | 从此站滚筒的已存摘要中出卡 |
| `execute` | `station,card` | 触发控制器，返回并保存回执 |
| `card` | `station,card` | 查卡及执行回执 |
| `cards` | `station,bay` | 查架位全部动作卡 |
| `events` | `station`，可选 `after,limit` | 查询交易账，返回下一页游标 |
| `integrity` | 无 | 执行本机持久存储检查 |

`window` 在这套台账中使用所测滚筒的序列号，`pair` 标识窗口中的一次换面。每个扫描块最多 64 个输运槽。`valid` 若存在，必须与 `rows` 等长且每项为布尔值，未启用槽可放任意占位。读数为整数刻度，`face` 为 `mark` 或 `back`。见证单记录 `pair,face,revision,decision,observer`。`decision` 为 `verified`、`loose` 或 `unreadable`。同一槽和修订号的重发须原样，观察者也属于内容。见证可以先于原始扫描到达。

行程以零点对称。`step` 是固定档距，`tolerance` 是工单约定的公差。`delta` 是从动作开始所在的刻度加上的有符号整数，必须落在档距上。非零动作记录工位约定的停台分钟数，零动作保持原刻度并返回核对凭据。已确认的卡按原回执重放，卡号和原请求一起使用。

### 班组复核视图

- `preview` 接 `name,position,deltas`，按顺序试走相对行程，仅返回可达的前缀和第一处越界。使用 POST 或 CLI 传入动作数组。`detent-range` 接 `name,position,minimum,maximum`，求整数范围里的可用机械档位。
- `export-scans` 接 `station,window`，可选 `after,limit,head`。分页保留完整的判读对。读头筛选命中一面时，另一面仍随对返回。
- `witness-diff` 接 `station,window,first,last`，给出两个修订上限之间的见证变化。`unreviewed` 接 `station,window` 并列出无见证的扫描槽。
- `chart` 接 `station,window,width`，按有符号区间展示原始读数。`compare-reports` 接 `baseline,current` 两张同站同件报告的编号，显示归档原始统计的变化。
- `history` 接 `station,bay` 及可选 `cursor,limit`，返回实际运动分页。`reconcile` 接 `station,bay`，从首次装架到当前刻度核对位移、停台和版本。
- `queue` 接 `station,bay` 及可选 `after,limit`，列出卡号有序的待执行卡。`verify-receipt` 接 `station,card`，核对确认回执是否能找到对应的架位运动事件。
