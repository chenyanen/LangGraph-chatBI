# IQS - 智能问数系统 (Intelligent Query System)

基于 LangGraph 的 ChatBI 系统，支持自然语言查询数据库表，自动生成 SQL 并返回表格/图表结果。

## 技术栈

- **后端**: Python 3.12 + FastAPI + LangGraph + LangChain
- **前端**: Vue 3 + Vite + Element Plus + ECharts
- **数据库**: MySQL 8.0 + Redis 7 + Neo4j 5
- **NLP**: jieba 分词 + bge-m3 向量检索 + NER / LLM 实体提取
- **部署**: Docker Compose

## 项目结构

```
├── config/settings.py              # 配置管理（支持 .env）
├── prompts/                        # Prompt 模板文件
│   ├── query_rewrite.txt           # 多轮对话改写
│   ├── intent_classifier.txt       # 意图分类
│   ├── sub_query_decompose.txt     # 子问题拆解
│   ├── sql_generation.txt          # SQL 生成（核心）
│   ├── summary_chart.txt           # 摘要与图表
│   ├── corpus_training.txt         # 语料训练
│   ├── ner_system.txt              # NER 系统提示
│   └── ner_user.txt                # NER 用户提示
├── data/
│   ├── ddl/                        # DDL 定义文件
│   ├── doc/                        # 业务文档
│   ├── sql_pairs/                  # SQL 模板对
│   ├── metrics/                    # 指标定义（基础 + 复合）
│   ├── metrics_example/            # 指标示例
│   └── example/                    # 示例文件
├── src/
│   ├── api/                        # FastAPI 入口
│   ├── api/admin_router.py         # 管理后台 API
│   ├── graph.py                    # LangGraph 工作流
│   ├── models/schemas.py           # 数据模型
│   ├── nodes/                      # 工作流节点
│   │   ├── query_rewrite.py        # 问题改写
│   │   ├── intent_classifier.py    # 意图分类
│   │   ├── entity_extraction.py    # 实体提取
│   │   ├── sub_query_decompose.py  # 子问题拆解
│   │   ├── sub_query_processor.py  # SQL 生成 + 执行
│   │   ├── summary.py              # 结果摘要
│   │   ├── render_output.py        # 输出渲染
│   │   ├── knowledge_retrieval.py  # 知识检索
│   │   ├── session_history.py      # 会话历史
│   │   ├── sql_assemble.py         # SQL 组装（模板匹配）
│   │   └── sql_execution.py        # SQL 执行
│   └── services/                   # 业务服务层
│       ├── llm_service.py          # LLM 调用封装
│       ├── knowledge_service.py    # 知识检索
│       ├── graph_retrieval_service.py  # 图谱检索
│       ├── entity_extraction_service.py # 实体提取
│       ├── metric_service.py       # 指标检索
│       ├── sql_pair_service.py     # SQL 模板对管理
│       ├── history_service.py      # 查询历史
│       ├── embedding_service.py    # Embedding 服务
│       ├── graph_manage_service.py # 知识图谱管理
│       └── ...
├── frontend/                       # Vue 3 前端
├── Dockerfile                      # 多阶段构建
├── docker-compose.yml              # 容器编排
├── docker-compose.prod.yml         # 生产环境容器编排
├── LICENSE                         # MIT 许可证
└── run.py                          # 启动入口
```

## 快速开始

### 方式一：Docker Compose（推荐）

**前置要求**: Docker 20+、Docker Compose v2

```bash
# 1. 进入项目目录
cd chatbi

# 2. 配置环境变量（可选，已有默认值）
cp .env.example .env
# 编辑 .env 修改 LLM 地址、数据库密码等

# 3. 启动所有服务
docker compose up --build

# 4. 访问
# 聊天界面:  http://localhost:8080
# 管理后台:  http://localhost:8080/admin/knowledge
```

首次启动时 MySQL 会自动执行 `docker/mysql/init/` 下的建表脚本。

停止服务:
```bash
docker compose down
```

停止并清除数据:
```bash
docker compose down -v
```

### 方式二：本地开发

**前置要求**: Python 3.12+、Node.js 20+、MySQL 8.0、Redis 7

#### 1. 准备数据库

