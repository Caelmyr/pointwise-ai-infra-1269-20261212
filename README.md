# Rollerbench 校辊工作台

## 本机 Python 3.11

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests
python3 -m rollerbench demo
python3 -m rollerbench handover
python3 -m rollerbench bench --pairs 512 --repeats 9 --width 63
python3 -m rollerbench fuzz --rounds 12
```

`demo` 在独立临时账本中录入一件居中样件，先校验往返行程，再生成零位卡并在重新打开账本后读回。`handover` 用一套固定证据走完“更正前 → 更高修订更正 → 交接 → 读回 → 已审目标 → 待执行卡跨更正并重启”的对照，输出精确分数与凭据。`bench` 在空账本依次写入测量、见证和摘要，给出有效测量行吞吐、各次延迟、P95 和分开测量的 Python 分配峰值。`fuzz` 重排同样的数据与输运微批并检查重传一致性。

## 录入与读回

```sh
python3 -m rollerbench --db /tmp/roller.sqlite install --file examples/install.json
python3 -m rollerbench --db /tmp/roller.sqlite capture --file examples/capture.json
python3 -m rollerbench --db /tmp/roller.sqlite witness --file examples/witness.json
python3 -m rollerbench --db /tmp/roller.sqlite summarize --json '{"station":"S","window":"R10"}'
python3 -m rollerbench --db /tmp/roller.sqlite serve --port 25170
```

另开一个终端，浏览器或 `curl http://127.0.0.1:25170/healthz` 检查本机服务。`/routes` 列出业务操作和字段。HTTP 的业务请求和 CLI 使用同样的 JSON 字段。

## 交接链

摘要只纳入“两面同读头、当前见证都 `verified`”的判读对，目标 `demand` 是各对偏心 `(mark-back)/2` 的精确平均。

```sh
# 出交接卡：绝对目标由当前证据决定，执行只走相对动作
python3 -m rollerbench --db /tmp/roller.sqlite report-card \
  --json '{"station":"S","bay":"east","card":"job","report":"<摘要编号>"}'
python3 -m rollerbench --db /tmp/roller.sqlite execute --json '{"station":"S","card":"job"}'
python3 -m rollerbench --db /tmp/roller.sqlite readback --json '{"station":"S","bay":"east"}'
```

同一架位卡若在执行前遇到证据更正或被其他卡推进，执行返回 409 且不确认、不移动、不记停台；更正后可重新出卡。旧的相对卡 `manual-card` 与已确认回执保持原义。

已审目标可脱离摘要独立出卡，显式绑定工位和滚筒：

```sh
python3 -m rollerbench --db /tmp/roller.sqlite approved-card \
  --json '{"station":"S","bay":"east","card":"audit","target":3,"approval":"lead"}'
```

## 两进程与重启

```sh
D=$(mktemp -d)/handover.sqlite
python3 -m rollerbench prepare-only --db "$D"   # 进程一：采集、出摘要、出卡
python3 -m rollerbench execute-twice --db "$D"  # 进程二：执行并原样重试同一卡号
```

`execute-twice` 输出两次回执是否相同、实际读回与停台，验证重启后对同一已确认请求重试不会重复动作或加算停台。

- [输入与接口](docs/SPEC.md)
- [账本与设备模型](docs/DESIGN.md)

## 可选 Docker

```sh
docker compose up --build
```

宿主地址 `127.0.0.1:25170`，账本保存在 Compose 卷 `rack-state`。
