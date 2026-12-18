# ARCHITECTURE.md

> 运行架构、模块边界与数据/资产契约。本文描述**当前仓库实际实现**；标“计划”的部分尚未
> 落地，不得当成已有能力。产品需求见 [PRD](PRD.md)，决策记录见 [ADR](ADR.md)。

## 2026-12-18 桌面启动

入口在加载识别模块前创建自动复位事件，后续进程发信号即退出。Tk 轮询处理唤回，复用当前浮窗内容。

## 1. 系统上下文

```text
┌──────────────────────────── Windows 桌面 ────────────────────────────┐
│  游戏窗口（无边框/窗口化）                                           │
│      │ 客户区像素（只读）                                           │
│      ▼                                                              │
│  WindowFrameSource ──► LiveSampler ──► 识别管线 ──► Advisor         │
│      │                    │                    │          │         │
│      │                    └─ 采集/识别线程      │          ▼         │
│      │                                         │     Tkinter 浮窗   │
│      └─────────────────────────────────────────┴──►  Pillow 卡片    │
│                                                                     │
│  StaticFrameSource ──► app.replay ──► 识别管线                       │
│  run.py ──► 本地 HTTP 控制台（HTML/JS）──► 攻略/设置/图鉴/上传       │
└─────────────────────────────────────────────────────────────────────┘
```

- 默认不联网；AI 点评是可选能力，关闭时不影响识别与推荐。
- 浮窗是 Tkinter + Pillow 渲染的单张图片，不引入 Qt/WebView。
- 控制台是本地 HTTP + 静态 HTML/JS，不是第二套桌面 UI。

## 2. 模块依赖

```text
agent.py → app.desktop.entry → app.desktop.controller
├─ app.overlay.hotkey / capture     热键与 Win32 截图
├─ app.overlay.hud / debug          Tk 窗口、滚动视口和调试浮层
├─ app.overlay.render               独立的 Pillow 卡片绘制
├─ app.live                         画面来源、稳定性、采样和去重
└─ app.server                       绑定端口、发布本地地址、接入浮窗回调

run.py → app.server → app.web.handler
├─ app.web.catalog / editor         图鉴、状态和攻略模板
└─ static/shared.js                 两个页面共用的请求、转义和图片路径处理

app.runtime.Runtime                 同一进程的桌面和网页共用一个实例
├─ app.kb.recommend                 评分、排名和完整推荐卡
├─ app.kb.guides / index / cards    用户攻略优先、BM25 索引和卡牌数据
├─ app.vision.recognizer            手动识别与头像学习
└─ app.roster / config              英雄名册、只读资源、用户文件与原子写入

app.replay / tools.live_recognize → app.recognition
├─ app.vision.assets                按实际客户区宽度选择缓存的模板组
├─ app.vision.pipeline              只输出流派、候选、置信度和诊断
└─ Advisor.rank_candidates          回放只取排名，跳过攻略检索和推荐卡生成

tools/*                       单向生成资产、回放验收、准确率、发行包
```

依赖方向必须保持单向：`agent`/`server` 可以依赖 `app`，`app` 不能反向导入入口脚本；
`tools` 可以依赖 `app`，运行时不能依赖 `tools`。

桌面创建 `Runtime` 并传给本地服务。单独启动网页时，服务创建自己的实例。保存攻略或学习头像时串行写入并构建新索引，在途请求可继续使用原实例。手动和自动识别都取当前推荐引擎，自动识别的英雄闭集始终来自随包英雄表。

## 3. 运行线程

| 线程 | 职责 | 约束 |
| --- | --- | --- |
| Tk 主线程 | 浮窗显示、拖动、滚轮、热键事件轮询 | 不做识别/截图重活 |
| `live-capture` | 抓 ROI、稳定性判断、5 帧聚合 | 抓帧前按需隐藏浮窗 |
| `live-recognition` | 识别、查库、推送结果 | 不直接操作 Tk |
| `control-panel` | HTTP 控制台 | 不阻塞主循环 |

浮窗隐藏由 `Agent._before_live_capture` 通过 `root.after(0, ...)` 投递到 Tk 线程，并用
`_capture_gate` 等待；抓完由 `_after_live_capture` 恢复。实时结果经 `live_queue` 回主线程，
只允许主线程调用 `hud.show`。探针比较会通过 `roi_overlap_rects` + `diff_ratio_masked` 排除
当前浮窗覆盖区；否则浮窗压住图标条会被误判为换人，反复隐藏/恢复并造成频闪。

