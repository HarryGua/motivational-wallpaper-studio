# 参与贡献

感谢你愿意改进座右铭壁纸工作室。

## 报告问题

提交 Issue 时，请尽量包含：

- Windows 版本与屏幕分辨率；
- 使用的是打包版还是 Python 源码；
- 复现步骤、期望结果和实际结果；
- 如与图片或字体有关，请说明图片格式和字体名称（不要上传包含隐私内容的壁纸）。

## 提交代码

1. Fork 仓库并从 `main` 创建功能分支。
2. 保持改动聚焦，避免同时进行无关重构。
3. 在本地运行测试：

   ```powershell
   python -m pip install -r requirements.txt
   python -m unittest discover -s tests -v
   ```

4. 如果新增功能或改变行为，请同步补充测试和 README。
5. 提交 Pull Request，说明改动内容与验证方式。

向本项目提交代码即表示你同意将贡献按 MIT 许可证发布。
