# 审查结果：H100/H200 计算卡加入 NVIDIA 显卡库（task-OJB489v7）

我读了任务书、diff 和 `implementation.md`，并对照 `Collector.py`、`Database.py`、`CPU&GPU.cpp`、`test_database.py` 及相关测试核对了每条验收条件。下文只谈本次任务的改动。

## 已确认问题

**1. 按现在的官网数据，H100/H200 一条也不会入库，NVIDIA 同步会一直显示“部分完成”（阻断需求，需要你决定）**
- **位置：** `Collector.py:163-168` 的 `memory_variants`（官网显存格没写类型时报 `Ambiguous memory type`），以及 `parse_nvidia_datacenter` 末尾的 `raise ValueError("No complete NVIDIA data center rows found…")`。
- **触发样例：** README 和 `implementation.md` 都说，2026-11-29 官网规格表的显存格只写 `80GB`、`94GB`、`141GB`，没有类型，表里也没有 `Memory Type` 行。测试夹具 `H100_TABLE`、`H200_TABLE` 就是这个格式，`test_incomplete_and_misaligned_tables` 也确认这两张表都会抛异常。
- **预期结果：** 任务书第 1 节第 1、3、5 步：预览输出里有 `NVIDIA H100 SXM [80 GB HBM3]` 等记录，UI 里有“数据中心 → H 系列”，能搜到 `h100`。
- **实际行为：** 两个计算卡网址都整页抛 `ValueError`，`collect_nvidia` 把它记为 2 条 skipped。结果是 GeForce 照常入库，计算卡一条没有。`sync_logs` 以前全部成功时写 `success`，现在每次都写 `partial`，UI 一直提示“NVIDIA GPU 跳过 2 条”。
- **说明：** Codex 按任务书假设 A3“不推断显存类型”处理，做法没错，也在实现说明里写清了。但从你的角度看，功能代码已经接好，库里却没有新卡。下一步要你定：是否允许读取同一官网页面规格区内明确写出的类型（如 “80GB HBM3” 小标题），或者读取 NVIDIA 官方数据手册。

**2. 只要有一行列数不对，整页数据就全部丢掉（较轻，和验收样例不一致）**
- **位置：** `parse_nvidia_datacenter` 中的 `if len(row) != len(header) or row[0] in by_label: raise ValueError(...)`。
- **触发样例：** 表头 3 列，`GPU Memory`、`GPU Memory Bandwidth` 都正常，但 `Interconnect` 行只有 2 列。
- **预期结果：** 任务书 4.3 节写的是“不把这一行放进 by_label；缺的是 GPU Memory 行时才按缺失数据处理”。按这个写法，只有 `pcie_interface` 应该是 None，记录照常生成。
- **实际行为：** 整页抛 `alignment` 错误，这个网址的所有变体都进 skipped。
- **说明：** 任务书第 3 节第 4 步要求“长度不一致就抛异常”，和 4.3 节互相矛盾，实现选了更严格的写法。可以接受，但建议说明一下，或者只对 `GPU Memory` 行这样严格处理。

**3. 没给位宽的计算卡，官网写了模糊的位宽时会被静默清空（较轻）**
- **位置：** `Collector.py:180-183`。
- **触发样例：** 调用时传 `require_bus=False`，单个显存变体，`bus="4096-bit / 5120-bit"`。
- **预期结果：** 按“不猜参数”的原则，这种情况应该跳过并说明原因，或者至少写进 skipped。
- **实际行为：** `widths` 直接变成 `[None]`，记录正常生成，`bus_bits` 为 None，不留任何提示。目前计算卡页面没有位宽行，所以暂时不会触发。

## 已核对、没有发现问题的部分
- **HBM 类型识别：** `MEMORY` 是非捕获组，所以 `MEMORY + r"\b"` 对每个候选项都生效。`HBM3e` 会转成 `HBM3E`，和数据库的格式一致。
- **带宽单位：** `TB/s` 用 `Decimal` 换算，超过 100000 返回 None。`UNIT_SCALES` 里也加了 `TB/s`。
- **GeForce/AMD/Intel 不受影响：** 不传参数时 `records()` 仍然要求位宽，测试里有专门的断言。
- **版本 1 升到 2 的迁移顺序：**
  - 先改表名，再删触发器，接着建新表、清掉 GPU 的全文索引行、重建触发器。复制数据时由触发器重建索引，再删旧表，最后建索引。
  - 旧索引随 `DROP TABLE gpus_v1` 一起删除，所以和新索引不会重名。
  - 没有外键或视图引用 `gpus`。`PRAGMA user_version=2` 和迁移在同一个事务里提交。
- **未知版本：** `connect()` 在设置 WAL 之前就检查版本，版本 3 的库不会被改动，测试也验证了文件字节不变。
- **形态和系列的兜底：** 只对 NVIDIA 生效，`Arc A770`、`B580`、`RTX A4000` 都不会被判成 Data Center，有测试覆盖。
- **C++ 界面：** 形态数组加了 `static_assert` 检查长度。弹窗高度和 3 处行循环都改成按 `kFormCount` 计算，`DrawFilterPopup` 用 `forms[i-1]` 取值，不会越界。其余 `i < 3` 的循环（品牌 logo、首页卡片、规格行等）都和形态无关。`std::size` 需要的 `<array>` 已经包含。

## 待运行验证（我没有执行）
1. 联网运行 `py collector.py --brand nvidia --show-browser`：确认两个网址可以访问，规格是 `<table>` 渲染的，标签文字和 `wait_for_tables(page, "GPU Memory")` 能对上，官网确实没写显存类型。问题 1 是否成立取决于这一点。
2. 运行 `py -m unittest -v test_collector.py test_database.py test_cpu_collector.py test_crawler_bridge.py`：Codex 说 43 项全部通过，我没有复跑。
3. 用改动前的代码建一个版本 1 的库，再用新代码打开：`test_database.py` 的 v1 夹具是用新代码去掉 CHECK 后模拟的，只有 Codex 说做过真实旧库的验证。
4. 用 VS 编译桌面程序，手工查看 5 行筛选弹窗的位置有没有遮挡，以及 CPU 页面选 Data Center 后显示空状态。

**审查结论：** 代码本身没有发现阻断性错误，迁移、解析和界面扩展都符合任务书；但按目前官网的数据，H100/H200 实际不会入库，在你决定显存类型的来源规则之前，这个需求还不算完成。
