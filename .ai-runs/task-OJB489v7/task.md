# 任务书：在 CoreBase 的 NVIDIA 显卡库中加入 H100、H200 等数据中心计算卡

> 需求原文（`.ai-runs/task-OJB489v7/request.md`）：“给 CoreBase 的 NVIDIA 显卡库加入 H100、H200 等计算卡”。同目录下的 `task.md` 是空文件。
>
> 标记说明：**【现有】** 是代码里已经有的内容；**【新增】**、**【修改】** 是本任务书建议做的改动；**【待核实】** 是我没有在代码或官网上确认的假设。

---

## 1. 用户操作与预期结果

| 步骤 | 用户操作 | 预期结果 |
|---|---|---|
| 1 | 运行 `py collector.py --brand nvidia`（只预览） | 输出的 JSON 里除了 GeForce 记录，还有 H100、H200 各变体的记录，例如 `NVIDIA H100 SXM [80 GB HBM3]`。每条记录的 `form_factor` 是 `"Data Center"`，`series` 是 `"H Series"`，`source_url` 是该卡的官网产品页。 |
| 2 | 运行 `py collector.py --brand nvidia --save`，或在桌面 UI 中触发 NVIDIA GPU 同步（UI 会调用 `crawler_bridge.py --category gpu --brand nvidia`） | 计算卡写入 `hardware.db` 的 `gpus` 表，不会覆盖或删除已有的 GeForce 记录。`sync_logs` 表为 NVIDIA 写一条记录：全部成功时是 `success`，有页面或变体被跳过时是 `partial`。 |
| 3 | 打开桌面 UI，进入 NVIDIA 品牌页 | 首页的 NVIDIA 卡片显示的 GPU 数量增加。左侧栏多一个分组“数据中心 Data Center”，下面有“H 系列”。点这个系列，只显示 H100/H200 卡片。卡片上显存显示为 `80 GB HBM3` 这种格式；官网没给位宽时，位宽显示 `--`。 |
| 4 | 在 UI 中打开右上角的形态筛选 | 弹出菜单有 5 行：全部、Desktop、Mobile、Workstation、Data Center。选 Data Center 后只显示计算卡。 |
| 5 | 在 UI 中搜索 `h100`、`hbm3e` 或 `80gb` | 能搜到对应的计算卡。 |
| 6 | 计算卡官网页打不开或结构变了 | GeForce 数据照常入库。NVIDIA 同步状态是“部分完成”，`collector_report.json` 的 `brands.nvidia.skipped` 写明哪个 URL 失败、为什么失败。 |

---

## 2. 已读文件与现有数据流

### 2.1 实际读过的文件

- `collector.py`：全部
- `database.py`：全部
- `crawler_bridge.py`：全部
- `CoreBaseData.h`：全部
- `CPU&GPU.cpp`：只读了相关片段，行号见下文（约 230–440、900–1210、1330–1350、2120–2130、2570–2610、2840–2910 行）
- `test_collector.py`：第 1–283 行
- `test_catalog.cpp`：全部
- `README_Official.md`：全部
- `scratch_query.py`：全部。这是一个未纳入版本库的脚本，第 34 行已经在查 H100/H200/A100/H800，说明开发者之前查过这些卡，但没有落地。

没有读过的文件：`CoreBase.py`、`CoreBaseSync.h`、`cpu_collector.py`、`test_crawler_bridge.py`，以及 `CPU&GPU.cpp` 的其余部分。

### 2.2 现有数据流【现有】

