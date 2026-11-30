核对完了，下面是任务书。

---

# 任务书：完成 NVIDIA 全系列显卡库（上一轮的收尾：补数据目录、测试和文档）

## 0. 背景：“继续执行”指的是什么

`.ai-runs/task-vo2nssmK/request.md` 只有一句“继续执行”，同目录的 `task.md` 是空文件。上一轮任务 `.ai-runs/task-mdjoq3WP/` 的情况是：
- `request.md`：让 NVIDIA 的所有显卡都显示在列表里，包括计算卡和 8800 GT 这样的老卡，不只是 GeForce。
- `task.md`：已有完整的 8 步任务书。
- `implementation.md`：空文件，没有实现记录。

我按 `task.md` 逐项对照了当前工作区（含未提交改动）。**大部分代码已经写好，但数据目录 `nvidia_catalog.json` 不存在。** 所以用户最关心的效果一项都没有实现：
- 老卡和专业卡没有入库。
- H100/H200 还是因为缺显存类型被跳过。
- 目录文件缺失还会多出一条跳过记录，所以 NVIDIA 同步永远是 `partial`。

本任务就是补完剩下的部分，目标和范围沿用 `task-mdjoq3WP/task.md`：
- 范围：桌面卡、工作站卡、数据中心卡，从 GeForce 8 系列开始。
- 不含笔记本卡。
- AMD 和 Intel 的行为不能变。

---

## 1. 用户操作与预期结果

| # | 用户操作 | 预期结果 |
|---|---|---|
| 1 | `py collector.py --brand nvidia`（只预览，不写库） | JSON 里同时有三部分：在线 GeForce 记录；H100 SXM/NVL、H200 SXM/NVL 四个变体（显存类型由目录补齐）；目录里的老卡、工作站卡和计算卡，例如 `NVIDIA GeForce 8800 GT [512 MB GDDR3]` |
| 2 | 联网时点“同步 NVIDIA”，或运行 `py collector.py --brand nvidia --save` | 全部写入 `hardware.db`。三个网址都成功、目录也有效时，`sync_logs.status='success'`，`records_skipped=0` |
| 3 | 断网时同步 NVIDIA | 目录记录照常入库。状态为 `partial`，跳过原因有 3 条，逐个写明失败的网址 |
| 4 | 打开桌面程序，选 NVIDIA | 侧栏有“桌面端 / 工作站 / 数据中心”三组。每组的系列按最新发布年份从新到旧排列，例如“GeForce 8 系列”“Quadro FX 系列”“Tesla 系列”“H 系列” |
| 5 | 搜索 `8800`、`tesla`、`v100`、`gddr3`、`512mb`、`hbm3e` | 每个词都能搜到 |
| 6 | 点开 8800 GT 卡片 | 显存显示 `512 MB GDDR3`，位宽显示 `256 bit` |

---

## 2. 已读文件与现状

### 2.1 已实现（现有代码，不要重写）

**`collector.py`**
- `CATALOG_PATH`（第 20 行）指向 `nvidia_catalog.json`。
- `_capacity_mb`（第 155–163 行）支持 `GB/MB` 和小数，换算后必须是整数 MB，范围 0–1048576。
- `memory_variants`（第 166–177 行）返回 `[(size_mb, type)]`。
- `records`（第 180–225 行）：
  - 通过 `database.capacity_unit` 决定 `-Ngb-` 还是 `-Nmb-`。
  - 输出 `vram_mb` 和 `vram_gb`（不是整 GB 时 `vram_gb` 为 None）。
  - 支持 `extra_fields` 和 `require_bus`。
- `_model_name`（第 330 行）：转小写、去掉 `nvidia ` 前缀和 ` [..]` 后缀。
- `_datacenter_records`（第 334–362 行）：页面没写显存类型时，按 `(型号, MB)` 查 `memory_types` 补上。目录里有这个型号但容量对不上时，抛 `Catalog capacity mismatch`。
- `parse_nvidia_datacenter(tables, source_url, memory_types=None)`（第 365–407 行）：页面类型和目录类型不同时，记一条 `catalog conflict`。
- `load_nvidia_catalog(path=CATALOG_PATH)`（第 619–667 行）：
  - 文件缺失或 JSON 无法解析时，返回 `([], ["catalog: ..."])`。
  - 单条不合法时，记 `catalog: <model>: <原因>`。
  - `product_id` 重复时抛 `ValueError`。
  - 校验必填字段、`form_factor` 白名单、https 来源，以及数值字段的类型。
