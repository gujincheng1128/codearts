# 高考志愿填报助手 · 小程序后端（微信云托管 Python 容器）

对外仅暴露两个接口，与前端两个页面一一对应：
- `POST /api/portrait` —— 考生画像（分数/位次/批次线/线差/画像标签）
- `POST /api/plan` —— 冲稳保志愿方案生成（冲/稳/保三档）

核心算法**零改写**，直接复用 `gaokao_app` 引擎（来自桌面端 `gaokao-volunteer-app`）。

## 目录结构
```
server/
├─ main.py              # FastAPI 应用，/api/portrait + /api/plan
├─ requirements.txt     # 依赖
├─ Dockerfile           # 云托管镜像
├─ start.sh             # 容器启动命令
├─ builtin_data.json    # 示例数据（黑龙江子集，82MB，从真实 235MB 数据抽取）
└─ gaokao_app/          # 核心引擎包（复制自桌面端源码，34 文件）
```

## 接口契约

### POST /api/portrait
请求：
```json
{ "province": "黑龙江", "score": 580, "category": "物理", "rank": null }
```
响应：
```json
{
  "valid": true,
  "province": "黑龙江",
  "score": 580,
  "category": "物理",
  "rank": null,
  "expected_rank": 123456,
  "control_score": 540,
  "line_diff": 40,
  "errors": [],
  "warnings": []
}
```

### POST /api/plan
请求：
```json
{ "province": "黑龙江", "score": 580, "category": "物理", "rank": null, "include_private": false }
```
响应：
```json
{
  "ok": true,
  "mode": "score",
  "province": "黑龙江",
  "category": "物理",
  "rush": [ { "school","city","nature","f985","f211","batch","min_score","min_rank","diff","quality_score","probability","group","major",... } ],
  "stable": [...],
  "safe": [...],
  "total_available": 40,
  "line_diff": 40,
  "risks": []
}
```

## 本地联调
```bash
cd server
pip install -r requirements.txt
python main.py
# 接口在 http://127.0.0.1:8080
```

## 微信云托管部署
1. 登录 [微信云托管控制台](https://cloud.tencent.com/product/tcb) → 新建服务（Python 运行时 / 自定义镜像）。
2. 部署方式选“上传代码包”或“镜像部署”，根目录指向 `server/`。
3. 环境变量：`PORT=8080`（云托管会自动注入 PORT，start.sh 已读取）。
4. 部署完成后获取服务地址，填入小程序前端 `miniprogram/utils/config.js` 的 `BASE_URL`。
5. 小程序管理后台 → 开发 → 开发管理 → 服务器域名，将后端地址加入 `request 合法域名`。

## 合规前置（发布前必读）
- 高考志愿填报属**教育相关服务**，微信对教育类目有资质要求，**个人主体大概率过不了审**。
- 命名红线：不可使用「阳光高考」「阳光志愿」等字样（教育部 2026-06 声明）。建议命名：`黑龙志愿` / `高考冲稳保助手`。
- 建议先以**工具类目**（工具-计算器/查询）擦边申报，话术弱化为“分数位次测算工具”；如需教育类目，升级企业/组织号再补资质。

## 数据说明
`builtin_data.json` 为示例子集（仅黑龙江），82MB。生产环境如需全量 31 省，替换为桌面端 `builtin_data.json`（235MB）即可，无需改代码。
