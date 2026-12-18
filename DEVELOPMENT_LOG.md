# DEVELOPMENT_LOG.md

> 开发教训记录：只写**根因**、**正确做法**和证据，不写“今天改了哪些文件”式的流水账。
> 流水账看 git log；这里回答“为什么当时会错、以后怎么避免”。架构背景见
> [ARCHITECTURE](ARCHITECTURE.md)，流程规范见 [RULES](RULES.md)。

## 2026-12-18 浮窗布局和拖动

待机时清空可见浮窗的 last_source 会丢失按钮命中区域，画布残留的像素仍显示按钮。现在仅在隐藏时清空旧内容，可见的对局结果按原逻辑换成待机页。回归测试先触发 IDLE 再从 Tk 画布发出按下和松开事件，验证主题与攻略编辑地址。

按屏幕宽度自动拉伸会把已绘制的 620 像素图片放大到 806 像素，文字也被插值。全画布移动指针使正文看起来随时会拖动。默认按原尺寸显示，固定标题栏与滚动内容分别计算命中区域。

## 2026-12-18 桌面启动

单实例锁直接拒绝第二次启动会让隐藏浮窗的用户误以为点击无效。唤回操作必须只显示，不能切换可见性，否则连续点击可能再次隐藏。

### 2026-12-17 主题与对局状态

主题切换需要同步当前显示的攻略和缓存的候选页，否则点击「切换英雄」会退回旧配色。网页轮询先同步主题，再判断对局版本是否变化。主题属于运行状态，不能在只接收英雄数据的图鉴函数中读取。回归测试覆盖隐藏浮窗切换、返回候选、图鉴和图片完整性接口。

### 2026-12-17 开局画面变化与同一排书包

- Windows 11、Python 3.12.14，用户提供 1 段 2196×1294 录屏。浅色普攻图标仅留下约 30 像素的色带，探测只读到 7 本。仅缺一本时补做窄色带搜索，必须恢复 8 本且间距与中位数的偏差都小于 15%。未调整流派分类阈值和评分。
- 皮肤与宝物画面仍显示同一排书包。先检查阶段再复用指纹，避免停在评分页。抽帧接入采样线程和浮窗控制器，模拟浮窗遮挡。约第 2 秒首选疾影剑卫，16.7 秒确认枯樱石灵，20 秒显示战场补给箱、月色指环、传承之书，31 秒收起候选，保留枯樱石灵攻略。单例不代表实机准确率。
- 名牌检测还会读到「特权解锁」「随机」。仅排除明确的操作项，未知名牌不可当成空位。录屏与原始帧均留在仓库外。

### 2026-12-16 宝物截图与空流派

- 文件顺序不能代表阶段。尸骨项链和兑奖瓶盖各有两张相同的第一阶段截图。按画面的阶段标识核对，295 张改名后逐一复核 SHA-256，保留 293 条效果。图鉴实测按阶段筛选为 98、108、87 种。用户确认阶段清单完整。原先把限定阶段误当成资料缺失，现按可出现阶段筛选并校验每件宝物的效果键。
- 之前推导的流派会影响评分、卡池和浮窗文案。用户已确认两人无推荐流派。下文八系组合复核中，野狼猎手与部落战魂的契合分从 72 变为 30，环境分从 63 变为 55，灵活加分从 2.6 变为 0，总分分别从 74.1、73.2 变为 57.4、56.6。保留原权重和面板估分。空流派不触发全禁惩罚，浮窗用注意事项代替空卡池。

### 2026-12-16 两位新英雄详情与图标补录

- 公告只提供技能，最初缺失的六项属性使两位英雄都使用默认 70 分。收到用户详情截图后，将数值录入公告源数据，按已有面板公式得到野狼猎手 79.8、部落战魂 77.8，均为 B。沿用下文八系组合，两人总分分别从 69.9 变为 74.1、73.2。
- 原导图工具只读取 JPG。截取技能时保留无损 PNG，按原有去底流程输出 128×128 透明图。完整性接口与测试核实 62 张头像和 124 张技能图标均可加载。详情截图不能验证游戏选人名牌，自动识别仍待实图核验。

