# P0-10B 管理员审核详情与课程管理前端

| 项目 | 内容 |
|---|---|
| 父任务 | P0-10 管理员审核与管理前端 |
| 父任务依赖 | P0-09 |
| 波次 / 执行域 | W10 / FE |
| 开发前置 | P0-09B、P0-05B |
| 联调前置 | — |
| 必读契约 | 前端 §10.3～§10.6、§4.6、§6.8；API §11.4～§11.6、§7 |

## 目标

实现审核详情、通过/驳回/上下架、全部课程和分类管理入口，复用课程预览区并保证高风险操作二次确认。

## 文件边界

可新建或修改：

- `elp-web/src/pages/admin/CourseAuditView.vue`
- `elp-web/src/pages/admin/AllCoursesView.vue`
- `elp-web/src/pages/admin/CategoriesView.vue`
- `elp-web/src/api/admin/course-audit.ts`
- `elp-web/src/api/admin/course-status.ts`
- `elp-web/src/api/admin/categories.ts`
- `elp-web/src/router/modules/admin-courses.ts`
- `elp-web/tests/unit/admin-course-management*.test.ts`

只读或禁改：

- P0-05B 预览组件、P0-17C 评价处置页、P0-04A 分类后端、P0-09B 审核后端。
- `src/stores/user.ts`、`src/router/index.ts`、`src/api/client.ts`。
- 数据库和 `docs/PROGRESS.md`。

## 实施清单

- [ ] 审核详情展示 sensitivity、封面、简介、目录、视频元数据、学习辅助状态、版本和审核记录。
- [ ] 复用 P0-05B 预览区；学习辅助处理中/失败不阻止审核操作。
- [ ] 通过/驳回/下架/重新上架均二次确认，携带当前 `version` 和 `Idempotency-Key`。
- [ ] 驳回原因必填；`422 COURSE_NOT_READY` 展示具体章节/视频问题。
- [ ] `409 VERSION_CONFLICT` 重载后由用户确认；`409 INVALID_STATE_TRANSITION` 刷新状态，不自动重试。
- [ ] 全部课程支持查询、分类/状态筛选、预览、编辑和上下架；编辑复用 `/lecturer/courses/:courseId/edit`。
- [ ] REPUBLISH 仅在 OFFLINE 且版本已批准时显示；修改后必须重新审核。
- [ ] 分类管理支持新增、编辑、排序、启停和版本冲突；停用二次确认。
- [ ] 提供评价管理入口并链接 P0-17C；不复制评价处置逻辑。
- [ ] 审核记录只读，无修改/删除入口；用户内容纯文本渲染。

## 验收要求

工作包完成定义：

- 审核详情、决策、上下架、全部课程、分类管理和入口跳转通过浏览器验证。
- 守卫刷新、二次确认、幂等、版本/状态冲突和学习辅助解耦正确。

父任务验收原文：

> `/admin/courses/:courseId/audit` 守卫和刷新正确；高风险操作二次确认；审核后列表和状态及时刷新；展示元数据、封面与学习辅助处理状态，学习辅助失败不阻断审核操作

## 测试与证据

```bash
cd elp-web
npm run type-check
npm test -- tests/unit/admin-course-management*.test.ts
npm run build
```

浏览器必须验证：审核深链刷新、通过/驳回/下架/重上架、422、版本/状态冲突、全部课程、分类启停、评价入口、键盘操作。

交付报告：

```text
工作包：P0-10B
变更文件：
自动化验证：type-check / Vitest / build 命令 + 结果
浏览器验证：审核、课程、分类、入口、异常
安全验证：二次确认、幂等、纯文本、无 P1 入口
遗留问题：无 / 具体说明
```