## 4. 识别数据流

1. `WindowFrameSource.state()` 找游戏窗口，拿到客户区尺寸。
2. `grab(icons_roi)` / `grab(nameplates_roi)` 只抓 ROI，不抓全屏。
3. `LiveSampler` 用底部 8 个书包图标判断是否进入选人界面；不稳定时保持/重采。
4. 5 帧中位数聚合，过滤指针和窗口 resize 造成的异形帧。
5. 流派：色度模板 + 白色符文决胜；英雄：RapidOCR 闭集校正，失败回退字模。
6. `recognize_rois` 输出槽位、英雄名、流派 ID、置信度、耗时。
7. `Advisor.recommend` 查知识库并排序；没有命中时返回明确的“暂无攻略”，不猜。
8. `render_result` 为每个识别到的英雄渲染完整区块；超过视口高度时滚动。

### 4.1 静态回放（M1）

`app/live/sources.py` 只提供无逻辑别名：`CaptureSource = FrameSource`、
`StaticFrameSource = ImageFrameSource`。静态图与实时窗口都通过 `grab(roi)` / `state()` 进入同一条
`recognize_rois` 管线，不另造输入抽象，也不改 `LiveSampler` 签名。

```powershell
python -m app --replay tests/fixtures/screenshots/draft001_1800x1118.png
python -m app --generate-expected <截图> --out tests/fixtures/expected
```

fixture 契约：`tests/fixtures/expected/<stem>.json` 与
`tests/fixtures/screenshots/<stem>.png` 同名；JSON 至少含 `heroes`，可选
`schools.enabled` / `schools.banned` / `min_confidence`。`tests/conftest.py` 与
`tests/test_replay.py` 自动发现并逐条跑真实图。两条旧 holdout 的图片和标签已迁入 fixtures；
`samples/validation/holdout/meta.json` 只保留 `client` / `expected_file` 引用，避免两套标签源。
pytest 是 dev-only 依赖，绝不进入运行时或发行包；真实验证图仍受体积/git 卫生约束。

### 4.2 调试浮层（M2）

调试默认关闭。关闭时 `Agent._maybe_debug` 在构建任何对象前返回，不构建帧、不截图、不创建 Tk
窗口；识别线程与主浮窗路径没有额外工作。`app.overlay.debug` 与识别同用 Pillow/Tkinter，
不引入新依赖。调试开启时主浮窗让位给调试浮层，关闭调试后恢复。

开启方式：启动参数 `--debug`，或运行时按 `Alt+D`（被占用时自动换键）。开启后每次接受一条
识别结果，`build_debug_frame` 生成只读的 `DebugFrame`：

- `rois`：图标条 / 英雄名牌的客户区矩形；
- `ocr`：名牌框、识别名、分数（无 OCR 引擎时来源为 `glyph`）；
- `templates`：底部流派图标 run、标签与匹配 margin；
- `timings_ms`、`failure_reason`（流派失败或槽位未识别）。

