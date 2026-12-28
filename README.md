CoreBase

A CPU and GPU specifications database project.

用于收集、查询和比较 CPU 与显卡的参数规格。

可快速查找官方参数，用于比较参数信息，适合自行DIY玩家

状态
Early development / 开发初期demo版


合伙人：LABOR-sky & Mono


## Windows x64 发布版

安装 Visual Studio 的 Desktop development with C++ 和 Windows SDK，使用 Python 3.11 或更新版本。在项目根目录运行以下 PowerShell 命令。

    python -B -m unittest discover
    .\release.cmd

构建时会用 SQLite 备份接口生成数据库快照并执行 C++ 读取测试。成功后只需分发 dist\CoreBase.exe。首次运行将数据库放在 %LOCALAPPDATA%\CoreBase，后续启动会更新采集脚本和目录文件，保留已有数据库。要使用新版内置数据，请先退出程序并备份整个数据目录，再将原目录改名。

离线查询无需 Python。在线同步需在同一个 Python 环境安装依赖，并在必要时将 COREBASE_PYTHON 指向该解释器。

    python -m pip install -r requirements-official.txt
    python -m playwright install chromium

提交源码并推送后，在 GitHub Releases 新建版本，选择对应提交和新标签，上传 CoreBase.exe，检查版本说明后发布。请勿把 build 或 dist 提交到源码分支。