```
collector.collect_and_save_gpus(["nvidia"])            collector.py:619
 └─ collect_gpus → handlers["nvidia"] = collect_nvidia  collector.py:575 / :524
     └─ navigate(page, NVIDIA_URL, "nvidia.com")        只抓 GeForce 对比页 :19
     └─ parse_nvidia(tables)                            :286
         ├─ 表头行必须含 "GeForce"                       :293   ← 计算卡页面过不了这一步
         ├─ memory_variants("80 GB HBM3")               :149   ← 正则 HBM\d? 会把 HBM3e 截成 HBM3
         ├─ _nvidia_specs(...)                          :253
         └─ records(vendor, model, memory, bus, url, specs=…)  :171
              ├─ bus 必须能解析出位宽，否则抛 ValueError     :174   ← 计算卡官网通常没有位宽【待核实】
              └─ 输出字段里没有 form_factor 和 series
 └─ 按 product_id 前缀 "nvidia-" 分到对应品牌               :645
 └─ database.save_gpus(rows, brand="nvidia", …)        database.py:336
     └─ _save → _normalize("GPU", row)                  :292 / :94
         ├─ MEM_SUFFIX / KEY_SUFFIX 允许 HBM3E           :19-21（数据库层已经支持）
         ├─ series = _series(model)    没有 H100 的规则 → NULL   :71
         ├─ form_factor = _gpu_form(model) → None → 插入时默认 'Desktop'   :86, :297
         └─ product_id 重新算成 "nvidia-<slug>-<N>gb-<type>"   :140
     └─ gpus 表的 CHECK(form_factor IN ('Desktop','Mobile','Workstation'))   :186-187
     └─ 触发器同步更新 hardware_fts 全文索引             :195-212
crawler_bridge.synchronize → 读 sync_logs，返回给 UI 的提示文字    crawler_bridge.py:45
C++ UI：corebase::LoadCatalogFromDb 只读加载 gpus/cpus/sync_logs   CoreBaseData.h:136,196
 └─ RebuildLibrary 按 form_factor 和 SeriesLabel 分组成侧栏          CPU&GPU.cpp:1149-1189
 └─ forms[] 是写死的 3 种形态                                         CPU&GPU.cpp:298-300
 └─ 筛选弹窗写死 4 行（“全部”加 3 种形态）                           :428, :1335, :2592, :2897
```

### 2.3 相关数据字段【现有】

`database.GPU_FIELDS`（`database.py:12-14`）：
`product_id brand series model form_factor architecture compute_units compute_unit_type base_clock_mhz boost_clock_mhz vram_gb vram_type bus_bits bandwidth_gbps tdp_w recommended_psu_w pcie_interface release_year source_url`

- 不能为空的字段：`product_id`、`brand`、`model`、`form_factor`、`vram_gb`（大于 0）、`vram_type`。
- 可以为空的字段：`bus_bits`、`bandwidth_gbps`、各项频率、`compute_units`、`tdp_w`、`release_year`。所以计算卡缺这些字段时可以入库，前提是采集器不在 `records()` 那一步因为缺位宽而把它拒掉。
- C++ 端的 `GpuItem`（`CoreBaseData.h:26-29`）和 `gpuFields`（`:61-67`）已经包含所有这些列。**C++ 数据层不需要改。**

### 2.4 项目里必须遵守的约束【现有】

- `collector.py:4`、`README_Official.md:47`：只收录官网明确给出的规格，不按型号推测参数。规格不完整就跳过，并把原因写进 skipped。
- `parse_nvidia` 在列对不齐时直接抛异常，拒绝猜列（`collector.py:295-296`）。新解析器要用同样的严格做法。
- `init_database` 现在只认识版本 0 和 1，遇到其他版本直接抛 `Unsupported database version`（`database.py:243-244`）。

---

## 3. 推荐设计与实施步骤

**设计要点：**
- 新增一个 GPU 形态 `Data Center`，不要把计算卡塞进 `Workstation`。否则侧栏和筛选会误导用户。
- 计算卡用单独的产品页解析器采集，挂在现有的 `collect_nvidia` 下面。两个来源互相独立：任意一个失败，只让 NVIDIA 状态变成 partial，不让整个品牌失败。
- 不改 C++ 数据层，只扩展 UI 的形态数组。

### 步骤 1：放宽 HBM 显存类型的识别【修改】`collector.py`

- **改哪里：** `memory_variants`（第 152、156 行）的正则 `HBM\d?` 改成 `HBM\d+E?`，大小写不敏感。`.upper()` 之后 `HBM3e` 会变成 `HBM3E`，正好和 `database.MEMORY` 一致。
- **复用：** `database.MEMORY` 的定义（`database.py:19`）。
- **验证：** 现有测试 `test_official_samples_and_missing_specs`（AMD 的 `HBM2`）仍然通过；新增断言 `memory_variants("141GB HBM3e") == [(141, "HBM3E")]`。

### 步骤 2：带宽支持 TB/s【修改】`collector.py`、`database.py`

