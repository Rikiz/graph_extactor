# Multi-Repo Code Graph

一个面向真实工程场景的“多仓代码图构建 + 跨仓调用分析系统”。

它把 `backend`、`gateway`、`frontend` 三类仓库统一写入同一个 Neo4j 数据库，并严格分成两个阶段执行：

1. 阶段 1：单仓图构建
2. 阶段 2：跨仓关系分析

整个系统坚持以下原则：

- 单数据库，使用 `repo` 属性隔离仓库
- 节点和关系全部幂等写入，统一使用 `MERGE`
- 阶段 1 绝不建立跨仓关系
- 阶段 2 只基于已存在节点建关系，不创建新节点
- 不确定的关系降级为 `candidate`，不强行做高置信度匹配

## 适用场景

- 前后端分仓、接口定义分仓的系统调用追踪
- API 网关到后端服务的路由映射梳理
- 前端 URL 调用、网关 Swagger/OpenAPI、后端 Spring Controller 的跨仓连通性分析
- 做接口治理、影响面分析、变更追踪、代码审计前的知识图谱底座

## 支持的仓库类型

### `backend`
- 语言：Java
- 重点识别 Spring MVC Controller
- 支持注解：
  - `@RestController`
  - `@Controller`
  - `@RequestMapping`
  - `@GetMapping`
  - `@PostMapping`
  - `@PutMapping`
  - `@DeleteMapping`
  - `@PatchMapping`

### `gateway`
- 文件类型：`yaml` / `yml` / `json`
- 支持：
  - Swagger 2.0
  - OpenAPI 3.x

### `frontend`
- 文件类型：`ts` / `tsx` / `json`
- 支持提取：
  - `fetch(...)`
  - `axios.get/post/...`
  - `axios({ url, method })`
  - `request({ url, method })`
  - `axios(cfg)` / `request(cfg)` 形式的配置变量调用
  - 字符串 URL
  - 模板字符串 URL
  - 同文件简单常量/函数返回值求值
  - JSON mapping 规则

## 图模型

### 节点

- `BackendApi`
- `GatewayRoute`
- `FrontendUrl`
- `MappingRule`
- `File`

所有节点都带有：

- `repo`

### 唯一键

- `BackendApi(method, full_path, repo)`
- `GatewayRoute(method, full_path, repo)`
- `FrontendUrl(raw_url, file_path, repo)`
- `MappingRule(uri, method, repo)`
- `File(file_path, repo)`

### 关系

阶段 1：

- `(:File)-[:DEFINES]->(:BackendApi)`
- `(:File)-[:DEFINES]->(:GatewayRoute)`
- `(:File)-[:DEFINES]->(:FrontendUrl)`
- `(:File)-[:DEFINES]->(:MappingRule)`

阶段 2：

- `(:FrontendUrl)-[:CALLS {match_type, confidence}]->(:GatewayRoute)`
- `(:GatewayRoute)-[:ROUTES_TO {match_type, confidence}]->(:BackendApi)`
- `(:FrontendUrl)-[:USES_MAPPING {match_type, confidence}]->(:MappingRule)`
- `(:MappingRule)-[:MAPS_TO {match_type, confidence}]->(:GatewayRoute)`

## 匹配策略

跨仓分析按置信度从高到低执行：

1. 精确匹配
2. 归一化匹配
3. JSON mapping 优先匹配
4. `candidate` 候选匹配

### 路径归一化规则

- 去掉 query string 和 fragment
- 去掉 scheme 和 host
- 合并重复 `/`
- 保留统一前导 `/`
- 去掉尾部 `/`
- 变量统一归一化：
  - `:id`
  - `${id}`
  - `{id}`
  - `{id:\d+}`
  - 统一为 `{var}`
- 生成去前缀候选集，用于 `/proxy/api/x` 与 `/api/x` 这类情况

### 置信度约定

- `exact`: `1.0`
- `normalized`: `0.85`
- `normalized_prefix_stripped`: `0.70`
- `mapping_uri_exact`: `0.95`
- `mapping_target_exact`: `0.98`
- `mapping_derived`: 取依赖链上最低置信度
- `candidate`: `0.35 ~ 0.60`

特别说明：

- 当前端 method 不确定时，不会再升格为高置信度 `CALLS`
- 显式 method 冲突时，不会因为 `targetService` 存在而强行建立关系

## 项目结构