- `merge_nvidia`（第 670–688 行）：
  - 按 `product_id` 合并，每个字段在线值优先，`series` 和 `form_factor` 取目录值。
  - 页面已给出类型的计算卡变体，丢弃目录里同型号、同容量但类型不同的那一行。
- `collect_nvidia`（第 691–710 行）：先加载目录，再采集三个网址，然后合并。只有合并结果为空时才抛 `RuntimeError("All NVIDIA sources failed")`。

**`database.py`**
- `SCHEMA_VERSION = 3`（第 10 行）。`GPU_FIELDS` 里有 `vram_mb`。
- `MEM_SUFFIX` 和 `KEY_SUFFIX` 支持 GB 和 MB 两种写法（第 20–21 行）。
- `DATACENTER_MODEL`（第 74 行）是 `^(?:(GH|GB|H|B|A|L|V|P|T)\d{1,3}|(Tesla))\b`。
- `capacity_unit`（第 77 行）。
- `_series`（第 81–99 行）已有 GeForce 8/9、GeForce 200–700、GTX 900 系列的兜底规则。
- `_gpu_form`（第 102 行）。
- `_normalize`（第 112 行起）统一按 MB 比对容量，写入 `vram_mb` 和 `vram_gb`，`series` 和 `form_factor` 用 `setdefault`。
- 第 177、207 行附近：`vram_mb` 列和 `CHECK(vram_gb IS NULL OR vram_gb*1024 = vram_mb)`。
- FTS 触发器加了 `vram_mb||'mb'`（第 235 行）。
- v2→v3 迁移按 `vram_gb*1024` 复制数据（第 268–308 行）。
- `get_gpus` 按 `vram_mb` 排序（第 420 行）。

**界面**
- `CoreBaseData.h`：
  - 第 28 行：`GpuItem::vram_mb`。
  - 第 62 行：`gpuFields` 里有 `vram_mb`。
  - 第 130 行：读旧库时用 `vram_gb * 1024` 代替 `vram_mb`。
- `CPU&GPU.cpp`：
  - 第 929 行：`VramText`。
  - 第 942 行：`Summary` 使用 `VramText`。
  - 第 2412 行：已有 GB 值时，详情页隐藏 MB 字段。
  - 第 1173–1205 行：NVIDIA 的 GPU 侧栏按最大 `release_year` 倒序排列。
- `test_catalog.cpp:21`：断言已改为 `vram_gb` 或 `vram_mb` 有值即可。

**测试**
- `test_database.py` 第 59、93 行有 `vram_mb` 迁移断言。

### 2.2 缺失或有问题

1. **`nvidia_catalog.json` 不存在**（仓库根目录 glob 没找到）。这是本任务的主体。
2. **`load_nvidia_catalog(path=CATALOG_PATH)` 的默认参数在函数定义时就绑定了。** 测试里打 `patch.object(collector, "CATALOG_PATH", ...)` 不起作用。`test_crawler_bridge.py:73` 补丁的是 `collector.__file__`，也影响不到 `CATALOG_PATH`。所以测试会读到仓库里的真实目录。
3. **`test_crawler_bridge.py:59-89` 预计会失败，或者加了目录后一定会失败**：
   - 现在目录缺失，`skipped` 里总会多一条 `catalog: ...`，所以第 66 行期望的 `success / skipped 0` 实际是 `partial`。我没有运行过测试，需要核实。
   - 加了真实目录以后，记录数和 `failed` 那一行的预期也都不对了。
4. **没有新逻辑的单元测试**：`test_collector.py` 里搜不到 MB 容量、`load_nvidia_catalog`、`merge_nvidia`、`memory_types` 的测试。`test_nvidia_catalog.py` 也不存在。
5. **`README_Official.md` 还是旧说法**：
   - 第 5 行写的是“升级到 v2”。
   - 第 42、45 行写的是“只采集 GeForce 和 H100/H200”，以及“四个变体都会记入跳过原因”。
   - 没有提到目录文件。
6. **`merge_nvidia` 第 686 行**抛出的 `ValueError` 在 `collect_nvidia` 里没有被捕获，会导致整个 NVIDIA 同步失败。按设计这是正确的（数据错误要暴露出来），只需要用测试固定这个行为。