`DebugOverlay` 用 `Toplevel` + `overrideredirect` + 置顶 Canvas 显示，按 `1/2/3` 切换
ROI/OCR/模板层，`A` 全开，`S` 保存标注 PNG，`Esc` 关闭；窗口位置保存在
`%APPDATA%\SkillLegendsHelper\debug_overlay.json`，标注 PNG 在
`%APPDATA%\SkillLegendsHelper\debug\`。大图按屏幕 90%×85% 缩放显示，保存的 PNG 仍是原图尺寸。
浮层与 PNG 共用 `render_debug_image`，不存在第二套绘制逻辑。调试开启时会临时隐藏主浮窗，
关闭后恢复最近一次分析卡片。

### 4.3 归一化标注（M3）

`tests/fixtures/expected/*.json` 是唯一标注源，可选块：

```json
"annotation": {
  "base_resolution": {"width": 1800, "height": 1118},
  "features": [{"name": "icons", "box": [0.18, 0.88, 0.68, 0.115]}]
}
```

`box` 为 `[x, y, w, h]`，全部是相对截图宽高的 0–1 值；`app.vision.annotation` 负责校验、
缩放和原子写回，`tools/annotate_fixture.py` 只做最小 Tkinter 拖拽标注。`app.replay` 在 case
带 annotation 时用归一化 ROI 取图标条/名牌，否则沿用 `layout.json`。跨分辨率断言只检查
归一化值可缩放，不把“模板已按 4K 重采”混为一谈。

## 5. 数据与资产契约

### 5.1 只读资产（随包、运行时不得写）

| 目录 | 内容 | 生成方式 |
| --- | --- | --- |
| `data/recognize/` | `layout.json`、色度模板、符文模板、字模 | `tools/build_school_*.py`、`build_glyph_templates.py` |
| `data/templates/` | 旧头像/流派图标模板 | `tools/build_templates.py` |
| `data/art/` | 62 立绘 + 124 天赋/大招图标 | `tools/import_art_assets.py` |
| `static/` | 控制台 HTML/JS/CSS | 手工维护，随包只读 |
| `data/*.json`（英雄/卡牌/规则/来源） | 知识库主数据 | `tools/import_game_data.py` |

规则：

- 进包资产必须由 `tools/` 单向生成；不手工改生成物。
- 资产来源在 `docs/DATA_SOURCES.md` 或对应目录 README 登记。
- 模板重建不得覆盖品牌资产；识别模板与品牌资产分目录。
- 运行时**不写随包资产目录**。任何“保存攻略/设置”的路径必须落在用户数据区。

### 5.2 用户数据（可写）

用户目录是 `%APPDATA%\SkillLegendsHelper`。应用启动时只读取所需文件，首次保存时创建目录。

| 相对路径 | 内容 |
| --- | --- |
| `settings.json`、`meta_stats.json` | 可选模型配置和本地胜率输入，后者仅读取 |
| `server_url.txt`、`overlay_position.json` | 当前启动的控制台地址和浮窗位置 |
| `captures/last.png`、`debug/`、`debug_overlay.json` | 最近一次手动截图、调试输出和位置 |
| `guides/<英雄名>.md` | 优先于同名内置攻略，文件名必须与 `hero` 字段一致 |
| `learned_heroes.json`、`templates/heroes/*.png` | 手动学习的头像与名册增量 |

设置、胜率和浮窗位置在用户文件缺失时回读当前安装的 `data/`。网页上传图片在内存中处理。攻略和头像无需写入安装目录。不同安装共享同一 Windows 账户的个人数据，外部更改在重新启动后加载。测试使用隔离目录，攻略校验只读内置版本。

### 5.3 未来用户预设（计划，未实现）

- 位置：`%APPDATA%\XuanJiHelper\profiles.json`（Windows），程序目录只读。
- 格式：带 `schema_version` 的 JSON；加载时迁移，不静默丢弃未知字段。
- 写入：临时文件 + `os.replace` 原子替换。
- 合并：字段级覆盖；预设空字段保留系统值，禁止整体替换。
- 预设优先级高于系统推荐，但两者都可查看。

详细语义（overlay 还是单文件、卡牌清单来源、空值/数组规则）见 [ADR](ADR.md) 的待决项。

### 英雄公告与缺失资料

`tools/import_game_data.py` 将 `data/source/hero_updates.json` 的变更叠加到工作簿上，并追加公告新英雄。源表已有英雄保留 ID 和展示素材。新增英雄的 `stats` 来自用户提供的详情面板，导入时复用 `panel_power` 与 `tier_for` 计算强度和评级。未提供难度则 `difficulty` 留空。仅在缺少面板时才采用默认基础分、暂不定级。用户标注与随包数据仍分离。

OCR 名单直接读取合并后的 `heroes.json`。字模覆盖率按名单所需汉字与模板实际拥有的汉字计算，诊断中的 `missing_glyphs` 指整份闭集的缺字，不代表当前画面存在这些字。

### 攻略生成与推荐

- 维护期用 `tools/index_wiki.py` 从已下载的公开 HTML 生成 `data/wiki_index.json`。仅以技能名和流派标签对齐，外部锚点与卡牌 ID 分开。全文留在本机。
- `tools/build_guides.py` 读取逐英雄方案中的 `opening`、`tactic` 和 `mechanic`，生成带来源的 Markdown 与速查表。运行时只加载本地攻略。图鉴、网页推荐、浮窗各自读取完整正文或节选。
- `Advisor.recommend` 用输入中已确认的开放流派匹配攻略头部的两个中文流派名。单系读取“禁用流派与转型”前两项中的对应过渡建议。双系不全时不附原双系检索片段。
- `GuideIndex` 在加载时按词保存各片段的 BM25 得分贡献。查询只累加去重后的词项，同分沿用片段顺序。每次 `Advisor.reload` 仍读取文件，解析结果变化才重建索引。

## 6. 模板分组

`data/recognize/layout.json` 定义：

- `reference_resolution`：当前参考宽度 1800。
- `template_groups`：`hd`（<1920）、`fhd`（1920–2559）、`qhd`（≥2560），参考宽度分别为
  1800 / 1920 / 2560。
- `AssetCache.for_width(client_width)` 选择分组并缓存 bundle；每个分组拥有独立 matcher
  对象（即使模板文件仍共享），`LiveSampler` 在客户区宽度变化时切换，失败保留旧 bundle。

现状：三个分组仍指向同一批 `schools_chroma.json` / `school_runes.json` / `glyphs.json`，
因此这仍是**接线完成、模板未分采**，不能宣称已按 4K 校准。独立 matcher 是为了让后续
重采、缩放参数和失败隔离有明确落点；重采时必须给每组独立模板文件，并加“不同分组文件
不应相同”的测试。

## 7. 品牌资产与启动画面（图标已接入，启动画面未实现）

品牌图标已接入：

- `assets/brand/source.png`：唯一源图，1024×1024 RGBA，透明背景、方形、主体居中；不与
  `data/recognize/` 识别模板混放。
- `assets/brand/app.ico`：一个 ICO 内含 16/24/32/48/64/128/256 七层，`tools/build_release.py`
  通过 PyInstaller `--icon` 传给 exe/资源管理器。
- `assets/brand/window.png`：256×256，`Hud` 启动时用 Tk `iconphoto` 设置窗口图标；
  `agent.set_app_user_model_id("XuanJi.Helper")` 固定任务栏分组。
- `static/favicon.png`：网页控制台 64×64 favicon，由同一源图缩小。
- 启动画面仍未实现：将来用 `--splash`，进入主循环后调用 `pyi_splash.close()`，并加
  `try/except`（该模块只在打包后存在）。内置闪屏文字避免洋红色，它可能被当作透明色。

## 8. 已知限制

- 独占全屏、受保护画面或反作弊渲染可能让截图失败；优先无边框窗口。
- 本机未安装 RapidOCR 时走字模兜底；本地发行包因此明显小于 CI 的 OCR 包。
- 真实帧 holdout 只有 10 组，准确率结论只覆盖这十张图；其中 4 张全屏压力样本和 B/C/D 三组未标注流派。C 已作为真实失败样本入库，并由全名兜底识别。
- `screenshot_2560_80` 在 80 亮度下流派分段曾失败（`run_count 13`）；M3 按 `base_run_w` 缩放最小 run 宽后降到 8，但流派状态仍为 `partial`，且 7 组流派标签未人工核对，不能当作流派回归通过证据。
- 预设功能未实现；当前只有系统推荐。
- 启动画面/代码签名未实现；Windows SmartScreen 可能提示未知发布者。

## 宝物数据契约

`tools/build_treasures.py` 按名称与阶段合并 `data/source/treasures.csv`，生成只读 `data/treasures.json`。`GET /api/treasures` 提供 `choices`、`stages` 与 `treasures`。每件宝物的 `available_stages` 列出全部可选阶段，取值为字符串 `1`、`2`、`3` 的子集，必须与 `effects` 的键一致。首阶段 `round` 为 `null`，选取时机见 `timing`。`/library#treasures` 使用这份数据。原图、校验清单和独立 SQLite 副本不进发行包。

## 主题设置

`settings.json` 的 `theme` 为字符串 `04` 或 `07`，读取缺失或无效值回退到 `04`。共用的 `Runtime` 串行保存设置，Tk 线程从内存同步并重绘，网页经 `/api/status` 初始化后通过 `/api/live` 跟随。切换不触发抓屏与重新评分。

## 开局阶段跟踪

- `LiveSampler` 在有效推荐后开启 50 秒观察期，前台先读阶段标题，再决定是否复用书包指纹。皮肤选择需蓝边和两侧金箭头，宝物选择可用左上己方名补确认。两次相同的闭集精确读数触发 `SELECTED`，阈值 0.85。开局宝物仅在第一阶段名称集合内匹配，排除随机与特权入口，三至四项完整且无重复时发送 `TREASURES`，己方名恢复或超时后发送空列表。
- `Agent` 保留整局候选与已选英雄。随机结果超出原候选时复用本局流派单独生成攻略。短暂 `WATCHING` 不覆盖个人页，识别到新阵容重新比较，游戏窗口消失清空会话。
- `Runtime.live_view` 保存最近一次展示的推荐、当前英雄、宝物和版本号。`GET /api/live?revision=…` 只读同步，版本相同只返回未变化标志。网页主动上传后独立分析，缺少展开面板时尝试复用实时的名牌和书包识别。
