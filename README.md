# 合同审查台

本地NLP模型根据合同条款段落判断风险级别与缺失条款，展示判断依据并将模糊条款交给人工复核。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 合同登记 | `contract` | 合同 | 合同编号、合同名称、签约主体 |
| 条款抽取 | `clause` | 条款 | 条款编号、条款内容、条款分类 |
| 风险模型 | `risk_model` | 风险模型 | 模型版本、训练样本、准确率值 |
| 风险评估 | `risk_result` | 风险评估 | 评估编号、条款编号、风险等级 |
| 人工复核 | `review` | 人工复核 | 复核编号、原评估结果、复核意见 |
| 条款模板 | `template` | 条款模板 | 模板名称、条款分类、标准表述 |
| 缺失条款 | `gap` | 缺失条款 | 合同编号、缺失类型、影响程度 |
| 签约主体 | `party` | 签约主体 | 主体名称、信用等级、历史纠纷 |
| 期限管理 | `deadline` | 期限 | 期限编号、起算日期、截止日期 |
| 修订记录 | `amendment` | 修订记录 | 修订编号、修订内容、修订原因 |
| 关键词库 | `keyword` | 关键词 | 关键词、风险权重、匹配模式 |
| 训练样本 | `train_data` | 训练样本 | 样本编号、条款原文、标注结果 |
| 版本比对 | `compare` | 版本比对 | 比对编号、源版本号、目标版本 |
| 法规库 | `statute` | 法规 | 法规编号、法规名称、发布单位 |
| 纠错反馈 | `feedback` | 纠错 | 纠错编号、原预测项、正确结果 |
| 义务矩阵 | `obligation` | 义务矩阵 | 义务编号、责任主体、义务内容 |
| 违约金条款 | `penalty` | 违约金 | 条款编号、触发条件、计算方式 |
| 历史合同 | `history` | 历史合同 | 合同编号、合同摘要、履行状态 |
| 批量审核 | `batch` | 批量审核 | 批次编号、合同数量、审核进度 |
| 审核报告 | `report` | 审核报告 | 报告编号、合同编号、风险汇总 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 纠错反馈：人工标签批量办理

纠错反馈在通用状态流转之外，提供人工标签的批量办理入口（`app/routers/feedback.py`，
业务规则全部在 `app/services/feedback.py`）：

| 接口 | 用途 |
| --- | --- |
| `POST /api/feedback/labels/batch` | 一次提交多条意见，逐条核对原文版本与复核人后接收 |
| `POST /api/feedback/{id}/reviewers` | 登记复核人名单（收到意见后不可再调整） |
| `POST /api/feedback/{id}/versions` | 登记新的原文版本，文本身份不变 |
| `POST /api/feedback/{id}/adoptions` | 训练登记（采用）：计票满足条件则开具小票并把标签落入训练样本 |
| `POST /api/feedback/{id}/adjudications` | 对某版本的实质分歧做裁定 |
| `GET /api/feedback/{id}/rounds` | 各版本计票轮次：票源、待收、弃权、分歧、裁定、小票 |
| `GET /api/feedback/receipts/{小票号}` | 核对小票，历史合法开具的小票始终返回当时的票源 |
| `GET /api/feedback/sample-receipts/{样本编号}` | 训练样本按关联小票校验实际取得的票源 |

办理规则：

- 评审标签按（文本身份, 原文版本）计票，异版意见不增加本轮票数；
- 同一复核人重复提交同一签字只记一次，同一复核人同一版本只保留一条有效意见；
- 至少两份一致且无未裁定的实质反对才具备采用资格；
- 未提交意见的复核人不阻塞采用，可稍后补交或明确弃权（待收意见能接续）；
- 迟到分歧保留处理机会：到达后暂停新的采用，已合法开具的小票保留原票源；
- 分歧须先裁定，裁定后按同一文本身份继续办理，只可采用裁定对应的一条标签；
- 采用开具的小票记录票源（复核人+签字），训练样本凭小票号核对票源。

前端在纠错反馈页内嵌「人工标签批量办理」面板（`frontend/src/views/FeedbackLabelsPanel.vue`），
覆盖批量提交、训练登记、裁定、版本登记与小票核对。