### 2.3 数据流（现有代码）

```
nvidia_catalog.json ─load_nvidia_catalog─┐（同时生成 memory_types）
GeForce 对比页 ─parse_nvidia──────────────┤
H100/H200 页 ─parse_nvidia_datacenter(memory_types)─┤
                                         └─merge_nvidia─> collect_nvidia ─> collect_gpus（product_id 冲突检查）
  ─> collect_and_save_gpus ─> database.save_gpus/_normalize ─> hardware.db(gpus, hardware_fts, sync_logs)
  ─> CoreBaseData.h::ReadItems ─> CPU&GPU.cpp RebuildLibrary（侧栏）/ VramText（卡片）
crawler_bridge.main ─> collect_and_save_gpus（桌面“同步”按钮走这条路径）
```

---

## 3. 实施步骤（按顺序做）

### 步骤 1：让目录路径可以在测试中替换（修改 `collector.py`）
- 把 `def load_nvidia_catalog(path=CATALOG_PATH)` 改为 `path=None`，函数里写 `path = CATALOG_PATH if path is None else path`。
- 别的不改。

**验证**：在测试里 `patch.object(collector, "CATALOG_PATH", tmp/"x.json")`，能确认读的是临时文件。

### 步骤 2：新增 `nvidia_catalog.json`（新增，仓库根目录，UTF-8）
格式和校验规则以现有的 `load_nvidia_catalog` 为准。一个对象对应一个显存变体：

```json
{"model": "GeForce 8800 GT", "series": "GeForce 8 Series", "form_factor": "Desktop",
 "memory": "512 MB GDDR3", "bus": "256-bit", "architecture": "Tesla",
 "compute_units": 112, "base_clock_mhz": 600, "boost_clock_mhz": null,
 "bandwidth_gbps": 57.6, "tdp_w": 105, "pcie_interface": "PCIe 2.0",
 "release_year": 2007, "source_url": "https://..."}
```

**必须遵守的规则**
- `memory` 只写一个变体。同一型号的不同容量写成多行，因为 `load_nvidia_catalog` 第 657 行要求每行只解析出 1 个变体。
- `Desktop` 和 `Workstation` 必须填 `bus`。`Data Center` 可以填 `null`。
- 数值字段只能是 int；`bandwidth_gbps` 可以是 int 或 float；查不到填 `null`。不要用字符串，否则会被判为 `invalid`。
- **每一行的容量、显存类型和位宽，都必须能在该行 `source_url` 指向的页面或 PDF 里查到原文。查不到就不要写这一行，不能凭记忆补数据。** 来源规则见假设 A1。
- 型号名称：
  - 和在线 GeForce 对比页重叠的型号，必须和页面表头逐字一致，否则会生成不同的 `product_id`，出现重复卡片。
  - H100/H200 的 `model` 写成 `H100 SXM`、`H100 NVL`、`H200 SXM`、`H200 NVL`，`series` 写 `H Series`，这样才能和 `parse_nvidia_datacenter` 第 393 行的输出对上。
- 系列命名：
  - 和 `database._series` 输出一致的名称要保持一致，例如 `GeForce 8 Series`、`GeForce 200 Series`、`GeForce GTX 900 Series`、`GeForce GTX 10 Series`、`GeForce RTX 40 Series`。
  - 工作站卡：`Quadro FX Series`、`Quadro K Series`、`Quadro M Series`、`Quadro P Series`、`Quadro RTX Series`、`RTX A Series`、`RTX Ada Series`、`RTX PRO Series`。
  - 数据中心卡：`Tesla Series`、`A Series`、`L Series`、`H Series`、`B Series`。

**第一批至少要有的内容**：第 4.1 节表里的全部型号，以及 H100/H200 四个变体的显存类型行（见假设 A5）。

**验证**：`py -c "import collector; r,s=collector.load_nvidia_catalog(); print(len(r), s)"`，`s` 应为空列表。

### 步骤 3：新增 `test_nvidia_catalog.py`（新增）
校验真实的目录文件：
1. `load_nvidia_catalog()` 返回的 skipped 为空，`product_id` 不重复。
2. 每一行都能通过 `database._normalize("GPU", row)`，并且规范化后的 `product_id` 等于 `row["product_id"]`。
3. 所有 `form_factor` 都在 `{"Desktop", "Workstation", "Data Center"}` 里。如果 `database._series(model, "NVIDIA")` 不是 None，就必须等于该行的 `series`。这条测试能拦住命名分叉。
4. 用 `memory_types` 跑 `H100_TABLE` 和 `H200_TABLE`（复用 `test_collector.py:36-49`）：4 个变体全部生成，没有 skipped。
5. `release_year` 要么为空，要么在 2006 年和当前年份之间。

