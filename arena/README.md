# 雾站值夜 · 独立 Bot 赛场 v3

适配游戏 0.2.8-r14。默认裁判只需 Python 3.11 标准库，支持不同语言的常驻进程同场比赛。直接解压，保留 game/world 中的三张文本地图。纯 Bot 对局无需 Godot、pip、编译器或网络。只在选用 C++ Bot 时自行编译该 Bot。

## 主持人快速开始

在解压根目录运行。

```powershell
python arena/referee.py
python arena/referee.py arena/demo.json --mode external --out out/table01
```

第一局是自动短局，第二局会停在会议。输出目录必须尚不存在，省略 --out 时自动生成。纯 Bot 局尽快推进，每个决策点并行发出请求，收齐或超时后按席位编号提交。同一席进程整局常驻。Ctrl+C 结束裁判，未提供中断续局。执行 python arena/test_match.py 可跑集成测试。

- demo.json 为 5 秒白天、5 秒夜晚，纯 Bot 直接投票，投票最多 15 秒，每 2 tick 决策。正式混合局用 arena/mixed.json。自定配置中 players 按顺序从 1 编号，名字唯一，最长 12 字符。每席填 {"name":"M","cmd":["python","bot.py"]} 或 {"name":"M","human":true}。cmd 是参数数组，不经过 shell，工作目录是配置文件所在目录。首项 python 会换成裁判所用解释器。也可用编译好的可执行文件。
- killers 为 1–4，剩余 Safer 为 1–8。2–4、5–8、9–12 人分别用小、中、大图。默认 day_ticks 和 night_ticks 各 2000，范围 1–36000。默认 vote_seconds 为 60，timeout_ms 为 250。可选固定整数 seed（建议 0 到 2^50 内，仅供复测，正式局不填）。stride 为 1–10 的整数，纯 Bot 默认 4，混合默认 2。
## 决策限时与视野

```powershell
python arena/referee.py --mode auto --timeout-ms 100 --reaction-ms 200 --hold-ms 200 --vision split
```

命令行设置覆盖配置文件，所有 Bot 使用同一组时序参数。1 tick = 50 ms。

| 配置 | 默认值 | 含义 |
|---|---|---|
| timeout_ms | 250 | 实际耗时上限 1–60000 ms。各席并行，共用截止时间，包含传输、计算和读取，首个 turn 也受限 |
| reaction_ms | 200 | 视觉信息滞后 0–10000 ms 游戏时间，向上取整到 50 ms |
| hold_ms | 200 | 超时后继续移动的最长游戏时间，0–10000 ms，须为 50 的倍数。0 表示立即停 |
| stride | 纯 Bot 4，混合 2 | 每次决策间隔 1–10 tick。昼夜切换或结束会提前停止推进 |
| vision | split | split 使用实时自身状态和历史视觉。snapshot 延迟整个视野 |

**只允许当前帧提交。** 只对当前请求 id 返回动作，不接受 tick、delay_ms、未来操作列表等额外字段。整批结构非法时清空移动并记 invalid_turn。命令在当前真实状态下校验，按游戏正常规则推进下一 tick。攻击冷却最后 1 tick 的校验只允许下一次模拟步立刻执行，不能指定将来时间。空 actions 保留原输入至其自然过期（10 tick），要停下请主动发零向量。

超时只沿用最近一次成功提交的 move，包括方向、朝向和疾跑。以首次超时的游戏 tick 起算，连续超时不会续期。即便一次 stride 跨过截止点，裁判也在准确 tick 停止。没有可用移动输入、进程失效或超过保留时间时停止。不重复攻击、示好、投票或物品操作。已启动的睡眠、交互和被动击退照常结算。每席只有一个未答请求，迟到结果作废，恢复后继续收当前帧。会议清空超时保留状态。

### 受击与目击

每个 turn 顶层 decision_tick 是决策时间，vision_tick 是观测时间。split 下 view.tick、phase、remaining_ticks、自身状态、背包、交互、增益和命令回执使用当前时间。contacts、search_points、已发现的床和观察点、方向提示、监控信息使用历史视野。旧坐标和新坐标都使用世界坐标。snapshot 下 view.tick 等于 vision_tick。开局和散会后历史不足时使用当天第一帧，昼夜切换不清空历史。会议和终局直接使用当前已授权的视野。

假设延迟 200 ms，玩家在第 80 tick 被击中。若该 tick 有决策，玩家可以当场看到 HP 变化、击退后位置和 hit.damage。第 84 tick 才能看到第 80 tick 可见的挥击。若 stride 跨过这一时刻，则在下一个决策点看到。伤害只结算一次。