### 2026-12-16 英雄公告与原始工作簿不同步

- 原导入器依赖 60 行工作簿，重复运行会把面板估算误标成社区示例，并丢弃已导入的图片路径。攻略校验也会把原表之外的有效公告视为错误。公告作为单独输入，保留已有 ID、评级来源和素材，校验原始 60 行及修订后的技能。重建两轮，75 个输出文件逐字节相同。原 60 人只变更公告中的 4 人。
- 野狼猎手的眩晕时长从用户截图核实为 2 秒。两位新英雄面板未知，沿用默认基础分 70，图鉴未定级。白虎移除大招流标签并保留施法后增益，星界增加易伤适配。鬼牌随生命重算面板。评分公式和识别阈值保持原值。
- 使用普攻、大招、急速、易伤、暴击、生命、护盾、闪避八系复核。星界法师由 80.0 到 90.3，白虎射手由 81.4 到 75.9，鬼牌由 68.9 到 68.4，疾影剑卫仍为 80.0。分数只表示该组合的模型输出。
- Windows x64、Python 3.12.14、RapidOCR 1.4.4。`samples/validation` 固定 2 组英雄两次均 6/6，更新前首次 P95 1477.4 ms 超出 1000 ms 门槛，更新后 784.2 ms。`samples/validation/holdout` 10 组两次均 34/34，已标注流派 3/3，P95 由 889.8 到 693.0 ms。未据此推断性能提升。图鉴抽查六人，Tk 测试一人和三人卡片均宽 620。新英雄真实名牌仍未核验。

### 2026-12-16 桌面和控制台的状态、回放与打包

- 根因是入口各建一份推荐引擎，个人编辑覆盖随包资料，回放预选模板后又为纯排名构建整张攻略卡。退出路径还会重复停止服务。改为每个会话复用 `Runtime`，保存后更换索引，个人文件写到当前用户目录，退出统一走幂等清理。
- 单图和序列回放按输入宽度选择模板。`tests/test_live.py` 对照完整推荐验证次序与分数。Windows x64、Python 3.12.14，`samples/draft_001.png` 同一份三英雄识别结果，11 轮每轮 50 次。`build_result` 每次中位耗时从 0.4496 ms 降至 0.0286 ms，约 15.7 倍，只计结果组装，不含截图、识别和显示。
- 本机使用 RapidOCR 1.4.4 和 OpenCV 5.1。212 项测试和 26 个子测试通过，2 组固定样本英雄 6/6，P95 为 765.68 ms，未标注流派。10 组真实回放英雄 34/34，P95 为 701.63 ms，流派仅 3 组有标签，3/3 正确。两条回放命令、严格样本校验、60 篇攻略与原表核验通过。
- 实测 Tk 主循环、控制台状态、图鉴、攻略编辑页和退出。PyInstaller 构建通过，核对 ZIP 与 SHA256，含 60 篇内置攻略及 3 个 ONNX 模型。签名、真实游戏内热键、置顶与胜率未核验。

### 2026-12-15 攻略可用性和查询耗时

- 根因是评分只考虑开放流派，但文案直接取了默认双系开局。浮窗只展示前两条理由和第一条开局，英雄专属建议可能根本看不到。检索还在每次查询时重新统计词频。
- 正确做法是单独判断攻略所需的两系，把可执行选择放在第一条，单系显示过渡方案。预先计算 BM25 贡献，攻略未改动时复用索引。对文本快照统一 LF 再计算摘要，工作簿仍按字节核对。
- 证据见 [复核与性能记录](docs/攻略知识库维护README.md) 和 `tests/test_wiki_guides.py`。实战胜率、在线 CI 未核验。

## 记录格式

```text
### YYYY-MM-DD 标题
- 现象：
- 根因：
- 正确做法：
- 证据：
- 状态：已修复 / 部分完成 / 未解决
```

