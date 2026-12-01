# 施工作业日志台

施工员、监理和项目经理协同填报每日作业日志、核对工序验收、追踪材料进场与设备调度。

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
│   ├── app/routers/shift_board.py  当班处置看板聚合与发起接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/shift_board.py  看板聚合（不持有独立记录）
│   ├── app/services/base.py     共享服务骨架
│   ├── app/seed_s5.py        三区通道 S5 场景种子数据
│   └── app/store.py          内存数据仓库与示例数据（事务内跨模块同快照提交）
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
| 作业日志 | `daily_log` | 日志 | 施工日期、施工部位、作业内容 |
| 材料进场 | `material_in` | 材料进场 | 材料名称、规格型号、进场数量 |
| 设备调度 | `equipment` | 设备 | 设备名称、设备型号、调度时间 |
| 工序验收 | `inspection` | 工序验收 | 工序名称、验收日期、验收结果 |
| 安全检查 | `safety` | 安全检查 | 检查日期、检查部位、隐患描述 |
| 班组登记 | `worker` | 班组 | 班组名称、值班日期、出勤人数 |
| 砼浇筑记录 | `concrete` | 砼浇筑 | 浇筑部位、浇筑方量、配合比编号 |
| 钢筋验收 | `rebar` | 钢筋验收 | 验收部位、规格等级、绑扎间距 |
| 模板拆除 | `formwork` | 模板拆除 | 拆除部位、浇筑日期、养护天数 |
| 检测报告 | `test_report` | 检测报告 | 报告编号、检测项目、检测结果 |
| 变更签证 | `change_order` | 变更签证 | 变更内容、变更原因、工程量增减 |
| 气象观测 | `weather_log` | 气象观测 | 观测时间、温度读数、风速等级 |
| 余料退场 | `material_out` | 余料退场 | 材料名称、退场数量、退场原因 |
| 节点计划 | `milestone` | 节点计划 | 节点名称、计划日期、实际日期 |
| 现场影像 | `photo_log` | 现场影像 | 拍摄日期、拍摄部位、影像描述 |
| 分包管理 | `subcontractor` | 分包管理 | 分包单位、承包范围、进场日期 |
| 工器具领用 | `tooling` | 工器具 | 工具名称、规格型号、领用数量 |
| 止水节点 | `water_stop` | 止水节点 | 节点部位、止水材料、施工日期 |
| 整改记录 | `rectify` | 整改记录 | 整改事项、责任班组、整改期限 |
| 竣工移交 | `completion` | 竣工移交 | 移交项目、移交日期、接收单位 |

### 当班处置看板（按班次交办当班隐患）

安全检查的当班隐患通过独立看板按班次交办，通用资源页保留明细登记与导出。

| 模块/页面 | 目录 key | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 当班处置看板 | 页面 `/shift-board`（`shift_board` 服务） | 班次看板 | 待接/在办事项、两侧实际封护状态 |
| 交班接收回执 | `handover` | 回执 | 回执编号、通道部位、交班/接班班次、东西侧通行状态 |
| 临时措施 | `temp_measure` | 临时措施 | 措施编号、来源隐患编号、责任班组、分侧核查结论 |
| 恢复防护 | `guard_restore` | 恢复防护单 | 单据编号、处置方式、东西侧实际封护、补传照片编号 |

处置规则（在 `app/services` 内强制，路由层不做业务判断）：

- 班组/整改/派单均须凭**本部位、本班次已接班**的交班接收回执；
- 发起恢复防护**不预选封闭侧别**，单侧封闭仅封东侧保西侧通行且须有路口隔离维持人，整段封闭须先撤走通行班组；
- 相邻部位（如卸料口 S6）的照片或复核**不能解除**本部位（通道 S5）围挡；同一张补传照片**不得重复派单**；
- 某侧未记录本部位实地复核通过结论前，该侧**不得恢复通行**；复查不通过强制回退为封闭；
- 实际封护与分侧复核结论**追加同步**到同部位安全检查，白班原复核/撤围挡/已开放记录与夜班原次照片均留痕不覆盖。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