- `parse_bandwidth_gbps`（`collector.py:108`）：单位部分扩展成 `(GB|TB)(?:/s(?:ec)?|ps)`。单位是 TB 时乘以 1000，用 `Decimal` 计算以避免浮点误差，最后返回 float。结果仍要满足 `0 < val <= 100000`。
- `database.UNIT_SCALES["bandwidth_gbps"]`（`database.py:31`）：加上 `"TB/s": 1000`，让其他来源传入字符串时也能换算。
- **验证：** `"3.35TB/s"` 得到 `3350.0`，`"4.8 TB/s"` 得到 `4800.0`。现有断言 `parse_bandwidth_gbps("320 Gb/s") is None` 仍然成立。

### 步骤 3：建一个允许缺位宽的记录构造函数【修改】`collector.py`

- 不要改 `records()` 对 GeForce/AMD/Intel 的行为：这三家缺位宽仍然要拒绝。
- **推荐做法：** 给 `records()` 加两个只能用关键字传的参数：
  - `require_bus=True`：为 `False` 时允许 `bus` 为空或解析不出位宽，此时 `bus_bits=None`。
  - `extra_fields=None`：把 `form_factor` 和 `series` 合并进输出 dict。
- 已有调用方不传这两个参数，行为不变。
- 计算卡调用时传 `require_bus=False, extra_fields={"form_factor": "Data Center", "series": "H Series"}`。
- `product_id` 的生成逻辑照旧（第 190 行）。前缀必须是 `nvidia-`，因为 `collect_and_save_gpus` 第 645 行靠这个前缀分品牌。
- **验证：** 现有的 5 个 NVIDIA/Intel/AMD 解析测试全部不受影响。

### 步骤 4：新增计算卡产品页解析器【新增】`collector.py`

1. 新增常量：
   ```python
   NVIDIA_DATACENTER_URLS = (
       "https://www.nvidia.com/en-us/data-center/h100/",
       "https://www.nvidia.com/en-us/data-center/h200/",
   )
   ```
   【待核实】这两个 URL 是否正确、是否会重定向，要先用浏览器打开确认。以后要加 A100、B200、L40S 等卡，往这个元组里加 URL 即可。

2. 新增 `parse_nvidia_datacenter(tables, source_url) -> (rows, skipped)`。复用 `TABLES_JS` 和 `wait_for_tables` 抓到的表格结构（`[[{"text","link"}]]`），按以下规则解析：
   - 找表头行：除第一格外，其余格子都满足 `^(?:NVIDIA\s+)?[A-Z]{1,2}\d{2,3}\b`（例如 `H100 SXM`、`H200 NVL`）。找不到就抛 `ValueError("NVIDIA data center table header not found")`。
   - 按第一列的标签建 `by_label`，做法照搬 `parse_nvidia` 第 297-302 行。各行长度必须和表头一致，不一致就抛异常，不猜列。
   - 字段映射如下。标签名全部【待核实】，必须以实际页面为准：

     | 页面标签（预期） | 字段 | 解析方式 |
     |---|---|---|
     | `GPU Memory` | `vram_gb` 和 `vram_type` | `memory_variants(cell)`。格子里没有类型时，只能从同一张表的 `Memory Type` 行取类型，**不能从正文宣传语推断**。取不到就把这一列跳过，记 `"<列名>: Ambiguous memory type"`。 |
     | `GPU Memory Bandwidth` | `bandwidth_gbps` | 步骤 2 改过的 `parse_bandwidth_gbps` |
     | `Max Thermal Design Power (TDP)` | `tdp_w` | 先去掉结尾的 `\s*\(configurable\)`，再调用 `parse_watts`。区间值（如 `350-400W`）返回 None，和现有策略一致。 |
     | `Interconnect` | `pcie_interface` | 匹配 `PCIe\s*Gen\s*(\d)`，得到 `"PCIe Gen N"`；匹配不到就是 None。 |
     | `Memory Interface` 或 `Memory Bus`（如果页面有） | `bus_bits` | 作为 `records()` 的 `bus` 参数传入；页面没有就传 `""`。 |
     | `CUDA Cores`（如果页面有） | `compute_units` | `parse_int_spec(max_val=200000)` |

   - 其他字段（`architecture`、各项频率、`recommended_psu_w`、`release_year`）都保持 None。**不要**根据“H 开头就是 Hopper”这类规律填架构。
   - 型号名称用表头单元格经 `clean()` 处理后的文本，`records()` 会自动加上 `NVIDIA ` 前缀。
   - 每一列各自 try/except ValueError，出错就记进 skipped，做法照搬 `parse_nvidia` 第 308-309 行。
   - 整页一条有效记录都没有时，抛 `ValueError("No complete NVIDIA data center rows found")`。