```bash
# 创建数据库
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS chatbi DEFAULT CHARSET utf8mb4;"

# 导入表结构
mysql -u root -p chatbi < docker/mysql/init/01-init-tables.sql
```

#### 2. 配置环境变量

```bash
cd chatbi
cp .env.example .env
```

编辑 `.env`:
```ini
# LLM
LLM_BASE_URL=https://api.example.com/v1
LLM_MODEL=your-model-name
LLM_API_KEY=your_api_key_here
LLM_TIMEOUT=600

# Embedding
EMBEDDING_BASE_URL=http://localhost:11434
EMBEDDING_MODEL=bge-m3

# MySQL
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=root
MYSQL_DATABASE=chatbi

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=neo4j123456

# 实体提取模式: auto / robert-ner / llm
ENTITY_EXTRACTION_MODE=llm

# Embedding 模式: robert-ner / api / ollama
EMBEDDING_MODE=ollama

# 示例问题（JSON 数组）
EXAMPLE_QUERIES='[]'
```

#### 3. 启动后端

```bash
# 安装依赖
pip install -e .

# 启动服务（默认 8080 端口）
python run.py
```

后端启动后:
- API 服务: http://localhost:8080
- 健康检查: http://localhost:8080/health

#### 4. 启动前端（开发模式）

```bash
cd chatbi/frontend
npm install
npm run dev
```

前端开发服务器: http://localhost:3000（已配置代理转发到后端 8080）

#### 5. 前端构建（生产部署）

```bash
cd chatbi/frontend
npm run build
```

构建产物输出到 `frontend/dist/`，后端会自动提供静态文件服务。

## 功能说明

### 聊天界面 (`/`)

- 输入自然语言问题，系统自动:
  1. **改写问题** - 结合上下文理解多轮对话
  2. **意图分类** - 判断业务场景类型
  3. **实体提取** - 识别关键实体信息
  4. **子问题拆解** - 复杂问题分解为多个查询
  5. **知识检索** - 图谱检索 + DDL + SQL 模板 + 业务文档
  6. **SQL 生成** - 基于知识生成 SQL，支持模板匹配优先
  7. **SQL 执行** - 执行查询并自动重试错误（最多 3 次）
  8. **结果展示** - 表格、折线图、饼图、柱状图

### 管理后台

| 路径 | 功能 |
|------|------|
| `/admin/knowledge` | 知识库管理 - DDL 表结构、SQL 模板对、业务文档的增删改查，图谱同步 |
| `/admin/metrics` | 指标管理 - 基础指标和复合指标的管理，支持自动生成 |
| `/admin/prompts` | Prompt 模板 - 查看和编辑各阶段的 Prompt 文件 |
| `/admin/history` | 查询历史 - 查看历史查询记录、SQL、执行状态、耗时 |
| `/admin/config` | 系统配置 - LLM/MySQL/Redis/Neo4j 连接配置与测试 |

## API 接口

Swagger 文档: http://localhost:8080/docs

### 查询接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/query` | 全流程查询（SQL 生成 + 执行 + 摘要） |
| POST | `/sql/generate` | 仅生成 SQL，不执行 |
| GET | `/health` | 健康检查 |
| GET | `/config/example-queries` | 获取示例问题 |

## LangGraph 工作流

```
用户问题 → 加载历史 → 问题改写 → 意图分类 → 实体提取
→ 子问题拆解 → 并行处理子问题（知识检索 + SQL生成 + 执行）
→ 合并结果 → 生成摘要 + 图表建议 → 渲染输出 → 保存历史
```

## 构建项目
1. 修改参数，包括大模型、数据库等参数；
2. 该项目初始化只需要导入所有的数据库表的ddl文件（即创表语句）；
3. 点击“生成全部文档” -> 业务文档 ；
4. 点击“同步到Neo4j”，可构建业务图谱；
5. 进行问询。
![系统配置](./images/系统配置.png)
![知识库管理](./images/知识库管理.png)
![问询](./images/问询.png)


## 贡献指南

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'feat: 新功能描述'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 打开 Pull Request

### 提交规范

- `feat: 新功能`
- `fix: 修复bug`
- `docs: 文档更新`
- `style: 代码格式调整`
- `refactor: 重构`
- `test: 测试相关`
- `chore: 构建/工具链更新`

## 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情。