判定标准：一条记录如果不能指导下一次改动，就不该写进来。

## 2026-11-18 模板分档“有函数、无真实接线”

- **现象**：`layout.json` 已写 hd/fhd/qhd，函数和单测也能过，但实时识别仍像只有一套参考
  宽度；复核报告据此认为分档“部分完成（未接入）”。
- **根因**：能力只做到“函数 + 单测”层，没有一条测试证明 `agent`/`LiveSampler` 真的调用
  了它；后来虽然接入了 `AssetCache`，仍缺少源码级守卫，重构可以悄悄绕开。
- **正确做法**：新增能力必须同时交付“实现 + 实时链路引用 + 端到端或源码级测试”。只在
  `app` 里写函数、再配一个单测，不算完成。`tests/test_template_groups.py` 现在断言
  `agent.py` 含 `AssetCache(`、`asset_provider=self._live_assets_for_width` 和
  `.for_width(client_width)`。
- **证据**：`e2a1cdb feat: select recognition templates by resolution group`；
  `tests/test_template_groups.py::AssetCacheTest::test_live_agent_uses_the_resolution_aware_cache`。
- **状态**：接线已修复；模板仍共用同一批文件，见下一条。

## 2026-11-19 holdout 可能被“同屏连拍/旧图”充数

- **现象**：holdout 曾只有空目录；如果为了凑门槛把旧验证图复制进来，或连续截同一画面，
  指标会很好看，但样本并不独立。
- **根因**：导入器只按文件名/数量判断，没有校验图片内容；CI 只要求 `--min-cases 2`，
  固定验证集和 holdout 也容易混着算。
- **正确做法**：真实帧去重必须看**解码后的像素摘要**（同一帧换 PNG/JPEG 编码也要识别），
  再叠加“分辨率 + 英雄 + 流派”完全相同的拒绝规则；holdout 单独一个 `meta.json`，CI 单独
  一步，门槛用 `--min-cases` 显式写出。不能为了凑 10 组造图。
- **证据**：`tools/import_validation.py` 的 `image_digest` / `_existing_digest` /
  `_same_labels`；`tests/test_validation_import.py` 的重复内容、同尺寸同标签用例；
  `.github/workflows/ci.yml` 的 holdout 步骤。
- **状态**：防重复已完成；真实样本 10 组（新增 4 张 1080p/1600p 全屏截图和 4 张 2560×1390 四英雄截图），已达门槛；C 组作为“极寒掌控者”真实失败样本入库。

## 2026-11-19 三个模板组指向同一套 1800px 模板

- **现象**：`hd`/`fhd`/`qhd` 分组存在，但都指向 `schools_chroma.json`、
  `school_runes.json`、`glyphs.json`，`reference_width` 都是 1800。
- **根因**：先加了分组元数据和选择逻辑，没有同步采集各分辨率模板；更危险的是，如果测试
  只比较“三组都能加载”，就会把“三组完全相同”锁成正确行为。
- **正确做法**：每组独立采集模板、独立 `reference_width`；测试必须断言不同分组指向不同
  文件（或在显式共享时有白名单理由），并保留 hd 回退和警告日志。完成前不对外宣称 4K
  已校准。
- **证据**：`data/recognize/layout.json`；`tests/test_template_groups.py` 当前仍允许共享，
  因为模板尚未分采；`docs/ROADMAP.md` 记录为待办。
- **状态**：未解决（接线完成，模板未重采）。

## 2026-11-18 窗口版打包后启动即崩溃

- **现象**：PyInstaller `--windowed` 打包的 exe 启动后立刻退出；源码运行正常。
- **根因**：窗口模式下 `sys.stdout` / `sys.stderr` 为 `None`，代码里的 `print` 触发
  `AttributeError`，而窗口模式没有控制台可看 traceback。
- **正确做法**：入口最先调用 `ensure_std_streams()`，把缺失的标准流重定向到 `os.devnull`；
  打包冒烟测试必须实际启动 exe，不能只检查文件存在。
