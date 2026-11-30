# 任务书：NVIDIA 显卡库补全全系列（含老卡、计算卡、专业卡），并修复 H100/H200 不入库的问题

## 0. 背景与范围

**用户原始需求**（`.ai-runs/task-mdjoq3WP/request.md`）：
> 请解决问题，并让 NV 的所有显卡显示在列表，包括计算卡，以及很久以前的老卡，包括但不仅限于 8800GT 这样的显卡，就是不仅仅只是 GeForce 系列。

**“请解决问题”指的是**：上一轮审查（`.ai-runs/task-OJB489v7/review.md` 问题 1）已确认，H100/H200 官网表格的显存格只写了 `80GB`、`94GB`、`141GB`，没有写显存类型。所以 `memory_variants` 抛出 `Ambiguous memory type`，四个计算卡变体一条也不入库，NVIDIA 同步一直显示 `partial`。

**本次范围**：
- NVIDIA 桌面卡（GeForce、TITAN）
- 工作站卡（Quadro、RTX A / Ada / PRO）
- 数据中心与计算卡（Tesla C/M/K/P/V/T、A/L/H/B 系列）
- 起点暂定 GeForce 8 系列（2006 年，即 8800 GT 所在的 Tesla 架构），见假设 A2。
- 笔记本（Mobile）卡暂不在范围内，见假设 A3。
- AMD 和 Intel 的行为不能有任何变化。

---

## 1. 用户操作与预期结果

| # | 用户操作 | 预期结果 |
|---|---|---|
| 1 | 运行 `py collector.py --brand nvidia`（只预览） | JSON 里同时有在线采集的 GeForce 记录、H100/H200 四个变体，以及本地目录里的老卡、专业卡和计算卡记录，例如 `NVIDIA GeForce 8800 GT [512 MB GDDR3]`、`NVIDIA Tesla V100 ... [16 GB HBM2]`。 |
| 2 | 运行 `py collector.py --brand nvidia --save`，或在桌面程序里点“同步 NVIDIA” | 记录写入 `hardware.db`。官网页面全部成功时，`sync_logs` 为 `success`，不再因 H100/H200 一直是 `partial`。 |
| 3 | 断网时同步 NVIDIA | 在线页面全部失败，但本地目录里的记录仍然入库。状态为 `partial`，跳过原因里写清楚是哪个网址失败。 |
| 4 | 打开桌面程序 → NVIDIA | 首页卡片的“N 款 GPU”数量明显增加。侧栏有“桌面端 / 工作站 / 数据中心”三个分组，每组下列出各系列，例如“GeForce 8 系列”“Quadro FX 系列”“Tesla 系列”“H 系列”。 |
| 5 | 搜索 `8800`、`tesla`、`v100`、`gddr3`、`512mb`、`hbm3e` | 每个词都能搜到对应型号。 |
| 6 | 点开 8800 GT 卡片 | 显存显示 `512 MB GDDR3`（不是 `0 GB`，也不是 `--`），位宽显示 `256 bit`。 |

---

## 2. 已读文件与现有数据流（全部是现有代码）

### 2.1 采集：`collector.py`
- `NVIDIA_URL`（第 20 行）：GeForce 对比页。这个页面只列出近几代 GeForce，**这就是列表里只有 GeForce 的根本原因**。
- `NVIDIA_DATACENTER_URLS`（第 21–24 行）：只有 H100 和 H200 两个页面。
- `memory_variants(value)`（第 154–173 行）：
  - 只认 `(\d+)\s*GB` 这样的整数 GB，`512 MB`、`1.5 GB` 都会抛 `Unrecognized memory capacity`。
  - 没有显存类型时抛 `Ambiguous memory type`。
  - 返回值是 `[(size_gb, type)]`。
