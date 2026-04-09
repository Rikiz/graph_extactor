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

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 3. 配置 Neo4j

复制环境变量：

```bash
cp .env.example .env
```

然后设置：

```bash
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=your-password
export NEO4J_DATABASE=neo4j
```

说明：

- 本项目默认不会自己启动 Neo4j
- 你需要先确保 Neo4j 可连接
- 建议使用 Neo4j 5.x

## 使用方式

### 方式 1：Python API

```python
from code_graph.app import CodeGraphApplication

with CodeGraphApplication() as app:
    app.build_repo("backend", "/path/to/backend", "backend")
    app.build_repo("gateway", "/path/to/gateway", "gateway")
    app.build_repo("frontend", "/path/to/frontend", "frontend")
    app.create_group("default_group", ["frontend", "gateway", "backend"])
    result = app.analyze_group("default_group")
    print(result)
```

### 方式 2：CLI

安装后可直接用：

```bash
code-graph --help
```

也可以：

```bash
python -m code_graph --help
```

### 构建单仓图

```bash
code-graph build-repo \
  --repo-name backend \
  --repo-type backend \
  --repo-path /path/to/backend
```

### 创建 Repo Group

```bash
code-graph create-group \
  --name default_group \
  --repos frontend,gateway,backend
```

### 执行跨仓分析

```bash
code-graph analyze-group \
  --name default_group
```

### 一次性构建三仓并分析

```bash
code-graph build-all \
  --backend-repo-path /path/to/backend \
  --gateway-repo-path /path/to/gateway \
  --frontend-repo-path /path/to/frontend \
  --group-name default_group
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
