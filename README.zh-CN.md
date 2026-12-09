# 知澜骑行分析

[English](README.md)

用 Python 在本地解析骑行 FIT 活动，分析功率与训练数据。骑行者可以通过命令行查看结果，开发者可以在脚本或笔记本中调用同一套接口。

## 从源码安装

准备 Python 3.10 或更新版本和 Git，获取源码后，在项目目录中运行：

```sh
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell 改用 .venv\Scripts\Activate.ps1
python -m pip install .
zhilan-cycling --help
```

运行时仅使用 Python 标准库，安装过程可能下载构建工具。

## 复现合成骑行

在项目目录运行以下命令。生成器采用虚构常量，并在指定路径创建新文件。

```sh
mkdir demo-output
python examples/generate_synthetic_fit.py demo-output/synthetic.fit
zhilan-cycling demo-output/synthetic.fit --ftp 250 --window 0 1200 --output demo-output/report.json --csv demo-output/records.csv
```

预期结果为 1,484 条实测功率样本、三个活动连续段、两圈、60 秒最大平均功率 240 W，以及选定窗口约 3.70% 的 Pa:Hr。示例包含一次暂停、一个缺失的时间点和一段实测零功率。再次生成时可使用新的输出目录。省略 `--output` 会将 JSON 写到标准输出，`--csv` 可选。也可使用 `python -m zhilan_cycling_analysis`。

分析自己的活动时，替换为本地 FIT 路径并提供该次活动适用的 FTP（瓦）。FTP 和体重均可省略且没有默认值。同时提供 `--ftp` 和 `--weight`（千克）时，报告还会给出 FTP 的 W/kg。

```python
from zhilan_cycling_analysis import analyze, read_fit

messages = read_fit("demo-output/synthetic.fit")
report = analyze(messages, ftp=250, window=(0, 1200))
print(report["record_summary"]["mmp_contiguous_w"]["60"])
```

`read_fit` 返回筛选后的逐记录、活动汇总、分圈和计时事件字段，时间戳为 Unix 秒。`analyze` 接受这些消息组，生成版本为 1 的报告结构。导出以第一条观测记录为时间原点，窗口用秒表示，范围为 `[起点, 终点)`。CSV 依次使用秒、瓦、次/分钟、转/分钟、米/秒、米（设备报告距离），空单元格代表缺值。

## 指标与限制

- 设备汇总和计算出的样本汇总分别呈现。均值按样本计算，纳入实测零功率，跳过缺值。
- 计时边界、非 1 秒采样间隔或功率缺值会中断滚动功率窗口。最大平均功率采用 1 秒至 2 小时之间的一组预定时长。NP 估算采用完整 30 秒滚动均值的四次方平均，再开四次方根。
- IF 估算为 NP 除以 FTP，TSS 估算为 `100 × IF² × 设备净计时小时数`。两者要求提供 FTP、有至少 30 个完整 NP 窗口，以及每设备净计时秒对应 0.95–1.05 个功率样本。该阈值是覆盖率启发式规则。样本做功假设每个样本持续一秒，整次活动做功优先参考设备字段。
- Pa:Hr 表示选定窗口前后两半的功率/心率比下降百分比，要求单个连续段至少 20 分钟，且每半至少有 95% 合格配对样本。解读前请自行选定可比的稳态骑行区间。
- 短缺口敏感性分析单独呈现，仅在相邻记录相隔 2–3 秒且期间没有计时边界时进行插补。计时事件缺失时可能遗漏暂停。负荷估算和 CSV 使用实测样本。
- 内置解码器校验 CRC，支持常用活动字段、两种字节序和部分压缩时间戳定义。支持单 session 活动，跳过开发者字段，拒绝链式文件及明确标为非骑行的活动。各设备型号的兼容性仍待验证。

分析在本地运行。JSON 和 CSV 省略坐标、设备标识和绝对时间戳，但仍含运动数据，也可能含 FTP 或体重等个人参数。请妥善保管真实活动导出。

参见[贡献指南](CONTRIBUTING.md)、[版本记录](CHANGELOG.md)、[第三方声明](THIRD_PARTY_NOTICES.md)和 [MIT 许可证](LICENSE)。