- **证据**：`agent.py` 的 `ensure_std_streams`；`0352312 fix: keep windowed builds from
  crashing on missing stdio`；`tests/test_agent_streams.py`。
- **状态**：已修复。

## 2026-11-18 识别完成后浮窗持续闪烁

- **现象**：自动识别出结果后，浮窗仍反复在“结果/已就绪”之间闪，尤其选人动画未完全静止时。
- **根因**：两处叠加。其一，`LiveSampler` 在探针看到 `WATCHING` 时清空上一轮已接受结果，
  瞬时动画导致反复 5 帧重采；每次重采都要隐藏浮窗。其二，`Agent` 在 `WATCHING`/`STALE`
  时立刻用 `show_ready()` 替换分析卡，形成“结果→就绪→结果”的视觉跳变。
- **正确做法**：瞬时 `WATCHING` 保留上一轮已接受结果，只有 `IDLE` 才清空；展示层加宽限期
  （`LIVE_READY_GRACE_SECONDS = 4.0`），持续丢失超过宽限期才回到就绪；回到同一选人界面时
  恢复上一张分析图。不要把“单帧探针失败”等同于“界面消失”。
- **证据**：`987054e fix: debounce live HUD state flapping`；
  `tests/test_live_hud_state.py`；`tests/test_sampler.py::test_watching_keeps_last_accepted_round`。
- **状态**：已修复。

## 2026-11-19 CI 发行包比本地大很多

- **现象**：GitHub Release 的 zip 约 123 MB，本地构建约 43 MB。
- **根因**：CI 安装完整 `requirements.txt`（含 RapidOCR/OpenCV），PyInstaller 会收集其原生
  库；本机未安装 RapidOCR，走字模兜底，所以包小。这不是打包脚本漏文件。
- **正确做法**：文档同时写清两种包的差异和 OCR 可用性，不把“包小”当成优化成绩，也不把
  “CI 包大”当成缺陷；用户下载页说明包含 OCR、体积较大。
- **证据**：`.github/workflows/release.yml`；`docs/RELEASE.md`；Release v0.2.3 资产大小
  123,146,873 字节；本地 zip SHA256 `a34c45fb...`。
- **状态**：已记录，非缺陷。

## 2026-11-21 文档与实际仓库不一致

- **现象**：复核报告写“现有 UI 是 PyQt”；README 链接了不存在的 `docs/ARCHITECTURE.md`；
  仓库没有 PRD/RULES/ARCHITECTURE/DEVELOPMENT_LOG/PLAN/ADR 六件套。
- **根因**：文档按印象或旧报告写，没有先核对依赖、目录和入口；也没有测试防止文档链接失效。
- **正确做法**：写文档前先读 `requirements.txt`、入口、目录和测试；六件套放仓库根目录，
  README 用根目录链接；“PyQt”这类技术判断必须有依赖或代码证据。新增
  `tests/test_repo_hygiene.py` 检查六件套存在、README 链接和关键契约。
- **证据**：`tests/test_repo_hygiene.py`；根目录六份文档；`requirements.txt` 仅
  numpy/Pillow/rapidocr。
- **状态**：已修复。

## 2026-11-23 M2 调试浮层的坐标空间与大图适配

- **现象**：第一版调试预览把底部模板框画到了屏幕左上方，OCR 框整体偏高；直接打开 2560×1390
  截图时浮层比 1080p 屏幕还大，底部被裁掉。
- **根因**：`runs` / `plate_boxes` / `glyph_boxes` 都是相对各自 ROI 的局部坐标，绘制层当成了
  客户区绝对坐标；`DebugOverlay` 直接使用原图，没有按屏幕工作区缩放。
- **正确做法**：`build_debug_frame` 分别加上图标条/名牌 ROI 的左上偏移；`DebugOverlay` 用
  `fit_debug_image` 缩放到屏幕 90%×85%，而保存 PNG 仍用原图。坐标空间必须有测试断言，
  不能只看“有没有框”。调试模式独占屏幕，主浮窗让位；Esc/关闭必须通过回调恢复 HUD，
  否则用户会只剩一张无法操作的调试图。
