# 品牌图标资产

应用图标源文件与派生文件都放在本目录。源图只交付一张 1024×1024 RGBA PNG，派生文件由源图生成，不手工改。

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| `source.png` | 1024×1024 RGBA | 唯一源图；透明背景、方形、主体居中 |
| `app.ico` | 16/24/32/48/64/128/256 | Windows exe / Explorer 图标（一个 ICO 内含 7 层） |
| `window.png` | 256×256 RGBA | Tk 浮窗标题栏 / 任务栏图标 |

网页控制台的 favicon 由源图缩小为 `static/favicon.png`（64×64）。

重新生成：

```powershell
python -c "from PIL import Image; from pathlib import Path; p=Path('assets/brand'); im=Image.open(p/'source.png').convert('RGBA'); im.resize((256,256), Image.LANCZOS).save(p/'window.png'); im.save(p/'app.ico', format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)], bitmap_format='bmp')"
```

`bitmap_format='bmp'` 是必需的：Pillow 默认把每一层写成 PNG，Windows 资源管理器/`System.Drawing.Icon`
可能读不了这种 ICO，快捷方式会退回通用图标。导出后再用 `System.Drawing.Icon` 或资源管理器缩略图确认
能看到人物，而不是彩色噪点或白纸。

桌面快捷方式不能直接引用本目录的 `app.ico`：`WScript.Shell` 会忽略带空格的 `IconLocation`。
`tools/create_shortcut.py` 会把图标复制到无空格的用户目录（默认
`%LOCALAPPDATA%\XuanJiHelper\app.ico`）再写入 `.lnk`。

约束：不要提交带有小字、非方形画布或 JPEG 压缩痕迹的图标；不要把游戏内英雄/卡牌素材混进品牌图标目录。
