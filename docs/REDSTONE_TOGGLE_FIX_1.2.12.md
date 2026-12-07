# 1.2.12 红石反复开关修复

日期：2026-10-24。主模式为网易 Mod Python，附带本地测试打包。

## 用户现象

红石控制开关门时，门会错误地一开一关多次，最后才停在正确状态。

## 根因

`apply_power` 把同一 tick 的三类输入直接做“或”：

1. 本 tick 的 `BlockStrengthChangedServerEvent` 值（真实边沿）；
2. 同一批 `pending_power` 里其它半块的队列值；
3. 对没有队列值的半块，直接调用 `RedStone.GetStrength`。

第 3 条不可靠：脚本刚写完门的状态，运行时对这个 `netease:redstone` consumer 的输入读数会在短时间内返回 0；而每次 `SetBlockStates`/`SetBlockNew` 又会通过方块组件的 `netease:neighborchanged_sendto_script` 触发邻块回调，`validate_neighbor` 把同一扇门以 `None` 强度重新排进 `pending_power`。于是形成：

```text
T    上沿 15            -> 开门（写入 POWERED/OPEN）
T+1  回声，实时读数 0    -> 判为断电 -> 关门
T+2  回声，实时读数 15   -> 再开门
T+3  回声，实时读数 15   -> 稳定
```

双开门有 4 个半块，相邻写入与回声更多，因此表现为“多次一开一关”。同一问题也会在断电方向出现，并可能让门停在错误的开关状态。

本地用“写入后 1 tick 内 `GetStrength` 返回 0”的运行时模型复现：`1.2.11` 的单门出现 开→关，并停在关闭（与信号相反）；`1.2.12` 只有一次写入、一次音效，之后 10 个 tick 保持不变。

## 修改

只改动服务端供电判定，不涉及放置、互动、拆除和资源：

- 新增 `power` 按坐标记录强度，只由 `BlockStrengthChangedServerEvent` 写入，作为边沿唯一权威。
- `input_power` 取值顺序改为：本次事件值 → 同批队列值 → 记录的边沿值 → 实时读取（仅当该半块从未上报过）。
- `apply_power` 先算出目标 `OPEN`/`POWERED`，与现状一致时既不写也不发声，回声不再产生新的连锁写入。
- 丢失下降沿的兜底：仅当整组没有任何记录值、自身写入静默 3 tick、且实时读取连续 3 次为 0 时才降级；降级前会重新排一次检查，不依赖新的外部事件。
- 若某次明确上沿与实时读数（0）矛盾，标记该门“读数不可信”，此后永不再用实时读数关门，避免在读数不可用的运行时误关门。
- 放置/替换/拆除门块时清除该位置记录；`on_tick` 每 60 tick 清理写入记录。
- 新增诊断日志 `[GlassDoors] redstone <旧> -> <新> at <pos> dim=<n>`，只在数值变化时输出，用于下一轮实机取证。
- 版本标记：客户端 `[GlassDoors] client loaded 1.2.12: gesture-authoritative interaction`，服务端 `[GlassDoors] loaded 1.2.12: redstone edge cache + builtin integer validation + repaired pairs`。

## 修改范围

相对归档 `1.2.11`，只有 4 个 pack 文件变化：双清单、`glassDoorsScripts/server.py`、`glassDoorsScripts/client.py`。服务端方法差异经逐字节比对为：新增 `live_read`、`input_power`、`quiet_writes`、`stale_drop`，修改 `__init__`、`Destroy`、`write`、`mark_placed`、`on_strength`、`apply_power`、`remove_pair`、`on_tick`，其余方法逐字节不变。

三个生成器同步版本 `1.2.12`。没有修改任何模型、纹理、碰撞/选取盒、物品、方块定义、配方或其它资源；560 方块、573 物品、606 配方、326 几何、37 分组、唯一“门++”、identifier、UUID、内容 `1.21.60`、基线 `1.21.120` 和内置 `int/long` 启动修复全部保留。

`studio.json`、`work.mcscfg` 未修改；本轮 MC Studio 已在 2026-10-24 11:43 自行重写这两个文件，因此 `runtime.json` 中旧记录的配置哈希不再匹配，属预期。

## 检查

- 249 项 unittest 通过；其中 9 项新增红石稳定性测试（瞬时 0 读数不翻转、下降沿只关一次、双门单次开合、单侧供电不丢失、快速脉冲不被吞、事件 0 优先于陈旧读数、丢失下降沿的有限修复、读数不可用时永不误关、无电手动开启在连续回声下保持）。
- 5 项新增 1.2.12 发布审计：文件集合一致、清单只升版本、客户端只改标记、服务端只改枚举方法、逐字节核对未列出的方法。
- 1700 个 JSON、326 个几何跨度、8 个 Python 2 兼容脚本校验通过；运行时兼容性预检通过。
- `1.2.11` → `1.2.12` 导入包逐文件比对：2244 个文件，仅上述 4 个变化；CRC、根层级、许可审计通过。
- 未启动网易游戏。模拟测试不能证明目标运行时的红石事件时序，实机结果待下一轮日志确认。

## 实机复测

停用旧包，彻底关闭并重启客户端与世界，只启用 `1.2.12` BP/RP，确认两侧日志：

```text
[GlassDoors] loaded 1.2.12: redstone edge cache + builtin integer validation + repaired pairs
[GlassDoors] client loaded 1.2.12: gesture-authoritative interaction
```

1. 拉杆、按钮、压力板、红石线各给单门供电与断电 5 次：门每次只动一次，音效一次。
2. 同款双开门重复上述：两扇同时开合，只动一次；只给一扇供电时另一扇也联动。
3. 拆掉电源方块（不经过拉杆）：门应在数 tick 内关闭，过程中不反复。
4. 1 tick 脉冲（观察者）：门开、关各一次，不被吞掉。
5. 手动开关无电木门若干次：不受影响；铁门仍需红石。
6. 观察日志中的 `[GlassDoors] redstone` 行：正常一次开关应成对出现 `0 -> 15` 与 `15 -> 0`。若仍出现多次开关，请把该段日志连同门的位置一并提供，用于确认运行时的真实事件序列。

More Trapdoor 保留所有权利，交付仅供本地测试，不构成公开再分发或网易审核授权。