3. 系列名按型号首字母生成：`H100`/`H200` 得到 `"H Series"`，UI 的 `SeriesLabel` 会显示成“H 系列”。生成规则是 `re.match(r"(?:NVIDIA\s+)?([A-Z]{1,2})\d", model)[1] + " Series"`。

### 步骤 5：让 NVIDIA 两个来源互不影响【修改】`collector.py:524`

```python
def collect_nvidia(page):
    output, skipped = [], []
    try:
        navigate(page, NVIDIA_URL, "nvidia.com")
        rows, warns = parse_nvidia(wait_for_tables(page, "Standard Memory Config"))
        output += rows; skipped += warns
    except Exception as exc:
        skipped.append(f"{NVIDIA_URL}: {type(exc).__name__}: {exc}")
    for url in NVIDIA_DATACENTER_URLS:
        try:
            navigate(page, url, "nvidia.com")
            rows, warns = parse_nvidia_datacenter(wait_for_tables(page, "GPU Memory"), url)
            output += rows; skipped += warns
        except Exception as exc:
            skipped.append(f"{url}: {type(exc).__name__}: {exc}")
    if not output:
        raise RuntimeError("All NVIDIA sources failed: " + "; ".join(skipped))
    return output, skipped
```

- 结构照搬 `collect_intel`（`collector.py:563-572`）。
- **行为变化要写进说明：** 以前 GeForce 对比页失败会让 NVIDIA 整体变成 `failed`；改完后，只要计算卡采到了数据，状态就是 `partial`。
- `wait_for_tables` 等待的标签文字 `"GPU Memory"`【待核实】。

### 步骤 6：数据库新增形态，升级到版本 2【修改】`database.py`

1. `SCHEMA_VERSION = 2`。
2. `_create_main`（第 186-187 行）：只有 gpus 表的 CHECK 改成 `('Desktop','Mobile','Workstation','Data Center')`。cpus 表保持三种形态不变。
3. `_gpu_form(model)` 改成 `_gpu_form(model, brand)`，调用点是第 139 行。新增规则：`brand == "NVIDIA"` 且 model 匹配 `^(?:H|GH|B|GB)\d{2,3}\b` 时返回 `"Data Center"`。这只是兜底：采集器已经显式传了 `form_factor`，`_save` 第 321-322 行看到 `given_form_factor` 为真就会直接写入。
4. `_series` 的 patterns（第 72 行）加一条 `(r"^(H|GH|B|GB)\d{2,3}\b", r"\1 Series")`。model 进入这一步时已经去掉了品牌前缀（第 114 行），所以要锚定开头。
5. `init_database` 的升级路径：
   - **版本 0：** 走现有流程，建表直接用新的 CHECK，最后 `user_version=2`。
   - **版本 1 升到 2**（新增分支，要在 `BEGIN IMMEDIATE` 之后执行）：
     1. 调 `_backup_locked()`。把文件名里写死的 `-v0-` 改成参数，这里传 `-v1-`。
     2. `DROP TRIGGER gpus_fts_INSERT`、`gpus_fts_UPDATE`、`gpus_fts_DELETE`；`DROP INDEX gpus_brand_form_vram`、`gpus_memory_bus`。
     3. `ALTER TABLE gpus RENAME TO gpus_v1`，然后调 `_create_main(db, "gpus")`。
     4. 执行 `INSERT INTO gpus (GPU_FIELDS + created_at, updated_at) SELECT 同名列 FROM gpus_v1`，再 `DROP TABLE gpus_v1`。
     5. 重建两个索引。把 `_create_search` 里生成单张表触发器的代码拆成 `_create_fts_triggers(db, table, category)` 后复用，只给 gpus 重建触发器。
     6. 执行 `DELETE FROM hardware_fts WHERE category='GPU'`，再用和触发器相同的 `tag_expr` 从 gpus 表批量重建 FTS 行。`tag_expr` 也要提成函数，两处共用。
     7. `PRAGMA user_version=2`。
   - 其他版本：仍然抛异常。