- **证据**：`app/vision/debugframe.py`、`app/overlay/debug.py`、
  `tests/test_debug_overlay.py`；本机 GUI 冒烟（临时截图已清理）。
- **状态**：已修复；M2 调试浮层可用。

## 2026-11-23 M1 回放复用输入层，pytest 只作开发依赖

- **现象**：已有 `FrameSource`/`ImageFrameSource`，但真实图回归没有统一入口；测试直接喂数组，
  无法从用户截图复现同一条识别链路。
- **根因**：输入抽象只服务实时线程，离线验收另走 `tools/live_recognize.py`，缺少 fixtures
  契约和自动发现；把 pytest 当成可选工具，导致收集范围不固定。
- **正确做法**：`app/live/sources.py` 只做无逻辑别名（`CaptureSource = FrameSource`、
  `StaticFrameSource = ImageFrameSource`），`app.replay`/`python -m app --replay` 走同一协议；
  fixtures 的期望标签是唯一来源，旧 holdout 只保留引用。pytest 放 `requirements-dev.txt`
  （`-r requirements.txt` + 精确锁版本），CI 分两步安装，PyInstaller 显式
  `--exclude-module pytest/_pytest/tests/test`，不让测试依赖进入发行包。
- **证据**：`app/live/sources.py`、`app/replay.py`、`app/__main__.py`、
  `tests/fixtures/`、`tests/test_replay.py`、`tests/conftest.py`、`requirements-dev.txt`、
  `tools/build_release.py`。
- **状态**：已实现；fixture 10/10，缺口 0，阈值只升不降；10 组 holdout 已接入 CI，门槛 8（保留 2 组余量）。

## 2026-11-23 “极寒掌控者”首字被 top5 挡掉

- **现象**：真实截图 C 的第一位英雄是 `极寒掌控者`，字模却返回 `null`；其他三位英雄正常。
- **根因**：`极` 是合法字模，但 16×16 紧裁切 + 游戏字体描边让它的最高分排到第 50，未进
  首字 top5；旧规则要求每个字都在 top5，整名被否决。按 top5 排名补字模或放宽 top5 都会把
  特殊名牌也放进候选，不能解决精度问题。
- **正确做法**：保留 top5 主路径；主路径找不到唯一名字时，按完整英雄名的逐字模板最高分
  重排，再要求绝对分数 ≥130、领先第二名 ≥20。真实名最低 147，特殊名牌最高 115，阈值有
  可解释间隔；C 组作为真实失败样本入库，而不是用 C 训练模板。
- **证据**：`app/vision/glyphs.py` 的 `_fallback_name`、`FULL_NAME_MIN_SCORE`、
  `FULL_NAME_MIN_MARGIN`；`tests/fixtures/expected/screenshot_2560x1390_c.json`；
  `tests/test_replay.py::FixtureDiscoveryTest::test_low_rank_character_is_recovered_by_full_name_fallback`。
- **状态**：已实现；10 组真实 fixture 全部通过，低于 10 组不得据此宣称全面达标。

## 2026-11-24 “关闭时零开销”只有描述，没有测量

- **现象**：M2 文档写“关闭时识别路径零额外开销”，但测试只证明 `_maybe_debug` 在禁用时
  提前 return，没有同一批 fixture 的开/关耗时对比。
- **根因**：把“代码路径看起来没做事”当成“可测的开销为零”；没有基准就容易在后续重构中
  悄悄把截图、建帧或 Tk 调用移到开关之前。
- **正确做法**：固定 N≥20 的真实 fixture A/B；关闭路径的 hook 成本要与识别耗时同量级比较，
  只构建 `DebugFrame` 的插桩开销设 5% 中位预算。调试窗口、截图和 PNG 保存属于“调试开启”
  的显式成本，不混进“识别路径零开销”的结论。