- `records(...)`（第 176–219 行）：
  - 生成 `product_id = f"{vendor}-{slug(model)}-{size}gb-{kind}"`，以及 `model = "... [N GB TYPE]"`。
  - 字段有 `vram_gb`、`vram_type`、`bus_bits` 等。
  - `require_bus` 决定缺位宽时是否抛异常。
  - 通过 `extra_fields` 可以传入 `series` 和 `form_factor`。
- `parse_nvidia`（第 295–321 行）：表头靠 `"GeForce" in c` 识别。
- `_datacenter_records` 和 `parse_nvidia_datacenter`（第 324–385 行）：
  - 只读 `Memory Type` 行或显存格里写明的类型。
  - 一个变体都没生成时，抛 `No complete NVIDIA data center rows found`。
- `collect_nvidia(page)`（第 597–612 行）：依次处理三个网址，每个网址的失败记入 `skipped`。如果 `output` 为空就抛 `RuntimeError`。
- `collect_gpus`（第 661–702 行）：
  - 同一批里 `product_id` 相同但内容不同时，抛 `Conflicting product ID`（第 681–683 行）。**所以合并去重必须在 `collect_nvidia` 内部完成。**
  - 根据 `warnings` 是否为空，决定状态是 `partial` 还是 `ok`。
- `collect_and_save_gpus`（第 705–735 行）：用 `product_id.split("-",1)[0]` 按品牌分组，然后调用 `database.save_gpus(..., skipped=len(warnings))`。

### 2.2 入库：`database.py`
- `SCHEMA_VERSION = 2`（第 10 行）。`MEMORY` 正则（第 19 行）是 `GDDR[0-9]+X?|DDR[0-9]+|HBM(?:[0-9]+E?)?`，已经能识别 GDDR3、DDR2、HBM2、HBM2E。
- `MEM_SUFFIX` 和 `KEY_SUFFIX`（第 20–21 行）只认 `[N GB TYPE]` 和 `-Ngb-type` 这两种写法。
- `_series`（第 77–92 行）：
  - NVIDIA 只识别 `GeForce (RTX|GTX) NN..` 和 `GH|GB|H|B` 开头的型号。
  - `GeForce 8800 GT`、`Tesla V100`、`Quadro FX 5800` 都会得到 `None`，界面上显示为“其他系列”。
- `_gpu_form`（第 95–102 行）：
  - `DATACENTER_MODEL` 只认 `GH|GB|H|B`，所以 A100、V100、T4 会落到默认的 `Desktop`。
  - `Quadro`、`RTX A\d{3,4}` 会被判成 `Workstation`。
- `_normalize`（第 105–155 行）：
  - 要求 `vram_gb` 是 `\d+` 整数。
  - 会把 `product_id` 规范成 `nvidia-<slug>-Ngb-type`，去掉重复的 `NVIDIA` 前缀。
  - 对 `series` 和 `form_factor` 使用 `setdefault`，所以显式传入的值优先。
- `_create_main`（第 158–204 行）：`vram_gb INTEGER NOT NULL CHECK(vram_gb > 0)`，表是 STRICT 表。
- `_create_fts_triggers`（第 214–228 行）：GPU 的搜索标签包含 `vram_gb||'g'`、`vram_gb||'gb'`、`vram_type`、`bus_bits||'bit'` 等。
- `_upgrade_v1`（第 254–266 行）：先备份，再改表名、删触发器、建新表、清 FTS、重建触发器、复制数据、删旧表、建索引。**v3 迁移可以照这个模式写。**
- `_save`（第 331–372 行）：
  - 按规范化后的 `product_id` 做 UPSERT。其他字段用 `coalesce(:new, old)`，新值为空时不会覆盖旧值。
  - `series` 和 `form_factor` 只有在调用方显式给出时才覆盖。
- `get_gpus`（第 384–393 行）：`ORDER BY model, vram_gb, vram_type`。