6. **验证：**
   - 在临时目录里先建一个版本 1 的数据库：用改动前的代码，或在测试里手写 v1 的 DDL。插入一条 GeForce 记录，再调用新的 `init_database`。
   - 检查 `user_version == 2`；记录行数和 `created_at` 不变；`search_hardware("rtx")` 仍能命中；`backups/` 下多了 `-v1-` 备份文件。
   - 插入一条 `form_factor='Data Center'` 的记录能成功；对 cpus 表插入同样的值会被 CHECK 拒绝。

### 步骤 7：UI 增加第四种形态【修改】`CPU&GPU.cpp`

1. 第 298-300 行的三个数组各加一项：`L"Data Center"`、`L"数据中心 Data Center"`、`L"数据中心"`。
2. 在附近定义 `static constexpr int kFormCount = static_cast<int>(std::size(forms));`。
3. 把写死的数字换掉：
   - 第 1169 行：`i < 3` 改成 `i < kFormCount`。
   - 第 428 行：`4.0f * 32.0f` 改成 `(kFormCount + 1) * 32.0f`。
   - 第 1335、2592、2897 行：`i < 4` 改成 `i < kFormCount + 1`。
   - **不要改**第 1609 行（背景装饰线）和第 2234 行（图标刻度）。
4. 第 1104 行：CPU 页面在 `grouped.find` 找不到形态时会跳过，所以 CPU 页面不会冒出空的“数据中心”分组，不用改。
5. 【可选】`Summary(GpuItem)`（第 928-937 行）：`bus_bits` 为空但 `bandwidth_gbps` 有值时，第二项改成显示 `{L"带宽", Value(g.bandwidth_gbps, L"GB/s")}`，避免计算卡卡片上一直显示“位宽 --”。
6. **验证：** 用 VS 编译 CoreBase，然后手工按第 1 节的步骤 3-5 检查。用 `cl /std:c++17 /utf-8 /EHsc test_catalog.cpp` 编译并运行，确认能读取版本 2 的库。

### 步骤 8：测试与文档【新增/修改】

- `test_collector.py` 新增测试类 `DataCenterTests`，样例见第 4 节。在文件里写一段官网实测样本，注明观察日期（UTC），格式参照第 18-19 行的 `AMD_SAMPLE` 注释，并说明“仅用于测试，采集器不会拿它当兜底数据”。
- 新增 `test_database.py`，或者在 `test_collector.py` 里加：版本 1 升到 2 的迁移测试；数据中心卡写库后，用 `get_gpus("Data Center")` 读回来。
- `README_Official.md` 第 44、49、78 行：数据范围和官方来源里加上计算卡产品页 URL，并说明计算卡官网通常不提供位宽、频率，所以这些字段为空。
- 运行 `py -m unittest -v test_collector.py test_cpu_collector.py test_crawler_bridge.py`，全部通过。

---

## 4. 验收样例

以下表格是**测试夹具**，模拟 `wait_for_tables` 的返回值，用 `table()` 辅助函数（`test_collector.py:30`）构造。

### 4.1 正常输入

**输入 A**（H100 页，两列）：
```
["",                               "H100 SXM",                 "H100 NVL"]
["GPU Memory",                     "80GB HBM3",                "94GB HBM3"]
["GPU Memory Bandwidth",           "3.35TB/s",                 "3.9TB/s"]
["Max Thermal Design Power (TDP)", "Up to 700W (configurable)", "350-400W (configurable)"]
["Interconnect",                   "NVIDIA NVLink: 900GB/s PCIe Gen5: 128GB/s", "NVIDIA NVLink: 600GB/s PCIe Gen5: 128GB/s"]
```

| 检查项 | 预期 |
|---|---|
| 记录数 / skipped | 2 条 / 0 条 |
| SXM 的 `model` | `NVIDIA H100 SXM [80 GB HBM3]` |
| SXM 的 `product_id`（采集器输出） | `nvidia-nvidia-h100-sxm-80gb-hbm3` |
| SXM 的 `product_id`（入库后） | `nvidia-h100-sxm-80gb-hbm3` |
| SXM 的 `bandwidth_gbps`、`tdp_w`、`pcie_interface` | `3350.0`、`700`、`"PCIe Gen 5"` |
| NVL 的 `vram_gb`、`tdp_w` | `94`、`None`（区间值不取） |
| 两条记录的 `bus_bits`、`compute_units`、`architecture`、`release_year` | 都是 `None` |
| 两条记录的 `form_factor` / `series` / `source_url` | `"Data Center"` / `"H Series"` / 传入的 h100 URL |

