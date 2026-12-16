# 攻略知识库维护README

知识库包含62位英雄的主副流派方案、每系18种候选卡的优先级，以及13流派的基础值和原始描述模板。英雄按[公告修订](../data/source/hero_updates.json)补录。原始数据基于仓库提交`2922416928acb75c3059f9aae677d81ea63bfd6b`，社区检索截至2026-11-09。

阅读入口：[全英雄构筑速查](全英雄构筑速查.md)、[网站版与浮窗完整教程](网站版与浮窗助手版完整教程.md)、[规则核对](规则与数据核对.md)、[社区来源及版本差异](社区来源与版本差异.md)。

网页编辑只更新 `%APPDATA%\SkillLegendsHelper\guides` 下的个人攻略。要更新随包内容，请维护生成器输入，运行生成脚本和 `python tools/verify_guides.py`。校验器跳过个人稿，使用 `requirements-dev.txt` 中的 `openpyxl` 核对原表。

## 文件职责

|文件或目录|用途|
|---|---|
|`data/guides/`|62篇可由原项目直接加载的Markdown攻略|
|`data/curated_plans.json`|逐英雄的流派、判定依据、核心卡、例外和来源引用|
|`data/sources.json`|社区与官方链接、日期、用途和版本限制|
|`data/hero_builds.json`|生成的完整卡池、分品阶顺序和共享卡去重结果|
|`data/build_audit.json`|生成时的资料哈希、数量和证据边界|
|`data/guide_validation.json`|最近一次原表、文档和检索核验的结果|
|`docs/流派卡池/`|13流派的完整基础卡池目录|
|`tools/build_guides.py`|带分步骤注释的生成器，使用Python标准库|
|`tools/verify_guides.py`|带分步骤注释的核验器，读取Excel需要openpyxl|

## 公开百科快照

正常重建不需要网络。更新来源时，只下载公开页到新的本机目录。下面的脚本会在 HTML 旁写入同名 JSON 全文，并替换仓库中的锚点索引。请检查差异，尤其是同名技能的数值、触发条件及版本标记。更新生成日期前要同步复核方案。

```powershell
$folder = New-Item -ItemType Directory -Path ".buildtools/wiki-$(Get-Date -Format yyyyMMdd-HHmmss)"
curl.exe -fsSL https://arena.shangworlds.com/wiki.html -o "$folder/wiki.html"
python tools/index_wiki.py "$folder/wiki.html"
```

## 更新与生成

公告字段在 `data/source/hero_updates.json` 维护，修改后先运行 `python tools/import_game_data.py`。再修改`data/curated_plans.json`中的方案与`data/sources.json`中的来源；需要调整卡牌理由或排序时，再改`tools/build_guides.py`。不要修改源表以迎合既有攻略。

```powershell
# 步骤1：进入项目根目录，按自己的实际路径修改。
Set-Location 'D:\Games\Skill-Legends-Helper'
# 步骤2：生成62篇攻略、13个流派目录、导航和审计记录。
python -X utf8 tools/build_guides.py
# 步骤3：检查生成差异，保存自己认可的内容后再提交。
git diff --stat
git diff -- data/guides docs
```

生成器会覆盖它负责的Markdown和JSON。手工在网页改过攻略时，应先把需要保留的内容同步到方案或生成器；原始英雄、卡牌JSON和Excel不会被改写。

生成器支持可选`--install-to`，用于把生成结果写入另一个已有项目。目标同名攻略会先备份到`data/guide_backups/时间戳/`，文档也会同步；目标必须包含`app/kb/guides.py`和`data/heroes.json`。安装前应自行核对目标数据版本。

## 核验方法

```powershell
# 步骤1：为当前Python安装原表核验依赖；日常使用助手不需要openpyxl。
python -m pip install openpyxl
# 步骤2：核对Excel与JSON、每系14/3/1候选池、相对链接和知识库检索。
python -X utf8 tools/verify_guides.py
# 步骤3：运行项目原有测试，检查识别、推荐、资源与接口。
python -m pytest -q
```

核验器默认检查当前仓库，也支持`--repo`指定已安装同一批攻略的另一份项目。任一检查失败会返回非零退出码，并在`data/guide_validation.json`中列出失败原因。检查以代码运行后写出的记录为准。

## 2026-12-15 项目复核与性能记录

**链路。** 实时模式采集局部画面，经稳定帧、OCR 闭集校正、流派匹配后进入 `Advisor.recommend`，浮窗用 Pillow 绘制并在 Tkinter 中滚动。手动截图还会调用 `Advisor.reload`。网页图鉴从 `/api/guide` 读取正文，网页推荐与浮窗共用推荐代码。评分表中有 11 位英雄没有同时列出攻略双系，构筑建议和原有评分保留独立依据。识别、游戏表、评分权重与核心卡排序不变。

**测法。** Windows 11 26300、项目启动器 Python 3.12.14，基线提交 `1438dee`。同进程交替执行新旧版本，以下为中位数，单位毫秒。索引对照使用相同的新版 60 篇攻略、1,023 个片段，逐项断言搜索结果含顺序和分数相同。推荐按攻略加载顺序取连续三人，循环 60 组各三次，使用 `tests/test_kb.py` 的开放和禁用流派。

|任务|次数|原版|新版|变化|
|---|---:|---:|---:|---:|
|仅建索引|10|51.762|69.929|多 18.17 ms|
|无修改时重新加载 Advisor|20|66.407|12.305|快 5.40 倍|
|全库按卡名查询|156|10.148|0.08435|快 120.31 倍|
|全库按英雄名加“开局 抓牌 克制”查询|60|10.223|0.0936|快 109.22 倍|
|限定英雄检索推荐依据|300|0.3072|0.07265|快 4.23 倍|
|三英雄推荐，仅替换索引|180|0.57355|0.33405|快 1.72 倍|
|三英雄推荐，原版代码和攻略对比新版|180|1.1557|0.3311|快 3.49 倍|

最后一行核对了排名、分数、分项和核心卡。新版在双系不齐时跳过双系依据，减少的工作量也计入这行。以上均不含截图、识别、绘制或网络耗时。全库搜索达到百倍的结果不能外推至整套助手。

**回归。** `samples/validation` 固定集 2 张，英雄 6/6，流派无标注，P95 394.84 ms。`samples/validation/holdout` 10 张，英雄 34/34，有标注的流派组合 3/3，P95 418.41 ms。样本只说明本次回归结果。单图回放、图鉴神秘法师正文及三人浮窗渲染已抽查。真实游戏、全局热键和置顶未核验。

## 规则与证据范围

技能和卡牌数值以源表为准；社区讨论按来源和日期标注，历史帖子不作为当前版本强度榜。尚无对应英雄的近期讨论时，方案明确属于机制推导。

源表没有完整品阶倍率表；11张卡的`{valN}`模板保留待核实。双流派归属可由源表确定，双系经验分配、单边禁用后的可获取性等细则保留不确定性。14／3／1是候选卡种结构，不代表玩家必须买满18张。

评分、主副系权重和界面的简短核心卡仍沿用原程序；本知识库不自动替代评分模型。未验证真实游戏胜率、桌面置顶、全局快捷键或全部英雄截图；原项目测试中的示例识别通过不等于所有实战界面都能识别。