### 2.3 界面：`CoreBaseData.h` 和 `CPU&GPU.cpp`
- `ReadItems`（`CoreBaseData.h:123`）：执行 `SELECT <commonFields + gpuFields> FROM gpus`，**没有任何品牌、系列或形态过滤**。所以只要数据进了库，界面就会显示。
- `gpuFields`（`CoreBaseData.h:61-67`）：这份列表同时决定查询的列和详情页的字段，里面有 `vram_gb`（单位 GB）。
- `Summary(GpuItem)`（`CPU&GPU.cpp:930`）：显示 `Value(g.vram_gb, L"GB") + " " + vram_type`。
- `RebuildLibrary`（`CPU&GPU.cpp:1151-1189`）：
  - 用 `grouped[form_factor][SeriesLabel(item)]` 构建侧栏，按 `forms[]` 的顺序排列（`CPU&GPU.cpp:298`，包含 `Data Center`）。
  - GPU 系列使用 `std::map` 的字典序，**只有 CPU 会调用 `SidebarSeriesOrder` 排序**。
- `SeriesLabel`（`CPU&GPU.cpp:1059`）：把 ` Series` 替换成 ` 系列`。
- 卡片网格只绘制可见的 18 格（`EndSlot`，`CPU&GPU.cpp:1217`），几百上千条数据不会影响绘制性能。
- `test_catalog.cpp:21`：`assert(!sample->vram_gb.empty())`。如果 `vram_gb` 允许为空，这里要同步修改。

### 2.4 现有数据流
```
官网页面 ──Playwright──> collector.parse_* ──records()──> collect_nvidia ──> collect_gpus（冲突检查）
        ──> collect_and_save_gpus ──> database.save_gpus/_normalize ──> hardware.db(gpus, hardware_fts, sync_logs)
        ──> CoreBaseData.h::Read ──> CPU&GPU.cpp RebuildLibrary/ApplyFilters ──> 侧栏和卡片
crawler_bridge.synchronize ──> collect_and_save_gpus（桌面程序“同步”按钮走这条路径）
```

---

## 3. 推荐设计与实施步骤

**核心思路**：NVIDIA 官网没有一张能覆盖 2006 年以来所有显卡的规格表，8800 GT 这类老卡已经没有在线规格页。所以要增加一份**随仓库发布、逐行注明来源的本地目录** `nvidia_catalog.json`，和现有的在线采集合并：在线数据优先，目录补充缺失的字段和型号。同时，目录也用来补齐 H100/H200 官网缺的显存类型。

老卡大量使用 512 MB、896 MB、1.5 GB 这类非整数 GB 的容量，所以必须增加 MB 精度的支持（schema v3）。

### 步骤 1：schema v3，支持 MB 容量（`database.py`，修改 + 新增）
1. 把 `SCHEMA_VERSION` 改为 3。`connect()` 中允许的版本改为 `(0, 1, 2, 3)`。
2. 修改 `_create_main` 中 GPU 的列定义：
   - **新增** `vram_mb INTEGER NOT NULL CHECK(vram_mb > 0)`，作为容量的唯一依据。
   - `vram_gb` 改为 `INTEGER CHECK(vram_gb > 0)`，允许为空。只有 `vram_mb % 1024 == 0` 时才写入 `vram_mb // 1024`。这样现有显卡的显示和 `8gb` 搜索都不受影响。
   - 加表级约束 `CHECK(vram_gb IS NULL OR vram_gb*1024 = vram_mb)`。
   - 在 `GPU_FIELDS` 里加入 `vram_mb`。
3. **新增** `_upgrade_v2(db)`，照搬 `_upgrade_v1` 的顺序。复制数据时使用 `vram_mb = vram_gb*1024`，复制完重建索引。`gpus_brand_form_vram` 改为基于 `vram_mb`。`init_database` 的升级链按 v1→v2→v3 依次执行，每一步都要有备份（复用 `_backup_locked`）。
4. 在 `_create_fts_triggers` 的 GPU 标签里增加 `new.vram_mb || 'mb'`，`vram_gb` 相关的两个标签保留（值为空时 `coalesce` 返回空字符串）。
5. 修改 `MEM_SUFFIX`、`KEY_SUFFIX` 和 `_normalize`：
   - 支持 `[512 MB GDDR3]` 和 `-512mb-gddr3` 这两种写法。
   - **容量为整 GB 时，`product_id` 仍然用 `-Ngb-`**，所以现有主键不变。容量不是整 GB 时用 `-Nmb-`。
   - 内部统一按 MB 比对，`vram_gb` 和 `vram_mb` 的一致性也在这里检查。
