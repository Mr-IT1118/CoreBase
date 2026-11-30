# CoreBase 官网显卡采集器

## 运行采集器

在项目目录中运行采集器。数据库模块首次打开 v1 或 v2 库时，会在库文件同目录的 `backups/` 下备份每一步升级前的版本。v2 支持数据中心卡，v3 新增 MB 精度的显存容量 `vram_mb`，并保留已有产品主键和创建时间。

先预览 AMD 数据，不写数据库：

```powershell
cd G:\CoreBase
py collector.py --brand amd --show-browser
```

采集 AMD 并写入现有数据库：

```powershell
py collector.py --brand amd --show-browser --save
```

`--save` 调用你原有的 `database.py`，按 `product_id` 新增或更新记录。它不会清空数据库，也不会删除之前的 NVIDIA、Intel 或示例记录。

其他品牌：

```powershell
py collector.py --brand nvidia
py collector.py --brand nvidia --save
py collector.py --brand intel --show-browser --save
```

原有 `py CoreBase.py` 仍然兼容：它会尝试采集三个品牌并保存成功返回的数据。只需采集 AMD 时，使用上面的单品牌命令即可。

## 修复内容

- AMD：读取规格表容器公开的 `data-json` 属性，其中的 `items` 是驱动整张表的数据。已移除点击 Next 的循环，因此不再依赖分页刷新时机。
- 有页面条目计数时，会将它与数据项总数核对。计数尚未渲染时，仍可解析已经到达的完整 JSON 属性；不把当前可见的 25 行当作全部结果。
- 加载：等待主文档响应开始，再等待所需数据，避免无关脚本拖延 `DOMContentLoaded`。暂时性连接错误或导航超时最多重试一次；HTTP 403 等拒绝访问不会反复重试。
- 保留 `--disable-http2`，默认验证 HTTPS 证书。
- 品牌参数不再区分大小写，`--brand AMD` 也可以。
- 新增 `--save`，直接将选定品牌的验证结果存入现有数据库。未加这个参数时只预览。

## 数据范围与限制

- NVIDIA 同步读取 GeForce 对比页、H100 和 H200 产品页，以及仓库根目录的 `nvidia_catalog.json`。目录从 GeForce 8 系列起补充桌面老卡、工作站卡和计算卡。每个型号的每种显存配置单独一条，例如 8800 GT 的 512 MB 和 1 GB 版本。可在桌面端、工作站、数据中心三个分组浏览，或搜索 `8800`、`512mb`、`v100`、`hbm3e`。
- 同一显存变体合并为一条。优先采用在线规格和来源网址，缺值由目录补齐，系列和形态采用目录值。H100、H200 的 SXM 和 NVL 分开匹配，只有型号和容量都与目录一致时才补显存类型。页面明确给出类型时采用页面值，冲突写入报告。
- 容量按 1 GB = 1024 MB 换算。非整 GB 以 MB 显示，例如 512 MB GDDR3 和 1536 MB GDDR5。Tesla K80 等双 GPU 板卡按整卡计容量，`2x 384-bit` 表示每颗 GPU 的位宽为 384 bit。
- AMD：官网 Graphics Specifications 表中的 Desktop / Component 条目。带 Notebook 的混合条目无法明确区分桌面版本，因此跳过；纯笔记本条目不在采集范围。
- Intel：当前 Arc 产品目录中已列出的桌面产品规格页。
- 所有变体都需要可核实的显存容量和类型。桌面卡和工作站卡还需要明确的位宽。计算卡未公布的位宽、频率等字段留空。
- AMD 的字段是 Max Memory Size，只表示表中列出的最大容量，不代表收录了该显卡所有显存版本。
- NVIDIA 目录按可查证的规格逐步扩充，当前收录部分历史型号。笔记本、OEM 专属型号和厂商超频版不在本批范围。

`collector_report.json` 记录各来源的结果。所有来源均成功且没有跳过记录时，同步日志为 `success`。目录缺失但有可用在线记录时，日志为 `partial`，报告附有以 `catalog:` 开头的原因。三个网址都无法访问时，仍会保存有效目录记录，并逐条列出失败网址。在线和目录都没有可用记录时，日志为 `failed`。重新同步会按产品 ID 更新规格。

## AMD 采集器的历史验证

- 实际检查 AMD 官网：HTML 数据属性有 204 个条目；与当前显示的 50 行逐项核对显存容量、类型和位宽，无差异。条目数量可能随官网更新变化。
- 18 项离线回归测试通过，覆盖官网数据样本、缺失字段、重复数据、条目计数、导航重试、NVIDIA / Intel 原有解析及失败时不写库。
- 使用你现有 `database.py`，在临时 SQLite 文件中验证写入与重复更新：没有新增重复记录，已有记录保留。
- 检查了 Python 3.10 语法兼容性，离线测试使用 Python 3.12.2。
- 本次执行环境无法安装 Playwright，因此尚未端到端运行这份 Python 爬虫连接官网。官网数据结构已经实查，但你电脑上的网络、后台浏览器加载仍需用上面的命令验证；不能保证所有网络超时都已消除。

在项目目录运行离线回归测试：

```powershell
py -B -m unittest -v test_collector.py test_database.py test_cpu_collector.py test_crawler_bridge.py test_nvidia_catalog.py
```

## 首次安装时才需要

如果此前已经能运行 Playwright，无需重复安装。新环境需要：

```powershell
py -m pip install -r requirements-official.txt
py -m playwright install chromium
```

## 官方来源

目录条目由人工核对。每条的 HTTPS `source_url` 必须能查到该变体的容量、显存类型和已填写的位宽。优先使用 NVIDIA 产品页、规格书和架构文档。部分 GeForce 变体采用板卡厂商的官方规格，例如微星分别列出了 8800 GT 标准频率板卡的 512 MB 和 1 GB 配置。日常同步直接读取本地目录。

- https://www.nvidia.com/en-us/geforce/graphics-cards/compare/
- https://www.nvidia.com/en-us/data-center/h100/
- https://www.nvidia.com/en-us/data-center/h200/
- https://www.amd.com/en/products/specifications/graphics.html
- https://www.intel.com/content/www/us/en/ark/products/series/227960/intel-arc-dedicated-graphics-family.html
