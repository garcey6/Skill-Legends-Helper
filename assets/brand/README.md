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
python -c "from PIL import Image; from pathlib import Path; p=Path('assets/brand'); im=Image.open(p/'source.png').convert('RGBA'); im.resize((256,256), Image.LANCZOS).save(p/'window.png'); im.save(p/'app.ico', format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"
```

约束：不要提交带有小字、非方形画布或 JPEG 压缩痕迹的图标；不要把游戏内英雄/卡牌素材混进品牌图标目录。