| split 模式事件 | 时钟 | 信息边界 |
|---|---|---|
| hit | 实时 | 本人受击，带伤害，不含攻击者席号 |
| attack 不带 contact_id | 实时 | 本人出手，不代表命中 |
| attack 带 contact_id | 视觉 | 目击某个接触对象出手，不代表该人击中了自己 |
| observed_attack | 视觉 | 看见挥击但接触已丢失或未建立，不附身份 |
| observed_hit | 视觉 | 目击别人受击，contact_id 指向受害者，丢失接触时省略 |
| dealt_hit | 视觉 | 自己打中目标的反馈 |
| view.hit_sources | 视觉 | 每项含 hit_id、tick、attacker_seat。命中时已认出且能看见攻击者才提供，关联原 hit.id，不追加伤害 |

视野外受击只得到自身反馈。击退导致失去接触不会抹去已目击的出手。死亡时攻击者详情也等待视觉时钟。snapshot 模式沿用原始历史 hit，已认出时直接含 attacker_seat。近期事件保留约 2 秒，按 id 集合去重，不能只用最大 id 过滤，因为较早的目击事件可能迟到。命令回执按 seq 去重。

### 种子与复测

首个 turn 的 seed 是该席独立的无符号 32 位种子，推荐初始化一次 random.Random 或 std::mt19937，再沿用该随机流。不要以墙钟、进程号或每帧时间重新播种。配置 seed 是地图、角色和物资的私有种子，bot_seed 是生成各席策略种子的独立主种子。省略时裁判分别随机生成，在日志 start 中记录。复测时同时固定二者及席位顺序，超时仍可能改变结果。没有自动身份轮换。

## C++17 选手模板

bot.cpp 含完整 while 循环和样例策略。station.hpp 是只读 JSON 工具，不需要额外库。支持 hold、avoid、驻守、避战。可直接替换决策函数或使用自己的 JSON 库。Windows 下任选一条编译命令，第二条要在 VS 开发者命令行中执行。

```powershell
g++ -O2 -std=c++17 arena/bot.cpp -o arena/bot.exe
cl /std:c++17 /utf-8 /EHsc /O2 arena/bot.cpp /Fo:arena/bot.obj /Fe:arena/bot.exe
```

```powershell
python arena/referee.py arena/cpp.json
python arena/bench.py arena/bot.exe
```

cpp.json 让一个 C++ 和两个 Python Bot 同场。Linux 也可沿用 bot.exe 文件名。bench.py 预热后测 1000 次相同普通帧的管道往返，含 JSON 解析、样例策略和输出，不含推进游戏的时间。

## 可选真人局及开发验证

裁判运行 python arena/referee.py arena/mixed.json。使用完整版中的新版游戏客户端，在加入房间地址框填 tcp://127.0.0.1（异机改成裁判局域网 IP），昵称 Player，端口 27180。仅客户端需要游戏环境。若通过源码启动客户端，设置 GODOT 指向 Godot 4.7.2 可执行文件，首次先导入美术资源。

```powershell
& $env:GODOT --headless --path game --import
& $env:GODOT --path game -- --net=arena --nick=Player --address=127.0.0.1 --port=27180
```

所有预留玩家到齐自动开始，混合局以 20 tick/s 为目标，慢 Bot 和裁判运算会影响实际速度。真人最多 11 席，断开后保留空席，不支持重连。原有 ENet 客户端在完整版中仍可通过 --engine godot 使用旧后端，连接时直接填 IP，不带 tcp://。旧版 APK 不支持新 TCP 入口。

完整版保留原始 GDScript。tools/build_arena.py 将当前规则所用的语法子集转成 arena/station.py，运行时仅使用 Python 和文本地图。更新游戏规则后需重新生成，并运行 python arena/compare.py 对照原引擎。仅支持随包提供的开放式地图。数值精度、监控美术旋转角可能不同，比赛统一指定一种后端。精简选手包不含原引擎、开发工具和客户端。

## 会议与 Bot 文件约定

| mode | 存活 Bot 收到的顺序 | 结算 |
|---|---|---|
| auto | vote | 纯 Bot 默认，无讨论、无 report、无人工等待，依旧按规则投票放逐 |
| timed | report → vote | 可发言、展示纸条，然后在共同限时内投票。混合局默认 |
| external | report | 冻结时钟，等待主持人在 day-N/result.json 导入全部活人票 |

限时投票收到即锁，0 为弃票，未答、无效或超时按弃票，收齐提前结束。唯一最高票者且得票严格多于弃票时才放逐。闭会档案写入 closed.json。外部模式提供 public.json 和 template.json。示例在另一个终端执行，使用实际存活席号。

```powershell
$d = 'out/table01/day-1'
python arena/channel.py $d say 1 "我今天在泵房遇到过谁？"
python arena/channel.py $d vote 1 2
python arena/channel.py $d vote 2 0
python arena/channel.py $d vote 3 2
python arena/channel.py $d submit
```

