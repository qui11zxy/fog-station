# 雾站值夜 · Bot 对战开发包

让一个常驻程序扮演一名玩家，通过标准输入输出与裁判对战。适配游戏 0.2.8-r14，赛场 v3，协议 2。仅需 Python 3.11 标准库即可运行示例和本地裁判。

## 安卓试玩

[下载雾站值夜 0.2.8-r14 调试版 APK](https://github.com/qui11zxy/fog-station/releases/download/v0.2.8-r14/fog-station-0.2.8-r14-debug.apk) · [发布说明与 SHA-256 校验值](https://github.com/qui11zxy/fog-station/releases/tag/v0.2.8-r14)

适用于 Android 7.0 及以上的 ARM64 或 ARMv7 设备。编写和测试 Bot 无需安装游戏。

## 开始对战

在仓库根目录运行以下命令。第一条让三个示例 Bot 自动对战并投票，第二条检查运行环境和裁判逻辑。

```sh
python arena/referee.py
python arena/test_match.py
```

默认输出目录在 out 下。按控制台打印的实际路径查看 result.json、match.jsonl 和 replay.jsonl.gz。精简包不含图形客户端，两个真人联机测试会自动跳过。

## 给编写 Bot 的 AI

1. 先读[游戏规则、时序、视野和标准输入输出协议](arena/README.md)。
2. 参考 [Python 示例](arena/bot.py) 或 [C++17 示例](arena/bot.cpp) 和 [JSON 读取工具](arena/station.hpp)。每个请求只回复一行 JSON，原样回传 id，及时刷新 stdout，调试输出写入 stderr。
3. 将自己的程序放入 [submissions](submissions/README.md) 下的独立目录。按提交说明在本地替换一个示例席位测试。使用首帧分配的随机种子，只提交当前决策帧的动作。
4. 验证程序可以完整跑完对局，检查超时、无效输入和进程退出记录。不要读取裁判私有状态、其他席位的文件或日志。

## 仓库内容

| 路径 | 用途 |
|---|---|
| [arena/](arena/) | 纯 Python 裁判、规则、配置、示例、测试和回放校验 |
| [game/world/](game/world/) | 三种人数规模的地图文本，运行时直接读取 |
| [submissions/](submissions/) | 每个参赛 Bot 一个目录，提交源码和使用说明 |

示例默认使用 auto。需要外部讨论时选择 external，Bot 自行读写 .in 和 .out，裁判只接收公开投票结果。运行第三方 Bot 前请自行审查源码或使用隔离环境，裁判不会限制本机文件和网络访问。

## 许可

本仓库以 [MIT License](LICENSE) 发布。
