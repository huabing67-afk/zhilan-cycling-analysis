# Contributing / 参与贡献

Report the Python version, project version, expected result and reproducible steps. For FIT compatibility and metric bugs, share a minimal synthetic reproducer generated from fictional constants. Keep personal activities, exports, device identifiers, and private service information off issues and pull requests.

请附上 Python 版本、项目版本、预期结果和复现步骤。FIT 兼容性及指标问题请使用虚构常量生成最小示例。请勿在 Issue 或 PR 中附上个人活动、导出结果、设备标识或私人服务信息。

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

For parser changes, cite the relevant public format specification and explain which messages and fields you support. For metric changes, state the units and the treatment of zero values, missing samples, pauses and irregular sampling. Add a synthetic regression case that used to fail. Update both READMEs and the changelog when behavior changes.

修改解析器时，请引用公开格式规范并说明支持的消息和字段。修改指标时，请说明单位以及零值、缺失值、暂停和非等间隔采样的处理规则，并补充能复现旧问题的合成测试。对外行为变动请同步更新中英文 README 和版本记录。

Before a release, run the tests, build the wheel and source distribution, and inspect the files and Git objects intended for publication. Include the origin and redistribution terms of any proposed third-party code or fixtures.

发行前请运行测试、构建 wheel 和源码包，并检查全部待公开文件及 Git 对象。若引入第三方代码或测试材料，请提供出处和再分发条款。
