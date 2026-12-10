## 变更摘要

<!-- 简述本 PR 解决的问题或实现的功能，说明所属 Workstream（如 WS-2） -->

- 关联 Issue：#
- 所属 Workstream：WS-

## 主要改动

- [ ] 
- [ ] 

## 契约与兼容性检查

- [ ] 未改动冻结的 JSON 契约；或已同步更新 `agent_kb/04_workbench_contracts.md`
- [ ] 未破坏 `lib/core/*` 零 DSH 依赖与零运行时依赖铁律
- [ ] 所有文本文件均为 UTF-8 无 BOM，未引入 `aux/` 目录名或硬编码凭据

## 本地验证证据

<!-- 粘贴你运行过的测试命令与通过结果；涉及前端改动请附上截图 -->

- [ ] `npm test` 通过（若改动插件本体或文档）
- [ ] `npm run verify:package` 通过（若改动插件本体或发包配置）
- [ ] `pytest workbench/tests` 通过（若改动 Python 模块）
- [ ] 浏览器实测通过，无控制台报错（若改动前端页面）
