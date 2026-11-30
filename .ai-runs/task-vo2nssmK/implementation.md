已补齐 NVIDIA 首批目录，收录 **36 个显存变体**，其中桌面卡 17 个、工作站卡 8 个、数据中心卡 11 个。8800 GT 的 512 MB 和 1 GB 版本可独立检索，H100、H200 的 SXM 和 NVL 四个变体均通过合并验证。**53 项回归测试全部通过。**

### 本次修改的文件

| 文件 | 修改内容 |
|---|---|
| [nvidia_catalog.json](G:/CoreBase/nvidia_catalog.json) | 新增 36 个变体，每条附规格来源。历史 GeForce 的部分条目采用板卡厂商官方资料，包括微星的 [8800 GT 512 MB](https://www.msi.com/Graphics-Card/NX8800GTT2D512E/Specification) 和 [1 GB](https://www.msi.com/Graphics-Card/NX8800GTT2D1GE/Specification)。 |
| [collector.py](G:/CoreBase/collector.py) | 支持运行时替换目录路径。核对源码后还修正了目录与在线记录的主键对齐，保留仅在线记录的历史 ID，并在字段合并前检测重复 ID 冲突。 |
| [test_nvidia_catalog.py](G:/CoreBase/test_nvidia_catalog.py) | 新增真实目录校验，覆盖主键、系列、年份、四个计算卡变体、临时库搜索和显示字段。 |
| [test_collector.py](G:/CoreBase/test_collector.py) | 增加 MB 和小数 GB 容量、损坏目录、无效条目、容量不符、显存类型冲突及合并优先级测试。 |
| [test_crawler_bridge.py](G:/CoreBase/test_crawler_bridge.py) | 使用独立临时库验证 6 种同步场景，逐项检查状态、写入数、跳过数和失败网址。 |
| [README_Official.md](G:/CoreBase/README_Official.md) | 更新 v3 迁移、目录来源、在线合并、断网同步和显存显示说明。 |

### 测试命令与实际结果

下表中的 `python` 使用本机的 `I:\Pyhton\python.exe`。数据库写入和 C++ 构建均在临时目录完成。

| 命令或检查 | 实际结果 |
|---|---|
| `python -B -m unittest -v test_collector.py test_database.py test_cpu_collector.py test_crawler_bridge.py test_nvidia_catalog.py` | 53 项通过。修改前单独运行桥接测试时复现了 3 个失败子场景。 |
| `python -B collector.py --brand nvidia` | 预览返回 36 条目录记录。三个官网网址均被当前网络环境拒绝，报告逐条记录了原因。 |
| `python -B collector.py --brand nvidia --save` | 临时库同步日志为 `partial`，写入或更新 36 条，跳过 3 条。 |
| `python -B replay_check.py`（临时验证脚本） | 真实 Chromium 回放三张规格表，经桌面同步桥接写入 37 条，状态为 `success`，跳过 0 条。四个 H100/H200 变体各出现一次。 |
| 对项目库副本运行 `database.init_database()` 和 `PRAGMA integrity_check` | 副本从 v1 升至 v3，生成 v1、v2 两份备份，完整性检查返回 `ok`。 |
| `.vscode\build-corebase.cmd`、`test_catalog.exe hardware.db`、`ui_checks.exe` | 构建和 C++ 验证通过。临时库显示 3 个分组、28 个系列，年份排序、展开收起和滚动末行检查通过。六个指定搜索词均命中，8800 GT 卡片字段为 `512 MB GDDR3`、`256 bit`。 |

### 未验证事项

- **三个官网实时加载后的端到端成功同步**仍未验证。Chromium 对三个网址均返回 `ERR_NETWORK_ACCESS_DENIED`，成功路径使用本地页面样本验证。
- **桌面窗口的实际绘制和鼠标操作**仍未目测。桌面控制工具未批准打开 CoreBase，界面结果来自编译后的 C++ 逻辑检查。

项目原库、WAL 和 SHM 文件的哈希与执行前一致。已有本地修改已保留，未提交或推送 Git。