**输入 B**（H200 页）：`["GPU Memory", "141GB HBM3e", "141GB HBM3e"]`，表头是 `H200 SXM`、`H200 NVL`。

预期：两条记录的 `vram_type` 都是 `"HBM3E"`，`product_id` 分别是 `…h200-sxm-141gb-hbm3e` 和 `…h200-nvl-141gb-hbm3e`，两者不冲突。

**写库：** A 和 B 的记录一起调 `save_gpus(rows, brand="nvidia")` 写进临时库。之后：
- `get_gpus("Data Center")` 返回 4 条，`series` 都是 `"H Series"`。
- `get_gpus()`（默认 Desktop）里不包含这些卡。
- `search_hardware("h100")` 有 2 条结果，`search_hardware("hbm3e")` 有 2 条结果。

**重复同步：** 同一批数据再保存一次，行数不变，`created_at` 不变，`updated_at` 更新。

### 4.2 缺失数据

| 输入 | 预期 |
|---|---|
| `GPU Memory` 是 `"80GB"`，表里也没有 `Memory Type` 行 | 这一列跳过，skipped 包含 `"H100 SXM: Ambiguous memory type"`，不入库。 |
| 整张表没有 `GPU Memory` 行 | 抛 `ValueError`。`collect_nvidia` 把它记成 `"<url>: ValueError: …"`；GeForce 记录照常返回，状态是 `partial`。 |
| 没有 `GPU Memory Bandwidth` 或 TDP 行 | 记录正常生成，对应字段是 `None`。 |
| 页面没有符合规则的表头（例如页面改版） | 抛 `ValueError("NVIDIA data center table header not found")`，该 URL 记入 skipped。 |
| 两个计算卡 URL 都返回 HTTP 404，GeForce 对比页正常 | 只有 GeForce 记录入库，`sync_logs` 状态是 `partial`，UI 提示“NVIDIA GPU 跳过 2 条”。 |
| GeForce 对比页失败，计算卡页面成功 | 只有计算卡入库，状态是 `partial`。**这是行为变化**，以前这种情况是 `failed`。 |
| 三个来源全部失败 | `collect_nvidia` 抛 `RuntimeError("All NVIDIA sources failed: …")`，状态是 `failed`，数据库不写任何 gpus 记录。这和现有逻辑一致（`collector.py:614-615`）。 |

### 4.3 边界情况

| 输入 | 预期 |
|---|---|
| 某一行的列数和表头不同 | 不把这一行放进 by_label。如果缺的是 `GPU Memory` 行，按“缺失数据”处理；**不能**错位取值。 |
| `"3.35 TB/s"`、`"3,350 GB/s"`、`"4.8TB/sec"` | 分别得到 `3350.0`、`3350.0`、`4800.0` |
| `"Up to 600W (configurable)"` / `"600W"` / `"350-400W"` | 分别得到 `600` / `600` / `None` |
| `"HBM2e"`、`"HBM3"`、`"HBM2"` | 分别得到 `HBM2E`、`HBM3`、`HBM2`。现有 AMD Vega 测试仍然通过。 |
| 带宽超过 100000 GB/s（例如误把 NVLink 总带宽当成显存带宽，数值异常大） | 返回 `None` |
| 同一个 product_id 在一次采集里出现两次但内容不同 | `collect_gpus` 抛 `Conflicting product ID`（`collector.py:596-597`），保持现有行为。 |
| 版本 1 的库里已有 GeForce 记录，用新代码打开 | 自动升到版本 2，记录和全文索引完整，生成 `-v1-` 备份。 |
| `user_version = 3` | 抛 `Unsupported database version 3`，不修改数据库。 |
| 只更新了 C++ 程序，数据库里还没有计算卡 | 侧栏不出现“数据中心”分组；筛选弹窗有 5 行，选 Data Center 后显示空状态，程序不崩溃。 |
| 在 CPU 页面打开形态筛选并选 Data Center | 显示空状态，不崩溃。 |
| GPU 的 `_gpu_form` 遇到 `"Arc A770"`（Intel）或 `"RTX A4000"` | 不会被判成 Data Center：Intel 品牌不走这条规则，`RTX A4000` 不是以 `A\d` 开头。 |

---

## 5. 待核实的假设

