# Rollerbench 校辊工作台

## 本机 Python 3.11

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests
python3 -m rollerbench demo
python3 -m rollerbench bench --pairs 512 --repeats 9 --width 63
python3 -m rollerbench fuzz --rounds 12
```

`demo` 在独立临时账本中录入一件居中样件，先校验往返行程，再生成零位卡并在重新打开账本后读回。`bench` 在空账本依次写入测量、见证和摘要，给出有效测量行吞吐、各次延迟、P95 和分开测量的 Python 分配峰值。`fuzz` 重排同样的数据与输运微批并检查重传一致性。

## 录入与读回

```sh
python3 -m rollerbench --db /tmp/roller.sqlite install --file examples/install.json
python3 -m rollerbench --db /tmp/roller.sqlite capture --file examples/capture.json
python3 -m rollerbench --db /tmp/roller.sqlite witness --file examples/witness.json
python3 -m rollerbench --db /tmp/roller.sqlite summarize --json '{"station":"S","window":"R10"}'
python3 -m rollerbench --db /tmp/roller.sqlite serve --port 25170
```

另开一个终端，浏览器或 `curl http://127.0.0.1:25170/healthz` 检查本机服务。`/routes` 列出业务操作和字段。HTTP 的业务请求和 CLI 使用同样的 JSON 字段。

- [输入与接口](docs/SPEC.md)
- [账本与设备模型](docs/DESIGN.md)

## 可选 Docker

```sh
docker compose up --build
```

宿主地址 `127.0.0.1:25170`，账本保存在 Compose 卷 `rack-state`。
