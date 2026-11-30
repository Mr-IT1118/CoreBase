已实现 H100、H200 的采集解析、数据库迁移和桌面筛选，**43 项自动化测试全部通过**。四个变体已用测试样本在临时库验证入库、搜索和重复同步。项目原有本地文件已保留，未写入项目的 `hardware.db`，未提交或推送 Git。

**当前官网同步仍会跳过这四个变体。** NVIDIA 的 H100、H200 产品规格表只列了 80 GB、94 GB 和 141 GB 的容量，没有列出显存类型。按任务书的规则，采集器会报告具体网址、型号和原因，GeForce 仍可正常入库。要从当前官网实际收录四个变体，还需确认是否允许按**完整型号和容量**匹配 NVIDIA 官方技术文档中的显存类型。[H100 产品规格](https://www.nvidia.com/en-us/data-center/h100/) · [H200 产品规格](https://www.nvidia.com/en-us/data-center/h200/)

### 本次修改或新增的项目文件

| 文件 | 变更 |
|---|---|
| [collector.py](G:/CoreBase/collector.py) | 独立采集 GeForce、H100 和 H200，按变体解析显存、带宽、功耗和接口，记录来源失败及跳过原因。 |
| [database.py](G:/CoreBase/database.py) | 增加 GPU 的 `Data Center` 形态，支持从 v1 备份并迁移到 v2，保留原记录、时间戳和全文搜索。 |
| [CPU&GPU.cpp](G:/CoreBase/CPU&GPU.cpp) | 增加“数据中心 Data Center”侧栏分组和第五行筛选项，更新菜单绘制及点击范围。 |
| [README_Official.md](G:/CoreBase/README_Official.md) | 补充官方来源、当前缺失字段、同步状态和迁移说明。 |
| [test_collector.py](G:/CoreBase/test_collector.py) | 增加官网样本及四变体解析、缺失字段、错列、搜索和重复同步测试。 |
| [test_database.py](G:/CoreBase/test_database.py) | 新增 v0、v1 迁移、备份、全文索引、CPU 形态约束和未知版本保护测试。 |
| [test_crawler_bridge.py](G:/CoreBase/test_crawler_bridge.py) | 增加 NVIDIA 三个来源全部成功、部分失败和全部失败时的同步报告与日志测试。 |

### 测试命令与实际结果

| 命令 | 实际结果 |
|---|---|
| `G:\Python\python.exe -B -m unittest -v test_collector.py test_cpu_collector.py test_crawler_bridge.py test_database.py` | 43 项通过。 |
| `.vscode\build-corebase.cmd` | 在临时源码副本中成功编译并链接桌面程序。 |
| `cl /std:c++17 /utf-8 /EHsc test_catalog.cpp`，随后运行 `.\test_catalog.exe .\hardware.db` | 成功读取临时 v2 库。该库由改动前的代码创建，迁移后原有 3 条 GPU 记录逐字段一致；加入 4 条测试变体后，读到 5 条 NVIDIA GPU。 |
| `ui_smoke.exe`（临时 C++ 测试程序） | 通过品牌计数、H 系列、第五行筛选、`h100`／`hbm3e`／`80gb` 搜索、缺位宽显示 `--` 和 CPU 空状态检查。 |
| `git -c safe.directory=G:/CoreBase diff --check` | 通过，仅提示工作区换行符转换。 |

### 未验证事项

- **实时采集端到端运行**：`G:\Python\python.exe -B collector.py --brand nvidia` 因当前 Python 缺少 Playwright 退出。本地直连官网也受到网络限制。官网规格表已通过网页核对。
- **桌面窗口的最终视觉效果**：Computer Use 未获准打开临时测试程序，未完成截图目检。菜单点击、筛选结果及卡片显示文本已通过 C++ 测试验证。