### 步骤 4：补充 `test_collector.py` 的单元测试（修改）
测试只用 `tempfile` 生成的目录，不读真实目录。

| 测试 | 断言 |
|---|---|
| `memory_variants` | `512 MB GDDR3` 得到 `[(512, "GDDR3")]`；`1.5 GB GDDR5` 得到 1536；`1.3 GB GDDR5`、`0 MB GDDR3`、`2048 GB HBM3` 都抛 `ValueError` |
| `records` | `512 MB` 得到 `...-512mb-gddr3` 和 `[512 MB GDDR3]`，`vram_gb=None`；`8 GB` 仍然得到 `-8gb-`（现有 `product_id` 不变） |
| `load_nvidia_catalog` | 文件不存在时返回 `([], ["catalog: ..."])`；JSON 损坏时同样处理；顶层不是数组时进入 skipped；缺 `memory` 或 `source_url` 的那条进 skipped，其余照常；桌面卡缺 `bus` 时进 skipped，原因包含 `Missing or ambiguous memory interface`；数据中心卡缺 `bus` 时正常入库，`bus_bits=None`；`http://` 来源进 skipped；`product_id` 重复时抛 `ValueError` |
| `parse_nvidia_datacenter` + `memory_types` | 目录有 `(h100 nvl, 98304): HBM3`，页面是 `94GB` 时，H100 NVL 进 skipped，原因是 `Catalog capacity mismatch`；页面写 HBM3、目录写 HBM3E 时，记录用 HBM3，skipped 里有 `catalog conflict`；不传 `memory_types` 时行为和现在一样 |
| `merge_nvidia` | 同一个 `product_id`：在线的非 None 字段优先，在线为 None 的字段用目录值，`series` 和 `form_factor` 用目录值；只有一边有的记录原样保留；页面类型和目录类型不同的计算卡只保留页面那条；两条在线记录 `product_id` 相同但内容不同时抛 `Conflicting product ID` |

### 步骤 5：修复 `test_crawler_bridge.py:59-89`（修改）
- 在 `with` 里增加 `patch.object(bridge.collector, "CATALOG_PATH", <临时目录文件>)`。这一条依赖步骤 1。
- 场景表改成两组：
  - **没有目录**（临时路径不存在）：
    - 原来 4 种场景的 `skipped` 都要加 1（目录缺失那一条）。
    - 第一行原本期望 `success`，现在改为 `partial`。
    - `report["skipped"]` 的断言要过滤掉以 `catalog:` 开头的条目。
    - 三个网址都失败时仍然是 `failed`，`All NVIDIA sources failed`。
  - **有目录**（临时文件里放 2 条：1 条桌面老卡，加上 `H100 SXM / 80 GB HBM3`）：
    - 全部成功时为 `success`，skipped 为 0，记录数是 5（在线）加 1（只在目录里的老卡）。H100 SXM 合并了，不重复计数。
    - 三个网址都失败时为 `partial`，写入 2 条目录记录，skipped 为 3。
- 第 89 行的累计计数 `count(*) == 5` 要根据新场景重新计算，或者改成在每个子测试里单独断言。

### 步骤 6：更新文档（修改 `README_Official.md`）
- 第 5 行：首次打开 v1 或 v2 的库时会先备份到 `backups/`，再升级到 v3（加入 MB 精度的 `vram_mb`）。
- 第 40 行起的“数据范围与限制”：
  - 写明 `nvidia_catalog.json` 的作用：补充老卡、工作站卡和计算卡，并补齐 H100/H200 的显存类型。
  - 写明合并规则：在线数据优先；页面写了显存类型时以页面为准。
  - 写明录入规则：每行必须有可查证的 `source_url`。
  - 目录缺失时同步状态为 `partial`。
  - 不是整 GB 的容量以 MB 显示。
  - 删除第 45 行“四个变体都会记入跳过原因”这句旧说法。
- 第 74 行的“官方来源”：说明目录引用的来源类型（根据 A1 的决定）。

