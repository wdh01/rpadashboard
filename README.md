# RPA 流程中心（RPA User Dashboard）

给公司内网业务人员使用的 RPA 流程调用门户。后端运行在一台电脑上，业务人员通过浏览器访问；开发/管理员仍然可以在 Prefect 控制台管理 RPA 任务。

## 功能

### 业务端

- 部门账号登录、首次登录强制修改密码
- 流程下拉：只显示分配给该账号的流程
- 执行者下拉：只显示本部门启用的执行者
- 运行参数：文本、下拉选项、数字、日期、是/否；自动带上执行者的业务用户ID，便于流程结束后通知到人
- 一键运行、一键停止
- 当前运行状态：排队中、运行中、取消中、已完成、失败、已取消
- 显示排队/运行耗时、失败原因，支持复制错误信息
- 图文使用说明：富文本、图片、附件下载
- 执行数据查看：按流程查看 MySQL 中的任务明细、步骤进度和错误信息，支持搜索、筛选、排序和 CSV 导出
- 执行数据维护：详情中修改管理员允许修改的字段，列表和详情中删除记录；修改前提示先停止自动化程序
- 刷新页面后能恢复当前运行状态
- Prefect 连接失败、Worker 离线、部署暂停时给出提示
- 同一流程默认只允许一个运行实例，避免重复点击

### 管理端

- Prefect 部署同步与流程添加
- 流程显示名、排序、启用/停用、是否允许并发
- 按账号分配流程可见范围
- 账号管理：新建、编辑、停用、重置密码
- 部门管理
- 执行者管理（按部门，含业务用户ID，用于飞书/企微通知）
- 流程运行参数配置：绑定执行者用户ID、业务输入参数、固定参数、运行标签
- 使用说明富文本编辑、图片上传、附件上传、历史版本恢复
- 运行记录查询、CSV 导出、管理端停止运行
- 执行数据配置：按流程指定 MySQL 数据库/数据表、字段别名、显示范围、搜索筛选、状态值映射和业务端可修改字段
- 审计日志：登录、运行、取消、管理端增删改
- 系统设置：门户名称、公告、记录保留天数
- 系统状态：Prefect 连接、Worker 在线、部署数量

## 技术栈

- 后端：FastAPI + SQLAlchemy + SQLite + httpx + PyMySQL（执行数据查看与受控修改）
- 前端：Vue 3 + Vite + Element Plus + wangEditor
- 任务系统：Prefect 3.x REST API（默认 `http://127.0.0.1:4200/api`）
- 部署：uvicorn 单服务，同时托管前端静态文件

## 目录结构

```
RPAUserDashboard/
├─ backend/
│  ├─ app/                 后端代码
│  ├─ tests/               接口冒烟测试脚本
│  ├─ requirements.txt
│  └─ .env                 本地配置（不要提交到 Git）
├─ frontend/               Vue 前端
│  ├─ src/
│  └─ dist/                构建产物（由 npm run build 生成）
├─ data/                   SQLite、上传文件、备份（运行时生成）
├─ logs/                   日志
├─ scripts/                启动、服务、备份脚本
├─ start.bat               一键启动（自动检查环境/依赖/前端）
└─ README.md
```

## 环境要求

- Windows 10/11 或 Windows Server
- Python 3.12+（本项目在 3.14 上验证）
- Node.js 20+（本项目在 24 上验证）
- 可访问的 Prefect API（默认本机 4200 端口）
- Prefect Worker 正在运行

## 首次安装

在项目根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

构建前端：

```powershell
cd frontend
npm.cmd install
npm.cmd run build
cd ..
```

或直接运行 `.\scripts\build.bat`。

如果 PowerShell 禁止运行 `npm.ps1`，使用 `npm.cmd` 即可。

## 配置

编辑 `backend\.env`，至少确认以下配置：

| 配置 | 说明 |
| --- | --- |
| `PREFECT_API_URL` | Prefect REST API，默认 `http://127.0.0.1:4200/api` |
| `PREFECT_API_KEY` | Prefect 开启鉴权时填写，没有就留空 |
| `PREFECT_UI_URL` | Prefect 控制台地址，管理端跳转用 |
| `PREFECT_WORK_POOL` | 默认工作池，默认 `autoconsole` |
| `HOST` / `PORT` | 服务监听地址，默认 `0.0.0.0:8080` |
| `ADMIN_USERNAME` | 初始管理员用户名，默认 `admin` |
| `ADMIN_PASSWORD` | 初始管理员密码，默认 `admin123456` |
| `RUN_RETENTION_DAYS` | 运行记录默认保留天数 |
| `MAX_IMAGE_MB` | 说明图片大小上限 |
| `MAX_ATTACHMENT_MB` | 附件大小上限 |
| `COOKIE_SECURE` | 使用 HTTPS 时设为 `true` |