```text
src/code_graph/
  app.py             # 高层应用服务，一次性串起构建和分析
  cli.py             # CLI 入口
  config.py          # 环境配置与默认路径
  graph_builder.py   # 阶段1：单仓图构建
  matcher.py         # 阶段2：跨仓匹配逻辑
  models.py          # 图节点/关系数据模型
  neo4j_writer.py    # Neo4j 读写与约束创建
  repo_manager.py    # Repo Group 管理与 analyze_group
  utils.py           # 路径归一化、扫描与通用工具
  parsers/
    java_parser.py
    json_parser.py
    ts_parser.py
    yaml_parser.py
tests/
```

## 安装

### 1. 克隆代码

```bash
git clone https://github.com/Rikiz/graph_extactor.git
cd graph_extactor
```

### 2. 安装依赖

推荐使用虚拟环境：

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Windows PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

如果 PowerShell 提示脚本执行被禁用，可先执行一次：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 3. 配置 Neo4j

项目现在支持两种配置方式：

1. 直接设置环境变量
2. 在运行目录放置 `.env` 文件，程序自动加载

最推荐的做法是直接使用 `.env`。

复制模板：

```bash
cp .env.example .env
```

`.env` 示例：

```dotenv
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password
NEO4J_DATABASE=neo4j
```

说明：

- CLI 默认会自动查找当前目录及上级目录中的 `.env`
- 也可以显式指定：`--env-file /path/to/.env`
- 系统环境变量优先级高于 `.env`
- 本项目不会自动启动 Neo4j，只负责连接并写入已有实例

如果你不想用 `.env`，也可以直接设置环境变量。

Linux / macOS:

```bash
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=your-password
export NEO4J_DATABASE=neo4j
```

Windows PowerShell:

```powershell
$env:NEO4J_URI="bolt://localhost:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="your-password"
$env:NEO4J_DATABASE="neo4j"
```

Windows CMD:

```cmd
set NEO4J_URI=bolt://localhost:7687
set NEO4J_USER=neo4j
set NEO4J_PASSWORD=your-password
set NEO4J_DATABASE=neo4j
```

Neo4j 服务要求：

- 建议使用 Neo4j 5.x
- Bolt 连接默认类似 `bolt://localhost:7687`
- 浏览器控制台通常是 `http://localhost:7474`

### 4. 启动 Neo4j 的常见方式

#### 方式 A：Neo4j Desktop

- 安装 Neo4j Desktop
- 新建一个本地 DBMS
- 启动数据库
- 记录用户名、密码、Bolt 地址

#### 方式 B：Docker

```bash
docker run \
  --name code-graph-neo4j \
  -p 7474:7474 \
  -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/your-password \
  -d neo4j:5
```

第一次启动后：

- `NEO4J_URI=bolt://localhost:7687`
- `NEO4J_USER=neo4j`
- `NEO4J_PASSWORD=your-password`

## 快速开始

假设你已经有 3 个仓库：

- `/data/repos/backend`
- `/data/repos/gateway`
- `/data/repos/frontend`

### 快速开始：Linux / macOS

```bash
git clone https://github.com/Rikiz/graph_extactor.git
cd graph_extactor

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env
# 编辑 .env，填入真实 Neo4j 连接信息

code-graph build-all \
  --backend-repo-path /data/repos/backend \
  --gateway-repo-path /data/repos/gateway \
  --frontend-repo-path /data/repos/frontend \
  --group-name default_group
```

### 快速开始：Windows PowerShell

```powershell
git clone https://github.com/Rikiz/graph_extactor.git
cd graph_extactor

py -3 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

Copy-Item .env.example .env
# 编辑 .env，填入真实 Neo4j 连接信息

code-graph build-all `
  --backend-repo-path D:\repos\backend `
  --gateway-repo-path D:\repos\gateway `
  --frontend-repo-path D:\repos\frontend `
  --group-name default_group
```

## 使用方式

### 运行前提

执行任意命令前，请确认：

- Neo4j 已经启动
- `.env` 或环境变量已配置
- `backend/gateway/frontend` 路径都可访问

### 常见运行模式

#### 模式 1：一条命令完成三仓构图和跨仓分析

最推荐，适合首次构图或批量重建：

```bash
code-graph build-all \
  --backend-repo-path /path/to/backend \
  --gateway-repo-path /path/to/gateway \
  --frontend-repo-path /path/to/frontend \
  --group-name default_group
```

输出包含：

- backend 构图统计
- gateway 构图统计
- frontend 构图统计
- 跨仓关系分析统计

#### 模式 2：分两阶段执行

先分别构图：