6. `get_gpus` 改为 `ORDER BY model, vram_mb, vram_type`。

**验证**：
- 在 `test_database.py` 中新增两个测试：
  - v2 升级到 v3：备份存在；原有记录逐字段一致；`vram_mb = vram_gb*1024`；搜索 `80gb` 的结果数不变。
  - 版本 4 的库会被拒绝，并且文件字节不变。
- 现有的 v0 和 v1 迁移测试改成断言最终版本为 3。

### 步骤 2：采集层支持 MB 和小数 GB（`collector.py`，修改）
1. `memory_variants`：
   - 容量正则改为 `(\d+(?:\.\d+)?)\s*(GB|MB)`，返回 `[(size_mb, type)]`。
   - `1.5 GB` 换算为 1536。换算后不是整数 MB 时抛异常。合法范围是 0 < MB ≤ 1048576。
2. `records`：
   - `product_id` 和 `model` 后缀的规则与步骤 1.5 一致：整 GB 写 `[8 GB GDDR6]` / `-8gb-`，否则写 `[512 MB GDDR3]` / `-512mb-`。
   - 输出同时包含 `vram_mb` 和 `vram_gb`（整 GB 时有值，否则为 None）。

**验证**：现有 `test_collector.py` 全部通过，原有 `product_id` 断言不改。新增 `512 MB GDDR3`、`896 MB GDDR3`、`1.5 GB GDDR5`、`0 MB`、`1.3 GB`（不是整 MB）这几组用例。

### 步骤 3：新增本地目录 `nvidia_catalog.json` 及加载函数（新增）
1. 文件放在仓库根目录。内容是一个 JSON 数组，**一个对象对应一个显存变体**，不做拆分：
   ```json
   {"model": "GeForce 8800 GT", "series": "GeForce 8 Series", "form_factor": "Desktop",
    "memory": "512 MB GDDR3", "bus": "256-bit", "architecture": "Tesla",
    "compute_units": 112, "base_clock_mhz": 600, "boost_clock_mhz": null,
    "bandwidth_gbps": 57.6, "tdp_w": 105, "pcie_interface": "PCIe 2.0",
    "release_year": 2007, "source_url": "https://..."}
   ```
   - 必填字段：`model`、`series`、`form_factor`、`memory`、`source_url`。
   - 桌面卡（Desktop）和工作站卡（Workstation）必须填 `bus`。数据中心卡（Data Center）可以不填，规则与现有 `require_bus=False` 一致。
2. **新增** `load_nvidia_catalog(path=CATALOG_PATH)`，返回 `(rows, skipped)`：
   - 逐条调用现有的 `records("nvidia", model, memory, bus, source_url, specs={...}, require_bus=..., extra_fields={"series", "form_factor"})`。
   - 某一条不合法时，把 `"catalog: <model>: <原因>"` 记入 skipped，其余条目照常处理。
   - 文件不存在或 JSON 无法解析时，返回 `([], ["catalog: <原因>"])`，不抛异常。
   - 目录内部出现重复的 `product_id` 时抛 `ValueError`，因为这是数据错误，需要人工修正。
   - `form_factor` 必须是 `Desktop`、`Workstation`、`Data Center` 之一。`source_url` 必须以 `https://` 开头。
