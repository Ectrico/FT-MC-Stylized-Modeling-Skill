# 开发约定

- 通用 Skill 在 `skills/minecraft-weapon`。用户工作区、私有扩展、参考资料和导出结果留在版本管理之外。不要从私有资产复制模型、脚本、纹理、动画数据、内部规范原文或本机路径。通用工作法另写独立示例验证。
- 保持两个方向独立。通用工具可在仅有公开仓库的环境运行。私有扩展可读取通用工具，但通用 Skill 不依赖扩展，不默认读取私有参考。
- 发布文件需在 `public-files.txt` 逐项列明并人工复核。使用 `python tools/release.py hooks` 启用本地检查。禁止把私有 Git 目录设为子模块或提交 gitlink。不要用强制添加绕过忽略规则。
- 交付前运行 `python -m unittest discover -s tests -v`，审阅暂存差异，更新 `CHANGELOG.md`，运行 `python tools/release.py staged`。发行前另查 `history`，只使用 `zip` 生成公开包。未经授权不推送。
