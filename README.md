# 批量随机数生成器

一款中文 Windows 桌面工具，可按指定范围、行数、列数和批次数生成随机数。数据在本地生成，支持直接复制到表格，或一次导出为 Excel 工作簿，每批一张工作表。

**[下载 Windows 64 位版](https://github.com/Otoember/batch-rng/releases/latest/download/Batch-RNG-Windows-x64.exe)** · [版本与校验值](https://github.com/Otoember/batch-rng/releases/latest) · [详细使用说明](docs/guide.md)

## 快速使用

1. 双击下载的 EXE，无需安装 Python 或 Excel。
2. 填写范围、行列数和批次数。小数位数可设为 0–15，填 0 生成整数。重复规则可选允许重复、每批内不重复或全部批次不重复。
3. 点击「生成随机数」预览，再点「导出 Excel」。也可以框选一部分数据直接复制。

例如，设置范围为 −1 到 1、保留 2 位小数、20 行 × 8 列、共 3 批，选择「每批内不重复」，即可得到 3 张工作表，每张包含 160 个不同的数。

![随机数生成器主界面，展示两位小数和每批内不重复](docs/preview.png)

日常使用推荐默认的系统随机模式。XOR、ADD 和 SHAKE256 联合模式供对比实验使用，区别见[模式说明](docs/modes.png)。

## 从源码运行

在项目目录中执行以下命令。Windows 64 位、Python 3.13 环境下已通过 25 项测试。

```powershell
python -m pip install -r requirements.txt
python app.py
```

[测试与打包步骤](docs/guide.md#从源码运行) · [命令行整数生成器](docs/cli.md)