3. **系列命名约定**（会直接影响侧栏分组，必须统一）：
   - 和在线 GeForce 重叠的系列，名称必须等于 `database._series(model, "NVIDIA")` 的输出，例如 `GeForce RTX 40 Series`、`GeForce GTX 10 Series`。
   - 老卡建议用：`GeForce 8 Series`、`GeForce 9 Series`、`GeForce 200 Series` …… `GeForce 700 Series`、`GeForce GTX 900 Series`、`TITAN Series`。
   - 工作站卡建议用：`Quadro FX Series`、`Quadro K Series`、`Quadro M Series`、`Quadro P Series`、`Quadro RTX Series`、`RTX A Series`、`RTX Ada Series`、`RTX PRO Series`。
   - 数据中心卡建议用：`Tesla Series`（C/M/K/P/V/T 等老计算卡）、`A Series`、`L Series`、`H Series`、`B Series`。
4. **数据录入要求**：
   - 每一行的容量、显存类型和位宽必须能在该行 `source_url` 指向的页面或 PDF 里查到。**查不到就不要写这一行，不能凭记忆补数据。**
   - 可选字段查不到时填 `null`。
   - 第一批至少覆盖第 4 节样例表里的所有型号。全量覆盖的范围由用户确认，见假设 A1、A2。

**验证**：
- 新增 `test_nvidia_catalog.py`：
  - 文件里每一条都能通过 `records()` 和 `database._normalize`，`product_id` 不重复。
  - 和在线页面重叠的型号，其 `series` 等于 `_series()` 的输出。
  - 每一行的 `source_url` 都是 https。

### 步骤 4：用目录补齐 H100/H200 的显存类型（`collector.py`，修改；这一步解决上一轮的问题 1）
1. 给 `parse_nvidia_datacenter(tables, source_url, memory_types=None)` 增加可选参数，然后透传给 `_datacenter_records`。参数的结构是 `{(model_casefold_without_NVIDIA, size_mb): type}`，由目录生成。
2. 在 `_datacenter_records` 中：
   - 如果页面没有 `Memory Type`，显存格里也没写类型，就用页面上的**完整型号和容量**去目录里查：
     - 查到 → 把类型补进 `memory`。
     - 目录里有这个型号但容量不一致 → 抛 `ValueError("Catalog capacity mismatch: ...")`。
     - 目录里没有这个型号 → 保持现有的 `Ambiguous memory type`。
   - 如果页面写了类型，但和目录里的类型不一样，以页面为准，并在 skipped 里记一条 `catalog conflict` 提示。
3. 不传 `memory_types` 时行为和现在完全一样，现有测试 `test_incomplete_and_misaligned_tables` 不用改。

### 步骤 5：合并在线数据和目录（`collect_nvidia`，修改）
1. 先调用 `load_nvidia_catalog()`，构造 `memory_types`。
2. 采集三个网址，调用 `parse_nvidia_datacenter` 时传入 `memory_types`。
3. **新增** `merge_nvidia(live_rows, catalog_rows)`：
   - 按 `product_id` 合并。
   - 两边都有的型号：每个字段取在线值，在线值为 None 时取目录值。`source_url` 用在线网址。`series` 和 `form_factor` 用目录值。
   - 只有一边有的型号原样保留。
   - 输出里每个 `product_id` 只出现一次，这样不会触发 `collect_gpus` 的 `Conflicting product ID`。
4. 只有在线结果和目录结果**都为空**时才抛 `RuntimeError`。在线失败但目录有数据时，失败网址记入 skipped，状态为 `partial`。

**验证**：
- `test_crawler_bridge.py` 里现有的“NVIDIA 三个来源全部成功 / 部分失败 / 全部失败”测试需要更新：
  - “全部失败”分成两种情况：没有目录时，返回现有的失败结果；有目录时，返回 `partial` 并且写入目录记录。
  - 三个来源全部成功、目录也有效时，结果是 `success`。

