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
| `summarize` | `station,window` | 保存当前双面校辊摘要并返回摘要编号；无有效对时拒绝 |
| `coverage-summary` | `station,window` | 查当前可定标的对；无有效对时给出覆盖情况 |
| `report` | `key` | 按摘要编号读回历史摘要 |
| `reports` | `station,window` | 查窗口已存摘要 |
| `outliers` | `station,window,count` | 查偏离台面均值的原始扫描，最多 100 条 |
| `mount` | `station,bay,serial` | 登记零位架件，重复登记保留当前刻度 |
| `readback` | `station,bay` | 读回物理架位 |
| `locate` | `station,serial` | 按滚筒查架位 |
| `rack` | `station` | 查所有架位及累计停台 |
| `manual-card` | `station,bay,card,delta` | 准备有符号相对动作卡 |
| `report-card` | `station,bay,card,report` | 从当前证据的摘要出交接卡，可选 `policy` |
| `approved-card` | `station,bay,card,target,approval` | 用已审绝对刻度独立出交接卡，可选 `policy` |
| `execute` | `station,card` | 触发控制器，返回并保存回执 |
| `card` | `station,card` | 查卡及执行回执 |
| `cards` | `station,bay` | 查架位全部动作卡 |
| `events` | `station`，可选 `after,limit` | 查询交易账，返回下一页游标 |
| `integrity` | 无 | 执行本机持久存储检查 |

`window` 在这套台账中使用所测滚筒的序列号，`pair` 标识窗口中的一次换面。每个扫描块最多 64 个输运槽。`valid` 若存在，必须与 `rows` 等长且每项为布尔值，未启用槽可放任意占位。读数为整数刻度，`face` 为 `mark` 或 `back`。见证单记录 `pair,face,revision,decision,observer`。`decision` 为 `verified`、`loose` 或 `unreadable`。同一槽和修订号的重发须原样，观察者也属于内容。见证可以先于原始扫描到达。

行程以零点对称。`step` 是固定档距，`tolerance` 是工单约定的公差。`delta` 是从动作开始所在的刻度加上的有符号整数，必须落在档距上。非零动作记录工位约定的停台分钟数，零动作保持原刻度并返回核对凭据。已确认的卡按原回执重放，卡号和原请求一起使用。旧的相对卡与旧摘要保持原有含义，可由 `report`、`card`、`events` 原样读回。

## 校辊摘要

一次换面必须同时具备：正反两面都有扫描；同一判读对两面由**同一读头**读取；两面各自的**当前**见证均为 `verified`。只有这样的判读对进入定标，每对等权。

判读值带符号。理想居中检具下，纯滚筒偏心使两面读数互为相反数，纯夹座偏移使两面读数相同。因此对每对记：

- `offset = (mark - back) / 2`：该对的偏心；
- `carrier = (mark + back) / 2`：该趟的夹座位置，逐对记录，全件取其平均为 `carrier` 汇总；
- `demand`：各有效对偏心的平均值，整件交接目标。

`pairs` 逐对给出 `pair,head,positions,witness,carrier,offset`，`witness` 是该面当趟的见证修订。所有小数以精确分数保存（`numerator/denominator`），不在定标前取整。见证更高修订可把某面改为 `loose`/`unreadable`，该对随即退出，`demand` 可能随之改变；旧摘要按编号原样保留。没有任何有效对时不产生摘要，只保留 `coverage-summary` 的覆盖视图。

## 交接

`report-card` 把摘要 `demand` 解释为夹座应处的**绝对刻度**，执行头仍只收相对动作。`approved-card` 用已审目标独立出卡，显式绑定工位与滚筒（`serial`），不依赖摘要，便于在摘要停用时验证交接头；它仍满足同一实物交接合同。

可选 `policy`（缺省 `keep-if-within`）：

- `keep-if-within`：读回已在公差内则零动作保留在架件并签发凭据；否则选最接近目标的合法档位，一次相对移动到位。
- `refit-to-nearest`：总是拆检并调到最接近目标的合法档位。

无法达到公差（最近的合法档位仍超出公差、目标不在档位上或超出行程）时拒绝出卡，若执行时才发现则返回 409，不签发凭据、不移动、不记停台；处置是保留滚筒、复测，或由工单升级公差后重新出卡。

出卡绑定当时的架位版本与滚筒。执行在**同一交易**内用当前证据与当前架位状态复核：证据摘要或目标改变、架位被其他卡推进，均拒绝旧卡，旧卡不得当作有效交付。被拒卡不确认，故同一卡号可在更正后重新出卡；已执行的历史回执与旧卡文档原样可查。

交接回执写明：来源（摘要编号或审批号）、参与定标的对数/目标、实际移动（`before,delta,after,minutes`）、实物读回、残差 `residual`（精确分数）与本次停台；超出公差则不签发。

### 班组复核视图

- `preview` 接 `name,position,deltas`，按顺序试走相对行程，仅返回可达的前缀和第一处越界。使用 POST 或 CLI 传入动作数组。`detent-range` 接 `name,position,minimum,maximum`，求整数范围里的可用机械档位。
- `export-scans` 接 `station,window`，可选 `after,limit,head`。分页保留完整的判读对。读头筛选命中一面时，另一面仍随对返回。
- `witness-diff` 接 `station,window,first,last`，给出两个修订上限之间的见证变化。`unreviewed` 接 `station,window` 并列出无见证的扫描槽。
- `chart` 接 `station,window,width`，按有符号区间展示原始读数。`compare-reports` 接 `baseline,current` 两张同站同件报告的编号，显示归档原始统计的变化。
- `history` 接 `station,bay` 及可选 `cursor,limit`，返回实际运动分页。`reconcile` 接 `station,bay`，从首次装架到当前刻度核对位移、停台和版本。
- `queue` 接 `station,bay` 及可选 `after,limit`，列出卡号有序的待执行卡。`verify-receipt` 接 `station,card`，核对确认回执是否能找到对应的架位运动事件。

## 复跑对照

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
./examples/handover-demo.sh
```

`handover-demo.sh` 用工位 S、滚筒 R17、档距 1、公差 1、拆检停台 2 分钟，判读对 J1 `7/1`、J2 `8/2`、A1 `24/0`：先给出更正前 `demand = 6`、`carrier = 7`，把 A1 背面以修订 2 记为 `loose` 后重出摘要得 `demand = 3`，旧摘要仍可读；历史手工卡已装到刻度 2，摘要交接在公差内零动作保留并给出残差 `1`；另一架件的 `refit-to-nearest` 走一步到刻度 3；已审目标 3 在另一滚筒上独立执行；待执行卡跨越证据更正并重启后被拒、不确认、不移动。脚本第二段用 `prepare-only` 与 `execute-twice` 两个进程共享同一账本，重试返回同一回执、停台不重复累加。