> 初始管理员只会在数据库没有管理员时创建。首次登录会强制修改密码。

## 一键启动（推荐）

直接双击项目根目录的 **`start.bat`**，或在项目根目录执行：

```powershell
.\start.bat
```

它会自动完成：

1. 检查 `backend\.env`，不存在则从 `.env.example` 复制
2. 检查 Python 虚拟环境，不存在则创建并安装 `backend\requirements.txt`
3. 检查 `frontend\dist`，不存在则自动执行 `npm install` + `npm run build`
4. 检查 8080 端口是否已被占用
5. 启动后端并自动打开浏览器

可选参数：

```powershell
.\start.bat 8081        # 使用其他端口
set NO_BROWSER=1 && .\start.bat   # 不自动打开浏览器
set KEEP_OPEN=0 && .\start.bat    # 结束后自动关闭窗口（默认窗口不会自己退出）
```

停止：在启动窗口按 `Ctrl+C`。后端停止或启动失败后窗口会保持打开（按任意键关闭），
方便查看报错；若输出被重定向（日志、计划任务等），窗口会一直保持打开，需手动关闭。

如果只想启动后端、不自动检查环境，使用：

```powershell
.\scripts\start.bat
```

或手动：

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

浏览器访问：

- 本机：`http://127.0.0.1:8080`
- 内网同事：`http://<这台电脑的内网IP>:8080`

初始管理员：

- 用户名：`admin`
- 密码：`admin123456`（以 `backend\.env` 为准）

首次登录后按提示修改密码。

## 开发模式

后端：

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8080
```

前端：

```powershell
cd frontend
npm.cmd run dev
```

访问 `http://127.0.0.1:5173`，Vite 会把 `/api` 代理到 `8080`。

## 管理端使用顺序

1. 登录管理员账号。
2. `部门管理`：创建部门。
3. `执行者管理`：给部门添加执行者姓名，并填写业务用户ID（如飞书 user_id）。
4. `流程管理` → `添加流程`：从 Prefect 部署中选择要开放的流程，设置显示名。
5. 进入流程详情：
   - `运行参数`：配置运行时要传给流程的参数，详见下方「运行参数」。
   - `可见账号`：分配哪些账号能看到这个流程。
   - `使用说明`：编辑图文说明、上传附件。
6. `账号管理`：创建部门账号，填写初始密码并分配流程。
7. 把访问地址、用户名、初始密码发给业务人员。

## 执行数据查看与受控修改

业务人员可以在门户中查看 RPA 流程写入 MySQL 的执行明细和步骤进度。查看使用 `SELECT`；修改和删除只在业务端明确操作时执行，并受后台字段配置、流程运行状态检查和审计日志保护。

> 修改/删除需要数据库账号对目标表有 `UPDATE` / `DELETE` 权限。如果换成只读账号，业务端只能查看，不能修改或删除。

### 1. 配置数据库连接

编辑 `backend/.env`：

```text
TASK_DB_HOST=192.168.0.187
TASK_DB_PORT=3306
TASK_DB_USER=rpa
TASK_DB_PASSWORD=<填写实际密码>
TASK_DB_CHARSET=utf8mb4
TASK_DB_CONNECT_TIMEOUT=5
TASK_DB_READ_TIMEOUT=10
TASK_DB_QUERY_TIMEOUT_MS=5000
```

> 当前按要求使用现有 `rpa` 账号。查看需要 `SELECT`；业务端修改/删除需要目标表的 `UPDATE` / `DELETE`。如果只授予 `SELECT`，则只能查看。

### 2. 管理端配置

1. 登录管理端，进入 `执行数据`。
2. 找到流程，点击 `配置`。
3. 选择数据库、数据表、主键字段。
4. 配置字段：
   - 别名：业务端表头和详情显示名称。
   - 列表显示 / 详情显示。
   - 类型：文本、数字、日期、日期时间、标签、长文本、布尔。
   - 可搜索 / 可筛选 / 可排序。
   - 标签类型可设置值映射，例如 `0=未完成`、`1=已完成`。数字字段设置非空值映射后会自动按标签展示。
   - `可修改`：勾选后业务端详情中可编辑该字段；主键字段不可修改。
5. 点击 `预览` 查看前 5 行，确认后 `保存配置`。

