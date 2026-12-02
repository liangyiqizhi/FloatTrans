# 浮译 FloatTrans

一个常驻桌面的悬浮窗翻译工具：**框选屏幕上的任意区域 → 识别文字 → 立刻翻译**。
不用切换窗口，不用截图上传，网页、PDF、图片、视频字幕、游戏界面都能用。
也可以点「输入翻译」直接手打或粘贴一段文字来翻译，不用截图。

---

## 界面

![浮译界面](assets/screenshot.png)

---

## 快速开始

需要 Windows + Python 3.10 及以上。

```bash
git clone https://github.com/liangyiqizhi/FloatTrans.git
cd FloatTrans
pip install -r requirements.txt
python main.py
```

不想看到控制台窗口，就双击 `启动浮译.vbs`（静默启动）；排查问题用 `调试启动.bat`（带控制台日志）。

双击 `修复依赖并启动.bat` 更省事：它会先检查 PySide6 等依赖，缺了自动 `pip install`，然后启动程序。
**如果哪天程序突然打不开了，先双击这个脚本** —— 多半是 Python 环境被更新、依赖丢了。

想要一个能双击的带图标 exe：`python build_exe.py`（需先 `pip install pyinstaller`），
会生成 `浮译.exe`。它只是一个启动器，会找到本机 `pythonw.exe` 去运行同目录的 `main.py`，
所以仍然需要这个文件夹和 Python 环境；重复双击不会开第二个，只会把已有窗口叫到前台。

> 仓库里不含 `浮译.exe`（二进制不进版本库），需要的话自己跑一次 `build_exe.py`。

启动后屏幕右下角会出现一个小悬浮窗，按 **Alt + Shift + A** 框选要翻译的区域即可。

> 首次启动如果提示快捷键被占用，程序会自动换一个可用的组合，并在状态栏告诉你改成了什么。
> 也可以在「设置」里手动改。

---

## 系统要求

| 项目 | 要求 |
| --- | --- |
| 系统 | **Windows 10 / 11**（用到 WinRT OCR 与 RegisterHotKey，暂不支持 macOS/Linux） |
| Python | 3.10 及以上（推荐 3.11+） |
| 屏幕 | 支持多显示器与高 DPI 缩放 |

---

## 使用方式

| 操作 | 说明 |
| --- | --- |
| `Alt + Shift + A` | 框选并翻译（可在设置里改，如 F9 / Ctrl+Alt+Q） |
| 拖动鼠标 | 框选区域，左上角实时显示选区像素尺寸 |
| `Esc` / 右键 | 取消本次框选 |
| 「框选翻译」按钮 | 不想用快捷键时直接点 |
| 「输入翻译」按钮 | 展开输入框，手动输入或粘贴文字（`Ctrl+V`）翻译；`Ctrl+Enter` 立即翻译，`Esc` 收起 |
| 语言下拉框 | 切换目标语言（中/英/日/韩），切换后自动重译当前内容 |
| 「复制」 | 把译文复制到剪贴板 |
| 「顶」 | 是否始终置顶（蓝色＝已置顶） |
| 「—」 | 收进系统托盘，点托盘图标可再唤出 |
| 「✕」 | 退出程序 |
| 拖动标题栏 | 移动窗口；右下角小点可调整窗口大小 |

窗口会记住上次的位置和大小。

## 设置项

点「⚙」打开设置：

- **翻译源**：有道翻译（免费，默认）／ MyMemory（免费备用）／ AI 大模型（填 OpenAI 兼容接口即可，如 DeepSeek、Kimi、通义、本地 Ollama）
- **识别引擎**：
  - `自动 / RapidOCR 精准` — 离线模型，中文和小字号准确率明显更高，约 1 秒
  - `系统 OCR 极速` — 调用 Windows 自带 OCR，约 50 毫秒，大字号/英文效果好
- **目标语言**、**全局热键**、**译文字号**

配置保存在 `%APPDATA%\FloatTrans\config.json`。

## 工作原理

```
框选区域 → 冻结桌面截图(PIL) → 裁剪选区
        → OCR（RapidOCR 离线模型 / Windows.Media.Ocr）
        → 按行判断语种，只翻译与目标语言不同的片段
        → 有道 / MyMemory / 大模型
        → 悬浮窗展示
```

- 截图在本机完成，**只有识别出的文字**会发给翻译服务。
- OCR 全程离线；RapidOCR 模型随 pip 包一起安装，不需要额外下载。
- 混排文本（中英夹杂）会逐段判断：已经是目标语言的段落原样保留，其余才翻译。

## 目录结构

```
ScreenTranslator/
├─ 浮译.exe            启动器（本机 build_exe.py 生成，不入库）
├─ 启动浮译.vbs        静默启动（纯脚本，备用）
├─ 调试启动.bat        带控制台启动，出问题用这个看日志
├─ launcher.py         exe 启动器源码
├─ build_exe.py        重新打包 浮译.exe
├─ main.py             入口：单实例、托盘、错误日志
├─ ui_main.py          悬浮窗界面 + 设置面板 + 后台线程
├─ capture.py          全屏框选遮罩（多显示器 / DPI 适配）
├─ ocr_engine.py       OCR（双引擎 + 文本行重组 + 中英混排清理）
├─ translator.py       翻译（多服务商 + 自动回退 + 结果缓存）
├─ hotkey.py           全局热键（RegisterHotKey）
├─ config.py           配置读写
└─ assets/            应用图标 icon.ico、界面截图 screenshot.png
```

> `launcher.local.txt`（可选，不进仓库）：当 exe 放在别处、或 `pythonw.exe` 不在 PATH 时，
> 在 exe 旁边写 `python=...` / `appdir=...` 两行即可。

## 重装依赖

换机器或重装 Python 后，在 `ScreenTranslator` 目录执行：

```bat
pip install -r requirements.txt -i https://pypi.org/simple
```

只装最小依赖（仅极速引擎）：

```bat
pip install PySide6-Essentials pillow -i https://pypi.org/simple
pip install winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization -i https://pypi.org/simple
```

## 常见问题

**快捷键没反应？**
多半是被其它软件占了（QQ 截图的 `Ctrl+Alt+A`、微信的 `Alt+A` 都很常见）。程序会自动换成空闲组合并提示；也可以到设置里挑一个别的。

**识别结果有错字？**
在设置里把识别引擎切到 `RapidOCR 精准`。中文小字号、深色背景下的效果提升明显。

**翻译失败？**
状态栏会显示具体原因。免费接口偶有限流，稍等重试；长期使用建议在设置里填一个大模型 API Key（翻译质量和稳定性都更好）。

**想开机自启？**
按 `Win + R` 输入 `shell:startup`，把 `启动浮译.vbs` 的快捷方式丢进去。

**崩溃了怎么查？**
错误会写到 `%TEMP%\FloatTrans_error.log`；或用 `调试启动.bat` 启动看实时日志。

---

## 许可证

MIT License，见 [LICENSE](LICENSE)。可自由使用、修改、商用，保留版权声明即可。