| 编号 | 假设 | 核实方法 | 不成立时怎么处理 |
|---|---|---|---|
| A1 | `https://www.nvidia.com/en-us/data-center/h100/` 和 `/h200/` 能直接访问，规格是用 `<table>` 渲染的 | `py collector.py --brand nvidia --show-browser`，在 DevTools 里执行 `TABLES_JS` | 如果规格是 div 网格，就要单独写 JS 抽取器，结构参照 `AMD_DATA_JS`，但输出格式仍然要和 `TABLES_JS` 一致。 |
| A2 | 规格表的标签是 `GPU Memory`、`GPU Memory Bandwidth`、`Max Thermal Design Power (TDP)`、`Interconnect`，表头是 `H100 SXM`、`H100 NVL` 这种格式 | 同 A1；把实测样本写进测试夹具，并注明日期 | 按实际标签修改映射表。标签允许设多个别名，写法参照 `parse_intel` 里的 `get(*labels)`。 |
| A3 | 规格表的显存格子里直接写了 HBM 类型 | 同 A1 | 如果只在正文里出现，按“不猜参数”原则，这一列会被跳过，H100/H200 就无法入库。**需要用户决定**：是否允许读取同一页面规格区内的明确声明（例如表格上方的 “80GB HBM3” 小标题）。没有用户确认之前不要实现这一点。 |
| A4 | 官网产品页不提供位宽、CUDA 核心数、频率 | 同 A1 | 如果提供了，就按映射表填进去，不需要改其他设计。 |
| A5 | 用户能接受新增 `Data Center` 形态，以及数据库从版本 1 升到 2 | 交付前和用户确认 | 如果用户不想改数据库结构，退而求其次：`form_factor` 用 `'Workstation'`，`series` 用 `'Data Center H Series'`。这样可以省掉步骤 6 的迁移和步骤 7 的数组扩展，但计算卡会出现在“工作站”分组下。 |
| A6 | “H100、H200 等”里的“等”首批不包括 H800、H20、A100、B200 | 和用户确认范围 | 往 `NVIDIA_DATACENTER_URLS` 里加 URL 即可。注意：H800/H20 在 en-us 站点可能没有产品页；A100 的显存是 HBM2e，有 40/80 GB 两种，会走 `memory_variants` 的多变体路径。 |
| A7 | `CoreBase.py` 和 `CoreBaseSync.h` 没有写死 GPU 形态或 NVIDIA 数据源 | 我没有读这两个文件，交给 Codex 前用 grep 搜 `Desktop`、`Workstation`、`collect_nvidia` 确认 | 有写死的话，同步修改。 |
| A8 | `CPU&GPU.cpp` 中除第 2 节列出的位置外，没有别的地方依赖“3 种形态 / 4 行弹窗” | 全文搜 `forms`、`formLabels`、`FilterPopupRowRect`、`< 3`、`< 4` | 统一改成 `kFormCount`。 |
| A9 | SQLite 在 `ALTER TABLE … RENAME` 时，因为已经先 DROP 了触发器和索引，不会出现同名冲突 | 迁移测试覆盖 | 如果出现冲突，改成先建 `gpus_new`、复制数据、删掉旧表、再把 `gpus_new` 改名为 `gpus`，然后重建触发器和索引。 |

**涉及代码的范围：**
- **现有代码，只读或复用：** `clean`、`slug`、`parse_int_spec`、`parse_watts`、`_split_variants`、`TABLES_JS`、`wait_for_tables`、`navigate`、`collect_gpus`、`collect_and_save_gpus`、`database._save`、`_normalize`、`_audit`、`_backup_locked`（只把文件名参数化）、`crawler_bridge.py`（不改），以及 `CoreBaseData.h` 全部（不改）。
- **修改：** `memory_variants`、`parse_bandwidth_gbps`、`records`、`collect_nvidia`、`UNIT_SCALES`、`_gpu_form`、`_series`、`_create_main`、`_create_search`（拆函数）、`init_database`、`CPU&GPU.cpp` 的形态数组和第 2 节列出的那些循环与弹窗尺寸、`README_Official.md`。
- **新增：** `NVIDIA_DATACENTER_URLS`、`parse_nvidia_datacenter`、`_create_fts_triggers`、版本 1 升到 2 的迁移分支、`kFormCount`、`DataCenterTests`、迁移测试。