也可直接写 {"day":1,"votes":{"1":2,"2":0,"3":2}}。仅允许这两个字段。非法结果会保持等待，改正后重新读取。公聊每条最多 160 个可打印字符，纸条指认格式见行动表。

**Bot 自行与 LLM 交换文件。** 裁判不创建、读取、校验或转发 .in 和 .out。两个示例仅在 external 模式使用这些文件。第 1 席在第 1 天 report 时，先向自己的工作目录写 seat-1-day-1.out（UTF-8，最多 512 个字符），再返回管道响应。外部 AI 在导入投票前写好 seat-1-day-1.in（UTF-8 无 BOM，单行，最多 256 个字符）。Bot 在第 2 天第一次行动时自行读取；没有新指令时沿用策略。无需在 report 中等待 AI。cmd 的工作目录默认为配置文件所在目录，每席可另配 cwd 指向已存在的独立目录，命令中的相对路径也相对此目录。每局使用干净目录，防止读入旧局文件。程序可自行扩展指令语法。

## 回放数据

每局生成 replay.jsonl.gz。解压后每行是一个 JSON 对象。用 python arena/replay.py out/table01/replay.jsonl.gz 检查帧序、席位、物件和终局。无需重新运行参赛程序。播放器另行开发。

- start 记录格式版本、配置、双种子、席位、时序和后端。frame 从 tick 0 到 ended 连续逐 tick 写入，独立于决策频率。views 保存各席即时合法视野，地图仅在首帧出现。world 包含玩家真实状态、床、观察点、背包和交互内部状态、纸条档案。world.combat 每次挥击记录出手者、起点、方向、距离、目标和伤害，命中另有击退前位置，伤害 0 表示未生效。
- frame.slots 为物件增量。第 0 帧全量，后续以字符串索引替换对应槽位，空对象表示掉落物消失，按 slot_count 调整长度。其他帧字段直接覆盖。
- exchange 的 messages 是实际送往各 Bot 的请求，包括真实延时视角。另记公开协议回复、计时和超时席。input、step、human、timeout、discarded 记录提交、实际处理和异常。会议期间同一 tick 的更新按文件顺序和 wall_ms 排列，discussion、presentation、locked、closed 记录公开过程。只记录送入裁判的公开信息，不包含线下讨论或 Bot 自己的私有文件。
- match.jsonl 为简要日志，根目录 result.json 为赛后结果。回放与日志有未公开身份，比赛结束前仅供主持人使用。程序只在协议层限制视野，不隔离本机文件、网络或进程。请在可信环境内运行。

## 给参赛 AI 的任务

阅读规则和 bot.cpp 或 bot.py，编写一个常驻的单席程序。可自选语言，使用裁判提供的策略种子。自主维护接触、房间访问、证据和投票记忆。外部模式自行定义和说明次日指令语法。

### 标准输入输出

UTF-8 JSON Lines，每行一条，无 BOM。循环读到 EOF，每次回一行并 flush，原样返回整数 id。回复含换行最多 16384 字节，调试写 stderr。turn 按 timeout_ms，report 至少 1 秒，vote 按共同投票限时，end 1 秒。错 id、非法 JSON、超长行或退出会停用进程，角色原地保留。死亡后也要回应 turn。

| 请求 type | 回复示例 | 说明 |
|---|---|---|
| turn | {"id":1,"actions":[{"type":"move","move":[1,0],"sprint":false},{"type":"attack","look":[1,0]}]} | 最多一个移动和一个非移动动作，可回空数组 |
| report | {"id":2,"chat":"请 2 号报位置"} | chat 可选且公开，第二天起可附 item 和 claims |
| vote | {"id":3,"vote":0} | 投存活席号或弃票 |
| end | {"id":4} | 读取 view.result 后回执并退出 |

所有请求都有 view。首个 turn 另有 protocol=2、seed、rules、names、mode、stride、vision、hold_ms、timeout_ms。首帧缓存 view.map。动作序号、match_id 和会议窗口由裁判生成。view.receipts 有 ok、reason、seq，收到命令后仍受游戏执行时的状态限制。旧版 Bot 应去掉对 instruction、feedback 和 limit 的依赖。

### 视野字典

