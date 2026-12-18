# 美术资源来源与授权

本文件记录随包美术资源的来源、授权和发行边界。它不是法律意见；如来源发生变化，先更新本文件与
[ADR-013](../ADR.md)，再打包。

## 开局助手主题插画

`static/elf-04.png`（余晖书页）和 `static/elf-07.png`（杏色薄雾）来自项目所有者选定的第二组精灵预览。使用图像生成工具绘制，用户提供秋林环境底稿与动画线稿风格参考。两张插画仅用于界面展示，原始参考图、未选方案均不随包分发。

## 品牌图标

| 文件 | 用途 | 来源 | 授权 |
| --- | --- | --- | --- |
| `assets/brand/source.png` | 1024×1024 RGBA 源图，只用于再生成 | 项目所有者用 AI 图像工具生成 | 项目所有者授权按 MIT 随项目分发；不要求额外署名 |
| `assets/brand/app.ico` | exe、任务栏、桌面快捷方式 | 由 `source.png` 生成，7 个尺寸（16–256） | 同上 |
| `assets/brand/window.png` | Tk 窗口图标 | 由 `source.png` 生成，256×256 | 同上 |
| `static/favicon.png` | 本地网页 favicon | 由 `source.png` 生成，64×64 | 同上 |

三个来源问题已确认：

- **谁绘制**：项目所有者使用 AI 图像工具生成，没有委托第三方画师。
- **是否 AI 生成**：是；提示词和源文件由项目所有者保存。
- **是否基于游戏素材二次加工**：否；没有使用游戏原画、截图裁切、角色立绘或官方标识作为输入。
- **商标/角色**：图中人物为通用修女造型，不使用游戏 Logo、角色名或官方角色设定；若未来出现权利争议，
  项目所有者可直接替换为无版权风险的几何字标，见 ADR-013 的回退方案。

## 发行包边界

- **1024 源图不进发行包**：exe 图标在 PyInstaller 构建时已嵌入，运行时只需要 `window.png` 和
  `static/favicon.png`。`assets/brand/source.png` 由 `tools/build_release.py` 显式排除。
- `.ico`、`window.png`、`favicon.png` 随包分发，用于窗口/任务栏/网页图标。
- `assets/brand/README.md` 只记录再生成方式，不包含额外美术资产。

## 不在本授权内的资源

- `data/art/` 下的英雄立绘、天赋/大招图标来自游戏素材，只用于本地识别结果展示和英雄图鉴；它们
  **不因本文件被重新授权**，也不表示项目拥有这些美术的权利。项目仍是非官方、非商业的粉丝工具，
  使用前请阅读 [RISK](RISK.md)。
- `data/recognize/` 下的模板、字模和符文是识别用的派生数据，不是可单独复用的美术包。
- PR#1 的外部投稿是攻略文本与教程内容，没有引入新的品牌美术文件；如后续发现来源问题，按 MIT
  项目的常规流程替换或下架，不影响品牌图标授权。

## 再生成

重新生成方式见 [`assets/brand/README.md`](../assets/brand/README.md) 的 Pillow 命令：只读取
`source.png`，输出 `app.ico`（`bitmap_format='bmp'`）、`window.png` 和 `static/favicon.png`。
不要手工编辑生成物；修改源图后重新生成并跑 `python -m pytest tests/test_brand_assets.py -q`。
