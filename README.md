<div align="center">

# 智能旅行助手 · Travel Planner

**基于多智能体协作的旅行规划与实时行程核验应用**

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue-3.5-42B883?logo=vue.js&logoColor=white)](https://vuejs.org/)
[![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![License](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE)

输入目的地与日期，自动生成包含景点、餐饮、住宿、交通路线与预算的多日行程。页面打开后结合高德地图与 Open-Meteo 对路线、逐小时降雨和景点预约做实时核验，支持按自然语言要求调整当天行程，并在应用前预览时间、路线与预约余量的变化。

</div>

## 界面预览

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/home.jpg" alt="规划首页" /></td>
    <td width="50%"><img src="docs/screenshots/itinerary.jpg" alt="行程时间轴与路线地图" /></td>
  </tr>
  <tr>
    <td align="center">规划首页：目的地、日期、交通与住宿偏好、预约与补充要求</td>
    <td align="center">行程页：逐时刻时间轴与高德地图双向联动</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/adjust.jpg" alt="降雨与预约约束下的调整方案" /></td>
    <td width="50%"><img src="docs/screenshots/itinerary-rain.jpg" alt="降雨影响提示" /></td>
  </tr>
  <tr>
    <td align="center">调整页：按降雨、预约与可达性筛选可应用方案</td>
    <td align="center">降雨影响：逐小时降雨窗口与户外站点时段重叠提醒</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/day-summary.jpg" alt="当日摘要" /></td>
    <td width="50%"><img src="docs/screenshots/trip-overview.jpg" alt="全程总览" /></td>
  </tr>
  <tr>
    <td align="center">当日摘要：逐小时降雨概率、阈值滑块与花费明细</td>
    <td align="center">全程总览：多日预算构成、天气与每日安排</td>
  </tr>
</table>

## 功能特性

- **多智能体行程生成**：景点检索、酒店推荐、天气查询与行程编排协同工作，生成结构化的每日行程、餐饮、住宿与预算。
- **逐时刻行程时间轴**：累计路段、停留、餐饮与预约等候时间，标注出发、到达、离开、停留与预约余量。
- **实时路线核验**：通过高德路径规划计算每段公交、步行、驾车或骑行的时间、距离与换乘方案，路段可在高德网页查看。
- **逐小时天气与降雨提醒**：使用 Open-Meteo 逐小时降水概率，结合当天户外景点时段给出降雨窗口与提醒阈值。
- **可执行的调整方案**：针对降雨或预约约束检索周边室内备选，支持替换、跳过、移除预约站等方案，并在应用前预览到达时间与预约余量。
- **自然语言调整**：输入一句修改要求（如调整出发时间、替换景点、新增傍晚地点），解析为受限操作并先预览再应用。
- **地图联动与实景配图**：高德地图 JS API 2.0 展示分色路线、站点标记与选中高亮，地图加载失败时自动降级为 SVG 示意；景点配图来自 Wikimedia Commons 并附署名。
- **汇总与导出**：当日摘要、全程预算与天气总览，支持导出文本行程或打印为 PDF；行程与已应用调整保存在浏览器会话中。

## 技术架构

```mermaid
flowchart LR
    U[浏览器 Vue 3 前端] -->|POST /api/trip/plan| P[FastAPI 后端]
    U -->|POST /api/live/trip/analyze| A[实时核算服务]
    U -->|POST /api/live/trip/revise| R[自然语言调整服务]
    P --> M[HelloAgents 多智能体]
    M --> AG[景点 / 住宿 / 天气 / 路线 / 修订智能体]
    M --> LLM[OpenAI 兼容大模型]
    AG --> AMAP[高德地图 API]
    AG --> OM[Open-Meteo 天气]
    A --> AMAP
    A --> OM
    U --> JS[高德 JS API 2.0]
```

| 层次 | 技术选型 |
| --- | --- |
| 前端 | Vue 3 + TypeScript + Vite 6 + Vue Router 4 + Ant Design Vue 4 |
| 地图 | 高德地图 JS API 2.0（失败时降级为 SVG 示意图） |
| 后端 | Python 3.13 + FastAPI + Pydantic v2 + uvicorn |
| 智能体 | HelloAgents 多智能体框架 + OpenAI 兼容大模型接口 |
| 外部服务 | 高德 Web 服务 API、Open-Meteo 逐小时预报、Wikimedia Commons 图片 API |
| 测试 | Python `unittest` + Vue TypeScript 类型检查与 Vite 构建 |

## 快速开始

### 环境要求

| 依赖 | 版本 / 说明 |
| --- | --- |
| Python | 3.13（3.11+ 亦可） |
| Node.js | 20 及以上 |
| uv / uvx | HelloAgents 的部分工具通过 `uvx` 启动，需确保 `uvx` 在 `PATH` 中（`pip install uv`） |
| 高德地图 | 需要一个「Web 服务」Key、一个「Web 端（JS API）」Key 及其安全密钥 |
| 大模型 | 任意 OpenAI 兼容的 Chat Completions 接口（`LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL_ID`） |

### 1. 克隆仓库

```bash
git clone https://github.com/Seafind/Travel-Planner.git
cd Travel-Planner
```

### 2. 配置并启动后端

```bash
cd backend
cp .env.example .env
# 编辑 .env，填入高德与大模型配置
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
```

启动成功后可在 <http://127.0.0.1:8001/docs> 查看接口文档。

### 3. 配置并启动前端

打开另一个终端：

```bash
cd frontend
cp .env.example .env
# 编辑 .env，填入高德 Web 端 JS API Key
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

### 4. 打开应用

访问 <http://127.0.0.1:5173/>，填写目的地、日期与偏好后点击生成即可。开发模式下前端通过 Vite 将 `/api` 代理到 `127.0.0.1:8001`，地图 JS API 的安全密钥由本地代理注入，不会写入前端产物。

## 配置说明

### 后端 `backend/.env`

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `AMAP_API_KEY` | 是 | 高德「Web 服务」Key，用于地点检索、路径规划、周边搜索与地理编码 |
| `AMAP_JS_SECURITY_CODE` | 是 | 高德「Web 端（JS API）」安全密钥，由 Vite 开发代理注入 |
| `LLM_API_KEY` | 是 | 大模型 API Key |
| `LLM_BASE_URL` | 是 | 大模型服务地址（OpenAI 兼容接口） |
| `LLM_MODEL_ID` | 是 | 模型名称 |
| `LLM_TIMEOUT` | 否 | 大模型请求超时秒数，默认 `60` |
| `HOST` / `PORT` | 否 | 后端监听地址与端口，默认 `127.0.0.1` / `8001` |
| `CORS_ORIGINS` | 否 | 允许的前端来源，默认包含 `http://localhost:5173` 与 `http://127.0.0.1:5173` |
| `LOG_LEVEL` | 否 | 日志级别，默认 `INFO` |
| `UNSPLASH_ACCESS_KEY` / `UNSPLASH_SECRET_KEY` | 否 | Unsplash 图片接口凭据，可留空 |

### 前端 `frontend/.env`

| 变量 | 必填 | 说明 |
| --- | --- | --- |
| `VITE_AMAP_WEB_JS_KEY` | 是 | 高德「Web 端（JS API）」Key |
| `VITE_API_BASE_URL` | 否 | 后端地址。开发模式留空即可通过 Vite 代理访问；独立部署时填写后端完整地址 |

## 使用流程

1. 在首页填写目的地、开始与结束日期、出行方式与住宿偏好，可按需添加预约景点、首次出发地点与出发时间、旅行偏好与补充要求。
2. 点击生成后，后端依次完成条件解析、景点与住宿检索、天气查询与行程编排，前端展示四步进度。
3. 进入结果页后按日期切换行程，左侧时间轴与右侧地图双向联动；点击景点可查看详情与实景照片，点击路段可查看路线详情并跳转到高德网页。
4. 在「调整」页输入修改要求，或针对受降雨影响的户外景点查看室内备选、跳过与移除预约站方案，确认后应用。
5. 在「摘要」与「全程」页查看当日天气、降雨阈值、预算与多日安排，并通过右上角导出菜单导出文本行程或打印为 PDF。

## 项目结构

```text
.
├── backend/
│   ├── app/
│   │   ├── agents/            # 景点、住宿、天气、路线、修订智能体与行程编排
│   │   ├── api/
│   │   │   ├── main.py        # FastAPI 入口与路由注册
│   │   │   └── routes/        # 行程、实时核算、景点与地图接口
│   │   ├── models/            # 请求与响应数据模型
│   │   ├── services/          # 路径与天气服务、时间轴核算、调整与校验
│   │   └── config.py          # 配置加载
│   ├── tests/                 # 后端单元测试
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/        # 时间轴、地图、调整、摘要等组件
│   │   ├── services/          # API 封装与请求构造
│   │   ├── styles/            # 全局样式与设计令牌
│   │   ├── types/             # TypeScript 类型定义
│   │   └── views/             # 首页与结果页
│   ├── package.json
│   └── .env.example
├── docs/
│   ├── ARCHITECTURE.md        # 功能、交互与核算规则说明
│   └── screenshots/           # 界面截图
├── .github/workflows/ci.yml   # 持续集成
├── Makefile
└── LICENSE
```

## 接口一览

| 方法与路径 | 说明 |
| --- | --- |
| `POST /api/trip/plan` | 根据目的地、日期与偏好生成多日行程 |
| `GET /api/trip/plan/progress/{request_id}` | 查询行程生成进度 |
| `POST /api/live/trip/analyze` | 核算当日路线、逐小时天气、预约余量与周边备选 |
| `POST /api/live/trip/revise` | 解析自然语言修改要求并返回调整预览 |
| `GET /api/live/weather/hourly` | 获取参考点的逐小时天气预报 |
| `GET /api/live/poi/nearby` | 周边地点搜索 |
| `GET /api/live/route/uri` | 生成高德网页路线链接 |
| `GET /api/poi/photo` | 查询景点实景照片与署名 |

更多核算规则与交互细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 测试与构建

```bash
# 后端单元测试
cd backend
.venv/bin/python -B -m unittest discover -s tests -v

# 前端类型检查与生产构建
cd frontend
npm run build

# 本地预览生产构建
npm run preview
```

也可以使用根目录的 `Makefile`：

```bash
make install     # 安装前后端依赖
make backend     # 启动后端开发服务
make frontend    # 启动前端开发服务
make test        # 运行后端测试与前端构建
```

## 部署提示

- 前端执行 `npm run build` 后产物位于 `frontend/dist/`，可部署到任意静态站点服务。
- 独立部署时，将 `frontend/.env` 中的 `VITE_API_BASE_URL` 设为后端可访问地址后重新构建，并把该域名加入后端 `CORS_ORIGINS`。
- 生产环境建议使用 `AMap.JSAPI` 官方推荐的安全密钥配置方式（在服务端配置代理或使用高德控制台配置的白名单），同时为后端配置 HTTPS。
- 行程与已应用调整保存在浏览器 `sessionStorage` 中，不落库；如有多设备同步需求，可在现有接口之上接入持久化存储。

## 常见问题

<details>
<summary>地图不显示或显示为 SVG 示意图</summary>

请检查 `frontend/.env` 中的 `VITE_AMAP_WEB_JS_KEY` 与 `backend/.env` 中的 `AMAP_JS_SECURITY_CODE` 是否属于同一组高德 Key，并确认高德控制台中已为 JS API 配置正确的域名白名单。地图加载失败时前端会自动降级为 SVG 示意图，不影响行程与调整功能。
</details>

<details>
<summary>生成行程时报 502 或 504</summary>

通常是外部服务超时或模型返回内容无法解析。请检查 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL_ID` 是否正确，模型是否支持工具调用与 JSON 输出，以及网络能否访问高德 API 与 Open-Meteo。
</details>

<details>
<summary>景点没有实景照片</summary>

照片按城市与场馆名称精确匹配中文维基百科条目，未收录的景点会显示图标占位；可在 `backend/app/services/photo_service.py` 中补充标题映射。
</details>

<details>
<summary>修改后端代码后接口没有变化</summary>

uvicorn 在 `--reload` 模式下会自动重启；若手动启动，请重启后端进程。实时核算与天气结果存在进程内缓存，重启后清空。
</details>

## 贡献

欢迎提交 Issue 与 Pull Request。提交前请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)，并确保后端测试与前端构建通过。

## 许可证

本项目基于 [CC BY-NC-SA 4.0](LICENSE) 许可协议发布，仅限非商业用途，转载请注明出处并以相同协议共享。

## 致谢

- [Hello-Agents](https://github.com/datawhalechina/Hello-Agents) 教程与 [HelloAgents](https://github.com/jjyaoao/HelloAgents) 框架
- [高德地图开放平台](https://lbs.amap.com/)、[Open-Meteo](https://open-meteo.com/) 与 [Wikimedia Commons](https://commons.wikimedia.org/)