- **证据**：`tests/test_debug_benchmark.py`；当前 N=21，off 中位 276ms，on 中位 278ms，
  插桩开销 0.55%；禁用 hook ≈0.08µs/次。
- **状态**：已补测量；基准进入 pytest，CI 每次执行。

## 2026-11-24 holdout 的“10 组”不等于“10 组流派断言”

- **现象**：holdout 有 10 组，但只有 draft001、draft002、A 三组有非空 `schools`；其余 7 组
  的流派字段是 `null`。CI 绿灯实际主要验证英雄名，流派只覆盖 3 组。
- **根因**：门槛只数用例条数，不数每条上被断言的字段时间；`run_count 13` 这类流派缺陷
  没有足够的非空标签接住。
- **正确做法**：准确率报告同时输出 `schools_total` / `schools_unlabeled` /
  `schools_accuracy`，并在 CI 日志打印“schools_labeled=N/cases”；要么补人工流派标注，
  要么明确当前流派覆盖不足以证明回归。不能把用例数当成断言维度数。
- **证据**：`tools/run_accuracy.py` 的 `compute_metrics` / `[accuracy]` 汇总；
  `tests/test_accuracy.py` 的流派覆盖测试；当前 3/10。
- **状态**：度量已加；7 组流派标签仍待人工补，不能用猜测填。

## 2026-11-24 M3 标注和模板分组的“身份”

- **现象**：归一化标注如果另建目录，会与 `tests/fixtures/expected/` 形成第二套标签源；
  三个分辨率组如果继续共享 matcher，跨分辨率问题会被“同一对象”掩盖。
- **根因**：把“文件相同”当成“行为相同”；把“分组存在”当成“缩放已实现”。
- **正确做法**：annotation 只存在 expected JSON 的可选块；`app.vision.annotation` 负责
  0–1 校验、缩放和原子写回；每组独立 matcher + 独立 `reference_width`，但明确模板文件
  仍共享，不宣称 4K 校准；2560 图标条按 `base_run_w` 缩放最小 run 宽，过滤细碎高光。
- **证据**：`app/vision/annotation.py`、`tools/annotate_fixture.py`、
  `tests/test_annotation.py`、`tests/test_scaling.py`、`tests/test_template_groups.py`。
- **状态**：M3 归一化标注、跨分辨率断言、2560 run 数修复已完成；独立模板重采仍未做。

## 2026-11-26 浮窗遮挡图标条被误判成“换人”

- **现象**：已经显示识别结果后，浮窗仍周期性闪一下；日志里并没有新英雄。
- **根因**：`_last_icons` 是隐藏浮窗后采到的干净帧，下一次探针却是在浮窗可见时抓的。
  多英雄浮窗底部会压住图标 ROI 的上沿，遮挡本身足以超过 `diff_ratio` 的 0.008 阈值，
  于是每个探针都触发一次 5 帧抓取；每次抓取都要隐藏/恢复浮窗。
- **正确做法**：探针比较前用 `roi_overlap_rects` 把浮窗屏幕矩形与图标 ROI 求交，
  再用 `diff_ratio_masked` 排除交集；浮窗位置从 `Hud.last_position` / `last_image` 的缓存读取，
  不在抓帧线程碰 Tk。不要靠“禁止用户把浮窗拖到图标上”来规避。
- **证据**：`app/live/stability.py`、`app/live/sampler.py`、`agent.py`、
  `tests/test_sampler.py`（遮挡合成源只抓一次）、`tests/test_live_hud_state.py`（ROI 交集）。
- **状态**：已修；浮窗仍会在第一次需要抓新结果时短暂隐藏，这是抓干净帧的必要成本，
  但不再因结果不变而周期性闪。

## 2026-11-26 启动菜单把“可选网页”变成必经步骤

- **现象**：用户双击启动器后先看到一个 1/2/3/4 菜单；只想用浮窗时也要先选择，网页攻略库
  和浮窗入口被混在同一个启动决策里。