一个流程只对应一张表。多个流程可以指向同一张表，各自维护自己的字段配置。

### 3. 业务端查看

业务端顶部点击 `执行数据`：

- 选择流程。
- 按配置的关键字、下拉、日期范围筛选。
- 点击表头排序（管理员开启可排序的字段）。
- 点击行查看详情。
- 点击 `导出 CSV` 导出当前筛选结果，列名为配置的中文别名。
- 详情顶部会提示“修改前请先保证自动化程序处于停止状态！”。
- 详情中点击 `修改` 编辑管理员配置为“可修改”的字段。
- 列表和详情中都可以删除记录，删除后不可恢复。

执行数据页面不依赖 Prefect；Prefect 或 Worker 离线时，只要 MySQL 正常仍可查看。修改/删除前会尝试检查该流程是否有正在运行的实例；如果 Prefect 不可用，页面提示仍然生效，但后端无法强制确认运行状态。

### 4. 注意事项

- MySQL 中的 `datetime` 按数据库本地时间原样展示，不做时区转换。
- 业务端只显示管理员配置的字段，不会 `SELECT *`。
- 表名、字段名保存时通过 `information_schema` 校验，查询值全部参数绑定。
- 单次查询 5 秒超时，最大 100 条/页，CSV 最多导出 10000 条。
- 如果表结构发生变化，管理端点击 `自动生成字段配置` 会补充新增字段，已有字段的别名和显示设置会保留。
- 如果数据库连接失败，业务端显示通用提示，具体错误请在管理端预览或服务日志中查看。
- 已有环境升级后需要补装依赖：`.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`。

## Prefect 运行说明

- 门户中的“流程”对应 Prefect 的 **Deployment**。
- 点击运行会调用 `POST /api/deployments/{id}/create_flow_run`，并把管理端配置的运行参数一起传入。
- Prefect 是队列式执行：提交后通常需要几十秒 Worker 才会接单，因此界面会显示“排队中，等待执行器接单”。
- 点击停止会调用 `POST /api/flow_runs/{id}/set_state`，把状态设为 `CANCELLED`。
- 停止是协作式的：Worker 在线才会真正终止进程。Worker 离线时只能改状态，进程可能继续运行。
- 门户不会删除 Prefect Deployment；删除流程只影响门户展示。

## 运行参数

运行参数用于把业务信息传给 Prefect 流程，例如把执行者的业务用户ID传给流程，让流程结束后给对应的人发飞书/企微通知。

### 参数来源

| 来源 | 说明 |
| --- | --- |
| 业务端填写 | 运行弹窗中填写文本、选择下拉项、数字、日期或是否 |
| 执行者用户ID | 自动取所选执行者在管理端填写的业务用户ID（如飞书 user_id） |
| 执行者姓名 | 自动取所选执行者姓名 |
| 操作账号 | 自动取当前登录账号的显示名称 |
| 固定值 | 后台固定传入，可设置业务端不可见 |

系统参数和固定参数只认服务端数据，业务端提交同名参数会被忽略。

### 配置步骤

1. `执行者管理`：给每位执行者填写「业务用户ID」。
2. 进入流程详情 → `运行参数`：
   - 点击 `添加用户ID参数`：添加 `userId`，来源为「执行者用户ID」。
   - 点击 `新增参数`：添加业务参数，可设置必填、默认值、下拉选项、说明文字。
   - 点击 `从流程读取参数`：按 Prefect 部署的参数 schema 自动生成定义，再调整显示名称。
   - 在「运行标签」中追加标签（例如 `feishu_bot`）；每次运行固定带上 `rpa-portal`。
3. 保存后，业务端点击「运行」会弹出参数表单；执行者未配置用户ID时无法运行需要它的流程。

### 前置条件（重要）

流程函数必须声明这些参数，例如：

```python
@flow
def my_flow(userId: str, material_code: str, warehouse: str | None = None):
    ...
```

门户提交前会检查 Prefect 部署的参数 schema：

- 流程声明了参数：只允许提交已声明的参数，未声明会提示「流程尚未声明以下参数」。
- 流程没有声明任何参数：如果配置了运行参数，运行会被拒绝，避免 Prefect 接受任务后 Worker 因 `unexpected keyword` 失败。

> 参数 schema 是部署元数据，修改流程代码后需要重新部署才会更新；排查方法见「常见问题」。

参数快照会保存在运行记录中，管理端「运行记录」详情和 CSV 导出都能看到。

## 部署为 Windows 服务

### 方式一：NSSM（推荐）

