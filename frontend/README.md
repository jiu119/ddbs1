# DDBS 前端 API 对接版（FR-01～FR-06）

本项目是可独立运行的 Vue 3 + TypeScript 前端，按上传的《API接口说明.md》V1.1 编写。业务数据不再从 mock.ts 读取，页面均通过 Axios 请求 `/api/v1`。

## 启动

需要 Node.js 22.18+。

```powershell
cd ddbs-frontend-api
npm install
Copy-Item .env.example .env
# 修改 .env 中 VITE_PROXY_TARGET 为后端地址
npm run dev
```

浏览器访问 `http://localhost:5173`。正式构建：`npm run build`。

## 实现范围

- FR-01：`POST /auth/login`、`GET /auth/me`；JWT 自动放入 Authorization；根据后端 role、home_campus_id、campus_scope、reader_id 控制导航和校区范围。
- FR-02：`GET /books`，支持 q/isbn/category/campus_id/page/page_size；`GET /books/{book_id}` 展示详情及 holdings。
- FR-03：`GET /inventory/search` 一次获取各校区 total/available/in_transit。
- FR-04：本校区馆藏 `GET /campuses/{campus_id}/inventory`、新增 POST、更新 PATCH；写请求带 Idempotency-Key，更新带 version。
- FR-05：`POST /campuses/{campus_id}/loans`，只传 reader_id/copy_id，资格、额度、库存状态交由后端事务校验。
- FR-06：读者 `GET /readers/me/loans`；管理员 `GET /campuses/{campus_id}/loans`；归还按每条 Loan 的 campus_id 调用 `POST /campuses/{campus_id}/loans/{loan_id}/return`。

## 文档约束与已知限制

1. API V1.1 没有读者查询指定校区“可借副本明细”的接口。因此管理员可从本校区库存表选择 copy_id；读者端只能填写已知 copy_id。若需读者自助选书，请后端补充可借副本列表 API。
2. 文档规定馆藏管理仅 LIBRARIAN；因此 SYS_ADMIN 不会被前端开放该页面，后端也应执行权限校验。
3. 读者登录返回的 UserContext.reader_id 必须非空，读者才能办理借阅。
4. 所有成功响应按 `{ data, meta }` 解析，所有错误从 `{ error: { code, message } }` 读取。
5. 本前端没有假数据或模拟成功逻辑。后端接口未实现时会显示连接/HTTP/业务错误。

## 目录

- `src/api/`：认证、书目、馆藏、借阅 API 封装
- `src/stores/auth.ts`：登录态、用户上下文和权限范围
- `src/types/api.ts`：API 数据类型
- `src/router/`：路由及角色守卫
- `src/views/`：FR-01～FR-06 页面