### 步骤 6：数据库兜底规则（`database.py` 中的 `_series` 和 `_gpu_form`，修改；可选，但建议做）
目录会显式给出 `series` 和 `form_factor`，所以这一步只影响以后从其他来源导入、没带这两个字段的数据：
- `DATACENTER_MODEL` 扩展到 `(GH|GB|H|B|A|L|V|P|T)\d{1,3}\b`，以及 `Tesla\b`。
  - 必须保证 `RTX A4000`、`Arc A770`、`B580` 不会被误判。上一轮已有这三个反例的测试，要继续通过。
  - `A2`、`L4`、`T4` 这类短型号要单独测试。
- `_series` 增加 `GeForce (\d)\d{3}` → `GeForce \1 Series`（对应 8 和 9 系列），以及 `GeForce (?:GTX|GTS|GT) ([2-7])\d{2}` → `GeForce \g<1>00 Series`。

### 步骤 7：界面（修改）
1. `CoreBaseData.h`：给 `GpuItem` 增加 `vram_mb` 成员，并在 `gpuFields` 的 `vram_gb` 后面加 `{"vram_mb", L"显存容量(MB)", L"MB", &GpuItem::vram_mb}`。
2. `CPU&GPU.cpp` 中的 `Summary(GpuItem)`：**新增** `VramText(g)`。`vram_gb` 有值时显示 `N GB`，否则显示 `M MB`，再拼接显存类型。
3. `RebuildLibrary`：GPU 侧栏的系列排序改为按该系列的最大 `release_year` 从新到旧排列。缺年份的系列排在最后，年份相同时按名称排。CPU 的排序逻辑不变。
4. `test_catalog.cpp:21` 的断言改为 `!vram_gb.empty() || !vram_mb.empty()`。

**验证**：
- 运行 `.vscode\build-corebase.cmd`，编译要通过。
- 编译 `test_catalog.cpp` 并读取一个临时 v3 库。
- 手工检查：NVIDIA 品牌下，侧栏的工作站和数据中心分组能展开，也能滚动；8800 GT 卡片显示 `512 MB GDDR3`。

### 步骤 8：文档
更新 `README_Official.md` 的“数据范围与限制”和“官方来源”两节，说明以下几点：
- 目录文件的用途，以及数据来源的规则。
- H100/H200 的显存类型来自目录。
- schema v3 迁移，以及 `backups/` 目录。

### 统一验证命令
```powershell
py -B -m unittest -v test_collector.py test_database.py test_cpu_collector.py test_crawler_bridge.py test_nvidia_catalog.py
py collector.py --brand nvidia            # 联网预览，不写库
.vscode\build-corebase.cmd
```

---

## 4. 验收样例

> 下表中的规格值是我凭记忆给出的参考值，**录入前必须用 `source_url` 核实，以来源为准**。这些样例主要用来测试解析和显示，不是数据本身。

### 4.1 正常输入

| 输入（目录条目或页面） | 预期 `product_id` | 预期 `model`、显示及其他 |
|---|---|---|
| GeForce 8800 GT, `512 MB GDDR3`, `256-bit` | `nvidia-geforce-8800-gt-512mb-gddr3` | `NVIDIA GeForce 8800 GT [512 MB GDDR3]`；`vram_mb=512`，`vram_gb=NULL`；卡片显示 `512 MB GDDR3`、`256 bit`；系列为 GeForce 8 系列，形态为桌面端 |
| GeForce 8800 GT, `1 GB GDDR3` | `nvidia-geforce-8800-gt-1gb-gddr3` | 和 512 MB 版本是两条独立记录 |
| GeForce GTX 260, `896 MB GDDR3`, `448-bit` | `...-896mb-gddr3` | 搜索 `896mb` 能命中 |
| GeForce GTX 580, `1.5 GB GDDR5`, `384-bit` | `...-1536mb-gddr5` | `vram_mb=1536` |
| Tesla C1060, `4 GB GDDR3`, `512-bit`, Data Center | `nvidia-tesla-c1060-4gb-gddr3` | 数据中心 → Tesla 系列 |
| Tesla V100 SXM2, `16 GB HBM2`，没有位宽 | `...-16gb-hbm2` | `bus_bits=NULL`，界面显示 `--` |
| A100 80GB, `80 GB HBM2E` | `...-80gb-hbm2e` | 数据中心 → A 系列 |
| Quadro FX 5800, `4 GB GDDR3`, `512-bit` | `nvidia-quadro-fx-5800-4gb-gddr3` | 工作站 → Quadro FX 系列 |
| H100 页面 `80GB`，加上目录中的 `H100 SXM / 80 GB HBM3` | `nvidia-h100-sxm-80gb-hbm3`（入库后） | 带宽 3350 和 TDP 700 来自页面。`source_url` 是 H100 页面网址。不再出现 `Ambiguous memory type` |
| H200 页面 `141GB` ×2，加上目录中的 `141 GB HBM3E` | `...h200-sxm-141gb-hbm3e`、`...h200-nvl-141gb-hbm3e` | 四个计算卡变体全部入库。网络正常时 `sync_logs.status='success'` |
| 现有 v2 库中的 `nvidia-geforce-rtx-4090-24gb-gddr6x` | 主键不变 | 迁移后 `vram_mb=24576`，`created_at` 不变 |

