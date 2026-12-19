# 贡献指南

感谢你关注本项目。提交 Issue 或 Pull Request 前，请先阅读以下约定。

## 开发环境

1. 按 [README](README.md) 的「快速开始」配置 `backend/.env` 与 `frontend/.env`。
2. 后端使用 Python 3.13 与 `backend/requirements.txt` 中的依赖。
3. 前端使用 Node.js 20+ 与 `frontend/package-lock.json` 锁定的依赖。

## 提交代码前

```bash
# 后端测试
cd backend && .venv/bin/python -B -m unittest discover -s tests -v

# 前端类型检查与构建
cd frontend && npm run build
```

- 保持现有代码风格，不要在提交中携带 `.env`、虚拟环境、`node_modules`、`dist` 或系统生成的临时文件。
- 新增或修改功能时，请同步补充对应测试与文档说明。
- 涉及界面的改动，请附上修改前后的截图。
- 提交信息使用简短的中文或英文说明本次改动目的。

## 提交 Pull Request

- 从 `main` 分支创建特性分支，完成修改后发起 Pull Request。
- 描述中说明改动内容、验证方式与相关 Issue。
- 确认持续集成检查通过。

## 许可证

贡献的代码将按 [CC BY-NC-SA 4.0](LICENSE) 协议发布。
