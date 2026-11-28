# 服务管理

Ferry 的独立 `service/` 管理程序负责后台进程生命周期，可脱离 Service Desk 使用。当前 HTTP 服务提供管理网页、`/health`、模型列表和三类生成端点，详见 [协议支持](protocols.md)；网页通过 [管理 API](management-api.md) 管理提供商、认证、目录、客户端接入和观测记录。登录自启和专用安装更新入口尚未实现。

## 环境与命令

在 Windows 当前用户会话中运行，使用仓库声明的 Python 3.14.10 和 uv 工具链。首次在仓库根执行 `uv sync --locked` 创建项目虚拟环境。网页还需按 [前端开发](frontend.md) 构建 `frontend/dist`；服务启动时存在构建产物即启用同源托管，构建完成后重启服务即可打开网页。管理程序从仓库 `.venv/Scripts/python.exe` 启动后端，不注册全局命令，也不依赖计划任务。

在仓库根目录，通过项目虚拟环境执行：

```powershell
python -m service start --json
python -m service status
python -m service restart --json
python -m service stop --json
```

未激活虚拟环境时可在命令前使用 `uv run --locked`。`status` 默认输出 JSON；生命周期命令使用 `--json` 输出机器可读结果，不加时输出操作说明。诊断写入 stderr，JSON stdout 不混入日志。

所有动作接受 `--host`、`--port`、`--data-dir`。优先级为显式 CLI 参数、对应环境变量、默认值：

| 参数 | 环境变量 | 默认值 |
| --- | --- | --- |
| `--host` | `FERRY_HOST` | `127.0.0.1` |
| `--port` | `FERRY_PORT` | `18083` |
| `--data-dir` | `FERRY_DATA_DIR` | 仓库根 `data/` |

数据目录参数解析为绝对路径；相对路径以命令的当前工作目录为基准。自定义启动后，查询、重启和停止应使用相同的 host、port、data-dir，否则返回配置不匹配警告。改变监听配置前先用原参数停止。默认仅本机访问；当前阶段没有网络访问认证，不应把服务暴露给不受信任的网络。

## 状态与退出码

CLI JSON 包含 `schema_version: 1`、`service: "ferry"`、`state`、`detail`、`pid`、`port`。无进程时 `pid` 为 null。生命周期结果另有匹配的 `action` 与布尔值 `ok`。

| state | 含义 |
| --- | --- |
| `running` | 进程归属、监听端口与健康检查均通过 |
| `stopped` | 没有受管进程或该端口的监听进程 |
| `warning` | 已识别异常，例如操作互斥、配置不匹配、身份不匹配、未知端口占用或受管进程未就绪 |
| `unknown` | 无法可靠查询或完成操作，例如无效运行记录、系统查询失败或启动失败 |

`status` 成功判定状态时退出 0，包括 `warning`；无法查询时返回 `unknown` 并退出 1。生命周期成功须同时满足退出 0、`ok: true` 和预期最终状态：start/restart 为 running，stop 为 stopped。失败退出 1、`ok: false`，应查看 detail 和日志，不能按是否存在 PID 判断成功。命令语法错误由参数解析器报告，退出 2。

重复 start 不创建第二个健康实例，重复 stop 可安全返回 stopped。start 最多等待就绪 45 秒，stop 最多等待优雅退出 30 秒；超时不表示可以直接杀死某个端口上的进程。

## 健康检查

`GET http://127.0.0.1:18083/health` 返回版本 1 JSON：

```json
{
  "schema_version": 1,
  "ok": true,
  "service": "ferry",
  "pid": 12345,
  "port": 18083,
  "detail": "运行中"
}
```

就绪时 HTTP 200，未就绪或关闭中 HTTP 503，始终包含 `Cache-Control: no-store`。处理函数只读取内存，不访问磁盘、数据库或上游；监听建立前和退出后可能直接连接失败。存储初始化失败不会发布健康状态。

## 数据、日志与进程归属

- `data/ferry.sqlite3`：版本化 SQLite 数据库及可能存在的 WAL/SHM 文件。
- `data/runtime/ferry.json`：原子发布的运行记录，包括 PID、创建时间、解释器、启动配置和本次启动的控制事件标识。
- `data/runtime/ferry.lock`：生命周期文件锁。锁随管理进程退出释放，空文件保留不表示仍被锁定。
- `data/logs/ferry-<时间戳>.stdout.log` 与 `.stderr.log`：每次启动独立记录后端日志，停止后保留以便诊断，当前没有自动轮转或保留期清理。

互斥按数据目录生效。管理程序校验 PID、创建时间、完整启动参数、工作目录、解释器和运行配置，不按 PID 或端口单独认领进程。端口检查保守地覆盖该端口的本机 TCP 监听者。归属不明时返回 warning，不接管或终止未知进程。

优雅停止通过每次启动唯一的 Windows 本地会话命名事件通知后端，由 Windows 默认用户令牌 DACL 控制访问；没有 HTTP 停机端点。后端先撤销就绪状态，再由 Uvicorn 关闭并执行 lifespan 资源释放。stop 超时保留运行记录，不强杀；启动失败时仅清理本次启动的进程树。运行记录损坏时保留文件并返回 unknown，需结合日志核实，不应直接删除记录后假定旧进程不存在。

凭据和客户端配置快照使用当前 Windows 用户 DPAPI 加密，数据库不包含其明文；复制数据库到其他用户或机器不保证能解密。运行目录、日志和数据库不进入 Git。

## Service Desk 接入

在 Service Desk 的 `config.json` 中，向 `services` 添加如下配置即可使用通用 service 路径。下列只是配置示例，本阶段没有修改 Service Desk 实际配置：

```json
{
  "id": "ferry",
  "name": "Ferry",
  "type": "service",
  "cwd": "E:/Projects/ferry",
  "python": "E:/Projects/ferry/.venv/Scripts/python.exe",
  "module": "service",
  "port": 18083,
  "url": "http://127.0.0.1:18083",
  "health_url": "http://127.0.0.1:18083/health"
}
```

`url` 打开管理网页，`health_url` 保持轻量 JSON 探测。自定义参数可用 Service Desk 的 `args` 数组或 `env` 对象传入，并相应修改 port、url、health_url。服务 id 必须为 `ferry`，以匹配健康响应。契约来源为 Service Desk 的 `docs/service-integration.md`；接入无需新增 Ferry 专用分支。

## 本阶段验证

使用隔离临时数据目录和空闲端口，直接调用 Service Desk 现有 `managed_command` 完成 start、status、GET /health、restart、stop，并确认后端正常关闭日志、端口释放和运行记录清理。另已验证重复启停、操作锁、未知监听进程不被终止、PID/启动身份不匹配拒绝管理、无效运行记录、CLI 覆盖环境变量、存储初始化失败后的进程清理，以及 SQLite/DPAPI 读写和重开。阶段 3 接入网关后已复跑真实进程启停。未在 Service Desk 图形界面注册实际卡片；生成请求的隔离验证及真实上游验收范围见协议文档。