- **根因**：把“浮窗 + 网页 + 设置”当成启动模式，而不是把网页当成浮窗里的按需功能；
  启动器承担了入口分发，界面里没有直达入口。
- **正确做法**：启动器只负责找 Python 并直接启动 `agent.py`；浮窗右上角提供
  「设置 / 攻略库」按钮，点击后用 `/?open=guides` 直达网页的攻略编辑弹窗；启动时不自动
  打开浏览器。网页仍是本地服务，不影响“离线可用”。
- **证据**：`启动助手.bat`（无 `choice`/菜单）、`agent.py::open_guide_editor`、
  `app/overlay/hud.py` `settings_button`、`static/app.js` 的 `?open=guides` 分支、
  `tests/test_launcher.py`、`tests/test_guide_editor.py`。
- **状态**：已实现并测试；HUD 按钮在 1920×1080 下为 118×24，位于右上角。
- **启动器回归（2026-11-27）**：重写后的 `.bat` 曾以 LF-only 保存，`cmd.exe` 解析 `%PYTHON_EXE%`
  和中文 `echo` 行时出错，浮窗没有启动。批处理必须用 CRLF；启动器正文改为 ASCII，中文提示
  交给 Python 输出。`tests/test_launcher.py` 增加 CRLF 与无全角括号守卫。

## 2026-11-30 品牌图标只有一个源图，exe/窗口/网页各走各的入口

- **现象**：图标需求容易被理解成“要交很多张图”，实际应用图标只需要一张 1024×1024 RGBA
  源图；但 exe 图标、Tk 窗口图标和网页 favicon 是三套加载路径，只换其中一个会看起来“没生效”。
- **根因**：把“图标文件”当成“图标已接入”；PyInstaller `--icon` 只影响 exe/资源管理器，
  `overrideredirect` 浮窗的 Tk 窗口图标要 `iconphoto`，任务栏分组还要 AppUserModelID；
  网页 favicon 又由静态目录提供。
- **正确做法**：源图只交付 `assets/brand/source.png`；由它生成一个七层 `app.ico`、一个
  256×256 `window.png` 和 `static/favicon.png`。`tools/build_release.py` 传 `--icon`，
  `Hud` 启动时 `iconphoto` 并保留 PhotoImage 引用，`agent.main` 设置
  `XuanJi.Helper` AppUserModelID。生成物不手工改。
- **证据**：`assets/brand/README.md`、`tests/test_brand_assets.py`、`tests/test_release.py`、
  `app/overlay/hud.py`、`agent.py`、`static/index.html`。
- **状态**：图标已接入并测试；启动画面仍未实现。

## 2026-11-30 快捷方式图标显示成白纸/通用箭头

- **现象**：`.lnk` 的 `IconLocation` 已指向 `assets/brand/app.ico`，但资源管理器仍显示通用快捷方式图标。
- **根因（两处）**：
  1. Pillow 默认把 ICO 的每一层写成 PNG；Windows 资源管理器和 `System.Drawing.Icon` 对非 256 层的
     PNG 编码支持不一致，读取失败后退回通用图标。导出必须加 `bitmap_format='bmp'`。
  2. `WScript.Shell` 写入的 `IconLocation` 不会正确处理**带空格的目录**；项目路径
     `C:\Users\garcey\Desktop\DSH project\...` 含空格，快捷方式解析图标失败。复制到无空格的用户目录后正常。
- **正确做法**：`app.ico` 用 BMP 层导出；`tools/create_shortcut.py` 将图标复制到
  `%LOCALAPPDATA%\XuanJiHelper\app.ico`（若路径仍含空格则退回 `%PUBLIC%\XuanJiHelper`），再写入 `.lnk`。
- **证据**：`System.Drawing.Icon`/`SHGetFileInfo` 取出的快捷方式图标已显示人物；`tests/test_shortcut.py`、
  `tests/test_brand_assets.py` 校验无空格缓存路径和 BMP 层。
