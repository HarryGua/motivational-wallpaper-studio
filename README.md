# 座右铭壁纸工作室

<p align="center">
  <strong>把提醒自己的一段话，做成每天都会看见的壁纸。</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white" alt="Windows">
  <a href="https://github.com/HarryGua/motivational-wallpaper-studio/actions/workflows/tests.yml"><img src="https://github.com/HarryGua/motivational-wallpaper-studio/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/HarryGua/motivational-wallpaper-studio/releases/latest"><img src="https://img.shields.io/github/v/release/HarryGua/motivational-wallpaper-studio" alt="Latest release"></a>
</p>

一个完全在本地运行的 Windows 桌面工具：输入座右铭，调整文字、配色、背景图片和画面比例，导出高清 PNG/JPG，或一键设为 Windows 桌面壁纸。

<p align="center">
  <img src="examples/desktop-moye.png" alt="桌面壁纸示例" width="560">
  <img src="examples/phone-chenxi.png" alt="手机壁纸示例" width="180">
</p>

## 下载使用

前往 [Releases](https://github.com/HarryGua/motivational-wallpaper-studio/releases/latest) 下载 `WallpaperStudio.exe`，双击即可运行，**不需要安装 Python**。

也可以下载源码后双击 `启动壁纸工作室.cmd`；它会优先寻找 `dist/WallpaperStudio.exe`，找不到时再尝试从 Python 源码启动。

> Windows SmartScreen 可能提示“未知发布者”。这是因为免费版本尚未购买代码签名证书。确认文件来自本项目后，可选择“更多信息 → 仍要运行”，也可以直接从源码运行。

## 功能

- **文字排版**：多行座右铭、署名/出处、字体、字号、行距、上下位置、对齐方式和文字阴影。
- **背景设计**：6 组精选配色，分别调整背景上方/下方、文字和点缀颜色；也支持本地照片与遮罩浓度。
- **多种比例**：本机屏幕、16:9、16:10、21:9、4:3、9:16、19.5:9、1:1，以及任意自定义宽高。
- **高清导出**：预览保持所选比例，导出使用原始分辨率，支持 PNG 和 JPG。
- **一键设置壁纸**：支持 Windows 的填充、适应、居中和拉伸模式。
- **自动保存**：编辑内容保存在本机；文字过长时自动缩小，尽量完整显示。
- **隐私优先**：文字和图片不会上传，程序运行不需要联网。

手机、平板或其他设备可以先选择对应比例并导出图片，再发送到设备上手动设置。一键设置壁纸目前仅支持 Windows。

## 从源码运行

需要 Windows、Python 3.10 或更新版本，以及 Tkinter（官方 Python 安装包默认包含）。

```powershell
python -m pip install -r requirements.txt
python app.py
```

无控制台窗口的入口为 `main.pyw`。

## 测试

```powershell
python -m unittest discover -s tests -v
```

测试覆盖文字换行、长文本、所有内置比例、图片背景、PNG/JPG 导出、配置序列化、尺寸校验和 Windows 壁纸 API 调用。CI 会在 Windows 上使用 Python 3.10 与 3.12 运行测试。

## 重新打包

```powershell
python -m pip install pyinstaller
pyinstaller WallpaperStudio.spec --noconfirm --clean
```

生成的独立程序位于 `dist/WallpaperStudio.exe`。

如需重新生成示例图片或应用图标：

```powershell
python scripts/generate_examples.py
python scripts/make_icon.py
```

## 文件位置

- 一键设置壁纸时，图片会保存到系统“图片”目录下的 `座右铭壁纸` 文件夹；导出时可自行选择位置。
- 配置保存在 `%APPDATA%\MotivationalWallpaperStudio\settings.json`。

## 项目结构

```text
app.py                  Tkinter 界面、实时预览和交互流程
wallpaper_renderer.py   文字排版、背景绘制与图片导出
wallpaper_setter.py     Windows 壁纸设置
main.pyw                无控制台窗口的源码入口
scripts/                图标与示例图片生成脚本
tests/                  自动化测试
examples/               示例壁纸
```

## 常见问题

**一键设置后画面被裁切？**

先在“尺寸”页选择与当前屏幕一致的分辨率，或把壁纸适应方式改为“适应”。不同比例的图片在“填充”模式下可能被裁切。

**如何用于手机？**

选择 9:16 或 19.5:9 并导出，把图片发送到手机，再在系统相册或壁纸设置中应用。

**设置壁纸失败怎么办？**

可以先导出 PNG，再通过 Windows“设置 → 个性化 → 背景”手动选择图片。

## 参与贡献

欢迎提交 Issue 和 Pull Request。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

本项目采用 [MIT License](LICENSE)。