### 4.2 缺失数据

| 输入 | 预期 |
|---|---|
| 目录条目缺少 `memory` 或 `source_url` | 该条进入 skipped（`catalog: <model>: ...`），其余条目正常处理 |
| 桌面卡条目缺少 `bus` | 进入 skipped，原因是 `Missing or ambiguous memory interface` |
| 数据中心卡条目缺少 `bus` 和频率 | 正常入库，相应字段为 NULL |
| `nvidia_catalog.json` 不存在 | 在线数据照常入库，skipped 里有 1 条 `catalog: ...`，状态为 `partial` |
| H100 页面只有 `80GB`，目录里没有 H100 | 保持现有行为：skipped 里记 `H100 SXM: Ambiguous memory type` |
| 断网，三个网址都失败，目录有效 | 目录记录全部入库，skipped 里有 3 条网址失败，状态为 `partial` |
| 断网，而且目录也不存在 | 抛 `RuntimeError("All NVIDIA sources failed ...")`，`sync_logs` 记为 `failed`，不写入 GPU 记录 |

### 4.3 边界情况

| 输入 | 预期 |
|---|---|
| 目录中的 H100 NVL 是 `96 GB HBM3`，页面是 `94GB` | 页面上的 H100 NVL 进入 skipped，原因是 `Catalog capacity mismatch`。目录里的 96 GB 那一行原样保留，需要人工修正 |
| 页面写了 `HBM3`，目录写了 `HBM3E` | 以页面为准，skipped 里记一条 `catalog conflict` |
| 目录和在线数据都有 `GeForce RTX 4090 [24 GB GDDR6X]` | 合并成 1 条。在线字段优先，目录只补空字段 |
| 目录中的型号写成 `GeForce RTX4090`（少了空格） | 会生成另一个 `product_id`，出现重复卡片。用测试拦住：重叠型号必须和在线名称一致 |
| 目录内部两条 `product_id` 相同 | `load_nvidia_catalog` 抛 `ValueError`，测试失败 |
| `memory="1.3 GB GDDR5"`（换算后不是整数 MB） | 抛 `ValueError`，进入 skipped |
| `memory="0 MB GDDR3"` 或 `"2048 GB ..."` | 抛 `Invalid memory capacity` |
| Tesla K80（双芯片，`24 GB GDDR5`，每颗 GPU 384-bit） | 按官方的整卡总容量入库。位宽格写成 `2x 384-bit` 时，解析出 1 个位宽值即 384，需要在 README 里说明这个规则 |
| 显存类型是 `DDR`（不带数字）或 `SDR`（GeForce 8 以前的卡） | 现有 `MEMORY` 正则不认，进入 skipped。这些卡超出本次范围，见假设 A2 |
| `RTX A4000`、`Arc A770`、`B580`、`T4`、`L4` | 前三个不会被兜底规则判成数据中心卡。`T4` 和 `L4` 按步骤 6 判成数据中心卡 |
| AMD 和 Intel 同步 | 记录数和 `product_id` 与改动前一致 |