- **状态**：已修复并核验；`.lnk` 不随仓库提交。

## 2026-11-30 快捷方式不是“复制一个 exe”

- **现象**：用户希望像 ok-ww 一样从桌面快捷方式启动；直接复制 `启动助手.bat` 仍会闪黑框，
  且换机器后 `pythonw` 路径不同。
- **根因**：`.bat` 只是控制台入口，不是桌面应用入口；快捷方式需要单独设置目标、参数、
  工作目录和图标，且 `pythonw.exe` 不弹控制台。
- **正确做法**：`tools/create_shortcut.py` 用 PowerShell `WScript.Shell` 生成 `.lnk`；
  默认目标为当前解释器旁的 `pythonw.exe`，参数指向仓库的 `agent.py`，工作目录为仓库根，
  图标为 `assets/brand/app.ico`；`--packaged` 可改为指向打包 exe。批处理保留为调试入口。
- **证据**：`tools/create_shortcut.py`、`tests/test_shortcut.py`、
  `C:\Users\garcey\Desktop\选技大乱斗助手.lnk`（目标/参数/工作目录/图标已核验）。
- **状态**：已创建并测试；快捷方式不随仓库提交，换机器需重新运行脚本。

## 2026-12-02 品牌图标来源不能只写在 README 里

- **现象**：品牌图标同时出现在 exe、任务栏、快捷方式和 favicon；复核指出源图是具象人物，
  却没有记录作者、生成方式和授权，且 1024 源图随发行包分发。
- **根因**：架构图只写了“品牌图标”四个字，把资产来源当成了不需要决策的实现细节；发行包
  又用 `assets/**` 整目录复制，源码资产和运行资产没有分开。
- **正确做法**：项目所有者确认源图由本人用 AI 生成、可随项目分发，记录到
  `docs/ART_ASSETS.md` 与 ADR-013；只授权 `assets/brand/` 和 favicon，`data/art` 不因此
  被重新授权；`tools/build_release.py` 显式排除 `assets/brand/source.png`，测试断言它不在
  zip 中。快捷方式改用明文 PowerShell `-Command`，去掉 `-EncodedCommand` + 绕执行策略组合。
- **证据**：`docs/ART_ASSETS.md`、`ADR.md` ADR-013、`tests/test_release.py`、
  `tests/test_shortcut.py`、`tests/test_brand_assets.py`。
- **状态**：品牌图标风险关闭；`data/art` 的游戏素材合规仍是独立挂账，不随本条目一起关闭。

## 2026-12-02 OCR 少检名牌时不能把英雄槽位截断

- **现象**：本机未装 RapidOCR 时 4 英雄 fixture 全部通过；CI 装上 RapidOCR/OpenCV 后，
  2560×1390 的 A/B/C/D 只返回前两个英雄，4 个测试同时失败。
- **根因**：OCR 路径以 `detect_plates` 返回的框数作为候选长度；OpenCV 在宽屏上漏检后两块
  石质名牌时，候选只有 2 个。字模兜底只回填已有候选，不会把第 3/4 个槽位补回来；随后
  又按“尾部空白”裁掉，最终把 4 英雄误报成 2 英雄。字模兜底本身并没有漏。
- **正确做法**：OCR 未读到特殊名牌（没有硬边界）且候选不足时，先用字模分组扩展到
  `MAX_HEROES`，再逐槽回填；读到“特权解锁/随机”时仍以特殊牌为界，不向后扩展。新增
  `test_glyph_recovers_slots_ocr_never_detected` 覆盖“OCR 只返回 2 个框、字模能读 4 个”的
  真实失败形态。
- **证据**：`app/vision/ocr.py` 的扩展/回填逻辑、`tests/test_dynamic_heroes.py` 回归；
  本地 pytest 187 项通过，CI 修复后复跑确认。
- **状态**：已修复；这是运行时识别修复，不是放宽测试。

## 2026-11-21 “未核验”不是免责声明