### 步骤 7：整体验证
```powershell
py -B -m unittest -v test_collector.py test_database.py test_cpu_collector.py test_crawler_bridge.py test_nvidia_catalog.py
py collector.py --brand nvidia            # 联网预览：H100/H200 四个变体都在，skipped 里没有 Ambiguous memory type
.vscode\build-corebase.cmd                # C++ 部分已有改动，确认能编译通过
```
最后手工检查：同步 NVIDIA 后打开桌面程序，核对第 1 节第 4–6 项。

---

## 4. 验收样例

> 表里的规格值是用来测试解析和显示的参考值，**录入目录前必须按 `source_url` 核实，以来源为准**。

### 4.1 正常输入

| 输入 | 预期 `product_id` | 预期结果 |
|---|---|---|
| GeForce 8800 GT，`512 MB GDDR3`，`256-bit`，Desktop | `nvidia-geforce-8800-gt-512mb-gddr3` | model 为 `NVIDIA GeForce 8800 GT [512 MB GDDR3]`；`vram_mb=512`，`vram_gb=NULL`；卡片显示 `512 MB GDDR3`；侧栏在“桌面端 → GeForce 8 系列” |
| GeForce 8800 GT，`1 GB GDDR3` | `...-8800-gt-1gb-gddr3` | 和 512 MB 版本是两张独立卡片 |
| GeForce GTX 260，`896 MB GDDR3`，`448-bit` | `...-gtx-260-896mb-gddr3` | 搜索 `896mb` 能命中 |
| GeForce GTX 580，`1.5 GB GDDR5`，`384-bit` | `...-gtx-580-1536mb-gddr5` | `vram_mb=1536`，显示 `1536 MB GDDR5` |
| Quadro FX 5800，`4 GB GDDR3`，`512-bit`，Workstation | `nvidia-quadro-fx-5800-4gb-gddr3` | 在“工作站 → Quadro FX 系列” |
| Tesla C1060，`4 GB GDDR3`，Data Center | `nvidia-tesla-c1060-4gb-gddr3` | 在“数据中心 → Tesla 系列” |
| Tesla V100 SXM2，`16 GB HBM2`，`bus: null` | `...-v100-sxm2-16gb-hbm2` | `bus_bits=NULL`，界面显示 `--` |
| A100 80GB，`80 GB HBM2E` | `...-80gb-hbm2e` | 在“数据中心 → A 系列” |
| H100 页面 `80GB`，加上目录的 `H100 SXM / 80 GB HBM3` | `nvidia-h100-sxm-80gb-hbm3` | 带宽 3350、TDP 700 来自页面；`source_url` 是 H100 页面网址；只有 1 条 |
| H200 页面 `141GB` ×2，加上目录里的 HBM3E 两行 | `...h200-sxm-141gb-hbm3e`、`...h200-nvl-141gb-hbm3e` | 联网且目录有效时 `sync_logs.status='success'` |
| 现有 v2 库中的 `nvidia-geforce-rtx-4090-24gb-gddr6x` | 主键不变 | `vram_mb=24576`，`created_at` 不变 |

### 4.2 缺失数据

| 输入 | 预期 |
|---|---|
| `nvidia_catalog.json` 不存在 | 在线数据照常入库；skipped 里有 1 条 `catalog: ...`；状态为 `partial`；H100/H200 记为 `Ambiguous memory type` |
| 目录条目缺少 `memory` 或 `source_url` | 进 skipped（`catalog: <model>: missing or invalid memory`），其余条目正常 |
| 桌面卡条目缺少 `bus` | 进 skipped，原因是 `Missing or ambiguous memory interface` |
| 数据中心卡条目缺少 `bus` 和频率 | 正常入库，相应字段为 NULL |
| 目录条目 `tdp_w: "105W"`（字符串） | 进 skipped，原因是 `invalid tdp_w` |
| 断网，目录有效 | 目录记录全部入库；skipped 里有 3 条网址失败；状态为 `partial` |
| 断网，目录也不存在 | 抛 `RuntimeError("All NVIDIA sources failed ...")`；`sync_logs` 为 `failed`；没有 GPU 写入 |
| 某行 `release_year: null` | 正常入库；这一行不影响所在系列的排序年份，整个系列都缺年份时排在该组末尾 |

### 4.3 边界情况