1. 下载 NSSM：<https://nssm.cc/download>，解压后把 `nssm.exe` 加入 PATH。
2. 以管理员身份打开 PowerShell，执行：

```powershell
.\scripts\install_service.bat
```

3. 服务名默认 `RpaPortal`，开机自启。
4. 卸载：

```powershell
nssm remove RpaPortal confirm
```

### 方式二：任务计划程序

以管理员身份执行：

```powershell
.\scripts\install_task.bat
```

会创建开机启动任务 `RpaPortal`，以 SYSTEM 身份运行 `scripts\start.ps1`。

### 内网访问

1. 给这台电脑设置固定 IP 或 DHCP 保留。
2. 放行防火墙入站端口：

```powershell
New-NetFirewallRule -DisplayName "RPA Portal 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow
```

3. 同事访问 `http://<固定IP>:8080`。

> 后端运行在开发机上时，关机、休眠、IP 变化都会导致门户不可用。长期使用建议放到一台常开的内网机器。

## 备份

手动备份：

```powershell
.\scripts\backup.bat
```

备份内容包括：

- SQLite 数据库（通过 SQLite backup API 热备份，避免 WAL 不一致）
- `data/uploads` 上传文件
- `backend\.env` 配置

备份文件保存在 `data\backups\rpa-portal-*.zip`，默认保留 30 天。

建议用任务计划程序每天执行一次备份，并把备份目录同步到另一块磁盘或 NAS。

## 安全说明

- 密码使用 bcrypt 哈希存储。
- 登录使用 HttpOnly + SameSite=Lax 的 Session Cookie。
- 写接口使用 CSRF 双提交 Cookie 校验。
- 登录失败 5 次锁定 5 分钟（可在 `.env` 调整）。
- 部门账号只能访问分配给它的流程，接口层校验，不依赖前端隐藏。
- 上传图片会校验真实图片格式和大小。
- 富文本保存前会做 HTML 消毒，防止 XSS。
- 说明图片和附件下载都需要登录，且校验流程可见性。
- 内网 HTTP 部署时密码是明文传输；如条件允许，建议加 Nginx + HTTPS。

## 常见问题

### 页面显示“执行器离线”

Prefect Worker 没有运行，或工作池名称配置不对。检查：

```powershell
prefect worker start -p autoconsole
```

以及 Prefect 控制台的 Work Pools 页面。

### 点击运行后一直“排队中”

- Worker 是否在线
- Deployment 的 working directory 是否存在
- Prefect 控制台该运行是否有日志

### 点击停止后没有立刻停止

Prefect 取消是协作式的，Worker 需要时间响应。超过 2 分钟未停止，门户会提示联系管理员。

### 流程显示“未同步”

Prefect 中对应的 Deployment 被删除或改名。到 `流程管理` 重新同步，或删除门户流程后重新添加。

### Prefect 部署的 Parameters 为空，门户提示“流程尚未声明以下参数”

Deployment 的参数定义（`parameter_openapi_schema`）是**部署时写入的元数据**，只修改 `pf_main.py` 不会更新已有 Deployment。

- 用 `prefect deploy` 或 `flow.deploy()` 部署时会自动写入。
- 用脚本直接调用 Prefect API 创建/更新部署时，需要同时提交 `parameter_openapi_schema`。
- AutoConsole 已支持在部署前用项目环境读取 flow 参数并写入 schema；更新 Agent 端代码并重启 Agent 后生效。

临时修复：重新部署，或调用 `PATCH /api/deployments/{id}` 写入 schema。

### 数据库在哪里

默认 `data\portal.db`。删除它会在下次启动时重建管理员账号，但会丢失所有配置和运行记录，操作前先备份。

### 忘记管理员密码

在项目根目录执行：

```powershell
.\scripts\reset_admin.bat --password 新密码
```

重置后管理员下次登录需要再次修改密码。

## 接口文档

服务启动后访问：

- Swagger：`http://127.0.0.1:8080/api/docs`
- OpenAPI：`http://127.0.0.1:8080/api/openapi.json`

## 开发测试脚本

`backend/tests/` 下提供了接口测试脚本，需要后端已启动：

- `smoke_api.py`：登录、部门、账号、执行者、流程、说明保存
- `run_cancel_test.py`：提交运行并取消
- `param_test.py`：运行参数、执行者用户ID绑定、未声明参数拦截（不会真正提交运行）
- `permission_test.py`：部门流程隔离
- `upload_test.py`：图片/附件上传、HTML 消毒

这些脚本会写入测试数据。生产库不要直接运行，或在运行后清理数据库。
