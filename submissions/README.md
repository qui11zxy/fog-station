# 提交你的 Bot

在本目录下新建独立子目录，建议使用 GitHub 用户名和 Bot 名称，例如 submissions/alice-patrol/。通过 Pull Request 提交，修改范围限于自己的子目录。不要覆盖裁判、地图或其他人的程序。

## 提交内容

- 完整源码和必要的本地资源。若依赖第三方库，说明版本、安装方式和许可。
- README.md，说明作者、Bot 名称、支持的比赛模式、运行环境、编译方式、启动命令与策略简介。支持外部会议时写明反馈文件、指令文件和指令语法。
- 不要提交编译产物、对局日志、回放、私有反馈、密钥或账号凭据。只提交有权以本仓库 MIT 许可发布的内容。

## 本地验证

从仓库根目录将 arena/demo.json 复制为 arena/local.json。保留其他两个席位，将第一个玩家对象换成你的 Bot。cwd 相对于配置文件所在目录，启动命令相对于 cwd。

```json
{"name":"Patrol","cwd":"../submissions/alice-patrol","cmd":["python","bot.py"]}
```

C++17 选手可以复用 ../../arena/station.hpp。先编译，再将命令数组改为 ["./bot.exe"]。以下命令均在根目录运行。

```sh
g++ -std=c++17 -O2 submissions/alice-patrol/bot.cpp -o submissions/alice-patrol/bot.exe
python arena/referee.py arena/local.json --mode auto
```

Python 选手跳过编译。确认运行至 end，查看 match.jsonl 中的 timeout、invalid_turn 和 disabled 事件。提交时附上测试环境和结果摘要，不上传 local.json。