- tick、phase（day/night/meeting/ended）、day、day_limit、remaining_ticks。外部会议中以 mode 为准，时钟不递减。roster 在会议和结束时含 seat、name、alive。meeting.eligible 为生者，out 为新出局者，chat 为发言，summaries 为纸条展示与指认，votes 按字符串席号索引，-1 待投，confirmed 为锁票者。闭会首帧有 meeting_result，参会者另有 meeting_archive。
- self 含 seat、name、role（killer/safer）、position、facing、location、hp、alive、fatigue、sprinting、sleeping、can_sleep、goodwill_available、vision_range、vision_degrees、near_vision_range、attack_range、attack_degrees。attack_cooldown_ticks、sleep_progress 等按需出现。Safer 有 fear_segments 和 fear_band，Killer 夜间每 10 秒获得约 1 秒最近 Safer 的 direction_hint（顶层字段）。死亡后可出现 death、self.spectating。
- map.bounds、walls、windows、doors 和 areas[].rect 用 [x,y,宽,高]，位置和方向用 [x,y]，米制，右下为正。areas 有 id、name、indoor、ring。窗能观察但不能穿越，门洞开放。known_beds 和 known_overlooks 是已知点位。contacts 只有当前能看见的对象，id 是临时接触号，position、facing 可见，持续认出后才有 seat、name。Killer 可见对方 fear_band，低恐惧不证明阵营。events 为近期事件，按 id 去重。
- inventory 最多 5 件，各有 handle、kind，武器有 equipped，纸条有 location、clue_day。search_points 有 handle、position、kind、visible、available、opened、can_search；按情况附 items、can_take、can_stash、can_close、drop_kind。句柄只在该席本局有效。interaction 为空对象表示空闲，否则含 kind、progress 等。monitor_result 和 monitor_history 提供 seat、name、day、location。buffs 给出各增益剩余 tick。

### 行动表

每一项为 actions 中对象的 type。下表中的 item 和 target 使用整数句柄。向量分量范围 [-2,2]，移动模长限制为 1，方向归一化。连续移动应持续发送，停下要显式发 [0,0]，旧输入约 10 tick 失效。

| type | 字段和用途 |
|---|---|
| move | move 向量，选填 look、sprint。步速 3.3 m/s，疾跑加速 30% |
| attack、goodwill | 夜间攻击或每夜一次示好，可附 look。攻击扇形 100°，基础 1.2 m，Killer 多 0.3 m。冷却 12 tick，可提前 1 tick 预存。示好需可见目标，短时间内限制自身攻击 |
| sleep、wake | 室内按 can_sleep 入睡，准备 1 秒，近床恢复更快。wake 唤醒 |
| search、read_monitor | target 为点位 handle。对箱、抽屉、掉落用 search，对监控用 read_monitor。交互半径 1.25 m，保持静止，监控需 4 秒 |
| take_item、close_container | target 为容器，取物另传 item 为该容器 items 中的 handle |
| stash_item、stash_clue | target 为容器，item 为背包句柄。纸条可用 stash_clue |
| equip、use_item、drop_item | item 为背包句柄。装备武器、用药、丢弃 |
| begin_write、write_clue | 第 2 天起白天用 stationery，两次均传 item。等 interaction.kind 为 select_location 后发后者，附 location 为地图区域名，clue_day 为过去的正整数天数 |
| cancel_interaction | 中断交互 |

会议展示用 report 附加字段，如 {"item":17,"claims":[{"target":2,"claim":"visited"}]}。item 必须是自己的 clue，展示后消耗，每次会议最多一张。target 是其他存活席号，claim 选 visited 或 not_visited。裁判依次执行 present_clue、identify、confirm_identify。投票调用 vote 和 confirm_vote。无需在 turn 中发送会议动作。

### 胜负与状态

- 身份、出生位置由裁判随机分配。每轮白天、夜晚、会议，最多 Killer 初始人数加一天。全灭对方即胜，同时全灭为平局，最后一次会议仍有双方存活则 Safer 获救。出局者不能投票或交互。
- 初始 3 HP，普通伤害 1，heavy 伤害 2，handle_extension 使基础攻击距离达到 1.8 m。Killer 对 Safer 造成伤害后若剩 1 HP 直接击杀。夜间可误伤。视野白天基础 8 m、夜间 6 m，Safer 有 135° 主视野和近身圆，Killer 为圆形。白天立即识别，夜间连续观察约 5 秒认出身份编号，不公开阵营。
- Safer 距 Killer 10 m 内可涨恐惧，夜间睡眠也会涨，白天睡眠可避开增长。每段 10 点，40/70 为分档阈值，70 起禁睡、夜间惊醒并可能转向失控，100 出局。夜间 Safer 行动增加疲劳，疾跑额外每秒 3 点，60 后减速，100 禁跑，恢复至 90 解锁。
- sedative 降 30 恐惧或让 Killer 压制恐惧源 10 秒；stimulant 降 30 疲劳。adrenaline 和 night_vision 分别提供疾跑疲劳减免和夜视增益，持续 15 秒。监控记录可复查，同一监控首次选定的访问记录固定。纸条只给地点和天数，可以伪造。指认属于发言者的主张。