| 输入 | 预期 |
|---|---|
| 目录里 H100 NVL 是 `96 GB HBM3`，页面是 `94GB` | 页面的 H100 NVL 进 skipped（`Catalog capacity mismatch`）；目录里 96 GB 那一行保留，需要人工修正。`test_nvidia_catalog.py` 第 4 条测试应该失败 |
| 页面写 `HBM3`，目录写 `HBM3E` | 以页面为准，只保留 1 条 HBM3 记录；skipped 里有 `catalog conflict` |
| 目录里写成 `GeForce RTX4090`（少了空格） | 生成另一个 `product_id`，出现重复卡片。用 `_series` 一致性测试和人工比对页面表头拦住 |
| 目录内两行 `product_id` 相同 | `load_nvidia_catalog` 抛 `ValueError`，NVIDIA 同步失败，测试失败 |
| 一行里写了两个变体，例如 `memory: "512 MB / 1 GB GDDR3"` | 进 skipped，原因是 `expected one memory variant` |
| `1.3 GB GDDR5`、`0 MB GDDR3`、`2048 GB HBM3` | 进 skipped，原因是 `Invalid memory capacity` |
| Tesla K80（双芯片，`24 GB GDDR5`，写成 `2x 384-bit`） | 按整卡总容量入库，位宽解析为 384，并在 README 里说明这个规则 |
| 显存类型是 `DDR` 或 `SDR`（GeForce 8 以前的卡） | 现有 `MEMORY` 正则不认，进 skipped，超出范围（A2） |
| `RTX A4000`、`Arc A770`、`B580` | 不会被判成数据中心卡（现有测试要继续通过） |
| `T4`、`L4`、`A2` | `_gpu_form` 判成 Data Center，`_series` 判成 T、L、A 系列 |
| AMD 和 Intel 同步 | 记录数和 `product_id` 与改动前一致 |

---

## 5. 待核实的假设

**需要用户决定**
- **A1 数据来源**：8800 GT、Quadro FX、早期 Tesla 这类老卡，NVIDIA 官网基本已经没有规格页了。建议的做法是：
  - 优先用官方产品页或 datasheet PDF。
  - 没有官方来源时，允许以 TechPowerUp GPU Database 或维基百科作为 `source_url`，在 README 中注明，并且只人工整理，不在线爬取。
  - 这和项目“只用官网数据”的原则有冲突，需要用户拍板。
- **A2 时间下限**：从 GeForce 8 系列（2006 年）开始。更早的卡需要扩展 `MEMORY` 正则，不在本任务范围内。
- **A3**：不含笔记本卡、OEM 卡和非公版卡。
- **A4**：1 GB = 1024 MB。

**需要 Codex 核实**
- **A5**：H100 SXM 80GB HBM3、H100 NVL 94GB HBM3、H200 SXM/NVL 141GB HBM3E，要在 NVIDIA 官方 datasheet 里找到原文再写入目录。
- **A6**：GeForce 对比页当前覆盖哪几代。重叠的型号名称要和页面表头逐字一致。
- **A7**：`test_crawler_bridge.py:66` 在当前代码下是否已经失败（我的推断是会失败：目录缺失会多出 1 条 skipped）。我没有运行过测试。
- **A8**：`CPU&GPU.cpp:1175` 用 `std::wstring` 比较 `release_year`，前提是年份都是 4 位数字或空串。确认 `ReadItems` 读到的 NULL 是空串，不是 `--` 之类的占位符。
- **A9**：侧栏有几十个系列时，滚动和展开是否正常。我只读了代码，没有实际运行过界面。
- **A10**：v2→v3 迁移是否在当前的 `hardware.db` 上实际跑过。`backups/` 里只有一个 v0 备份，没有 v2 备份。

**现有代码与新增代码的区分**
- **现有代码，只复用，不重写**：第 2.1 节列出的全部函数、字段和界面逻辑。包括 `records`、`_capacity_mb`、`load_nvidia_catalog`、`merge_nvidia`、`collect_nvidia`、`_datacenter_records`、`capacity_unit`、`_series`、`_gpu_form`、`_normalize`、v3 schema 和迁移、`VramText`、侧栏按年份排序。
- **本次修改**：
  - `load_nvidia_catalog` 的默认参数（只改这一处）。
  - `test_collector.py`（新增测试用例）。
  - `test_crawler_bridge.py:59-89`。
  - `README_Official.md`。
- **本次新增**：`nvidia_catalog.json`、`test_nvidia_catalog.py`。