```bash
code-graph build-repo --repo-name backend --repo-type backend --repo-path /path/to/backend
code-graph build-repo --repo-name gateway --repo-type gateway --repo-path /path/to/gateway
code-graph build-repo --repo-name frontend --repo-type frontend --repo-path /path/to/frontend
```

然后创建分组：

```bash
code-graph create-group --name default_group --repos frontend,gateway,backend
```

最后单独做跨仓分析：

```bash
code-graph analyze-group --name default_group
```

这更适合：

- 单独调试某一个 repo 的解析效果
- 阶段 1 和阶段 2 分开跑
- 需要重复执行 `analyze-group` 观察匹配规则变化

### 指定自定义 `.env`

如果配置文件不在当前目录，可以显式传入：

```bash
code-graph --env-file /secure/path/neo4j.env build-all \
  --backend-repo-path /path/to/backend \
  --gateway-repo-path /path/to/gateway \
  --frontend-repo-path /path/to/frontend
```

### 指定自定义 group registry 文件

默认 group registry 存在当前工作目录下的 `.repo_groups.json`。

如果你想把它放到固定位置：

```bash
code-graph --registry-path /data/config/repo-groups.json create-group \
  --name prod_group \
  --repos frontend,gateway,backend
```

后续分析也要用同一个 `--registry-path`：

```bash
code-graph --registry-path /data/config/repo-groups.json analyze-group --name prod_group
```

### 使用 Python API

适合嵌入你自己的调度脚本、ETL 或平台服务。

```python
from pathlib import Path
from code_graph.app import CodeGraphApplication

with CodeGraphApplication(env_file=Path(".env")) as app:
    app.build_repo("backend", "/path/to/backend", "backend")
    app.build_repo("gateway", "/path/to/gateway", "gateway")
    app.build_repo("frontend", "/path/to/frontend", "frontend")
    app.create_group("default_group", ["frontend", "gateway", "backend"])
    result = app.analyze_group("default_group")
    print(result)
```
### 查看帮助

```bash
code-graph --help
```

如果未安装为可执行脚本，也可以：

```bash
python -m code_graph --help
```

## 输出示例

`build-repo` 返回：

```json
{
  "BackendApi": 12,
  "FrontendUrl": 0,
  "GatewayRoute": 0,
  "MappingRule": 0,
  "defines_relations": 12,
  "entity_nodes": 12,
  "file_nodes": 4,
  "files_scanned": 4
}
```

`analyze-group` 返回：

```json
{
  "calls": 18,
  "group": "default_group",
  "maps_to": 9,
  "relations_created": 35,
  "repos": ["frontend", "gateway", "backend"],
  "routes_to": 8,
  "uses_mapping": 9
}
```

## 当前能力边界

这是一个可运行、可扩展的 v1，不是玩具 demo，但也明确保持了保守边界：

- Java 目前聚焦 Spring MVC 风格注解，不覆盖 JAX-RS
- TypeScript 只做同文件、单层静态求值，不做复杂跨文件数据流分析
- JSON mapping 会递归找包含 `uri` 的对象，不做业务语义识别
- Gateway 只从 `paths` 和 `basePath/servers.url` 建路由，不从 `operationId` 反推
- 候选关系会保留，但不会冒充高置信度结果

## 质量保证

项目内置测试覆盖了：

- 单仓构建幂等性
- 阶段边界检查
- Java / YAML / TS / JSON 解析
- 精确匹配、归一化匹配、mapping 推导
- method 缺失时的 `candidate` 降级
- `targetService` 候选关系的 method 冲突控制
- TS 配置变量调用识别

运行测试：

```bash
pytest -q
```

## Neo4j 查询示例

查前端到后端的完整链路：

```cypher
MATCH (f:FrontendUrl)-[c:CALLS]->(g:GatewayRoute)-[r:ROUTES_TO]->(b:BackendApi)
RETURN f.raw_url, c.match_type, c.confidence, g.full_path, b.full_path, r.match_type, r.confidence
ORDER BY c.confidence DESC, r.confidence DESC
```

查 mapping 参与的路由：

```cypher
MATCH (f:FrontendUrl)-[:USES_MAPPING]->(m:MappingRule)-[:MAPS_TO]->(g:GatewayRoute)
RETURN f.raw_url, m.uri, m.target_uri, g.method, g.full_path
ORDER BY g.full_path
```

## 后续建议

如果你继续往生产级方向推进，建议下一步补：

- 真实 Neo4j 集成测试
- 更强的 Java AST 解析
- TypeScript AST 级别解析器
- 多服务 repo 配置化支持
- 结果导出与可视化查询模板