---

## 5. 待核实的假设

**需要用户决定（会影响实现）：**
- **A1 数据来源规则**：GeForce 8800 GT、Quadro FX、早期 Tesla 等老卡在 NVIDIA 官网基本已经没有规格页。
  - 只用官网（产品页、datasheet PDF）的话，老卡会大量缺失。
  - 允许用 TechPowerUp GPU Database 或维基百科作为 `source_url` 的话，覆盖面会好很多。但这些不是官方来源，和项目“只用官网数据”的现有原则冲突，TechPowerUp 也不欢迎爬虫。
  - **我的建议**：目录是人工整理的离线数据，不对第三方网站做在线爬取。官方来源优先，没有官方来源时可以引用第三方，但要在 README 里写明。具体怎么做由用户决定。
- **A2 时间下限**：暂定从 GeForce 8 系列（2006 年）开始。如果要更早的卡（GeForce 7 及以前），需要扩展 `MEMORY` 正则来支持 `DDR`、`SDR`，这一点没有包含在本任务书里。
- **A3 范围**：暂不包含笔记本卡（Mobile），也不包含 OEM 和非公版。
- **A4 容量单位**：按 NVIDIA 的习惯，1 GB = 1024 MB，所以 1.5 GB 等于 1536 MB。

**需要 Codex 实际核实：**
- **A5**：`H100 SXM 80GB HBM3`、`H100 NVL 94GB HBM3`、`H200 SXM 141GB HBM3E`、`H200 NVL 141GB HBM3E` 这四个显存类型，要在 NVIDIA 官方 datasheet 里找到原文，然后写入目录。
- **A6**：在线 GeForce 对比页现在覆盖哪些代。目录里重叠的型号，名称必须和页面表头逐字一致。
- **A7**：几百个系列和卡片时侧栏能否正常滚动和展开。代码里有 `clipBottom` 裁剪逻辑，但我没有实际运行过。
- **A8**：STRICT 表增加 `vram_mb` 之后，`hardware_fts` 触发器的重建以及 `_save` 里 `coalesce(:vram_gb, gpus.vram_gb)` 的更新语义要确认。小数 GB 的行 `vram_gb` 是 NULL，coalesce 会保留旧值，所以不能出现“同一个主键旧值是整 GB、新值是 MB”的情况。按照步骤 1.5 的主键规则，这种情况不会发生，但要写测试确认。

**现有代码与建议新增代码的区分：**
- **现有代码**：第 2 节列出的所有函数、字段和行号；`records()`、`_upgrade_v1`、`_backup_locked`、`coalesce` 式 UPSERT、`extra_fields`、`require_bus`、`forms[]` 和 `kFormCount`。
- **建议新增**：`nvidia_catalog.json`、`CATALOG_PATH`、`load_nvidia_catalog`、`merge_nvidia`、参数 `memory_types`、`vram_mb` 列和成员、`_upgrade_v2`、`VramText`、GPU 侧栏按年份排序、`test_nvidia_catalog.py`。
- **建议修改**：`memory_variants`、`records`、`_datacenter_records`、`parse_nvidia_datacenter`、`collect_nvidia`、`MEM_SUFFIX`、`KEY_SUFFIX`、`_normalize`、`_create_main`、`_create_fts_triggers`、`get_gpus`、`init_database`、`connect`、`_series`、`_gpu_form`、`Summary`、`RebuildLibrary`、`test_catalog.cpp`、`README_Official.md`。

**不在本次范围内**（上一轮审查的问题 2 和 3）：一行列数不对就丢掉整页数据，以及计算卡模糊位宽被静默清空。这两个问题保持原样，以后单独处理。
