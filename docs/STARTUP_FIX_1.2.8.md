# 1.2.8 服务端导入失败与无法放置修复

日期：2026-10-11。主模式为运行时排错，涉及 Mod Python 和本地测试打包。

## 日志证据

用户反馈“门不能放置了”。附件日志始于 2026-10-11 21:40:39：

```text
LoadWindowsAddonPy: glassDoorsScripts.modMain
Traceback (most recent call last):
  File "mod/common/utils/moduleUtil.py", line 20, in GetModuleByName
  File "redirect.py", line 110, in load_module
  File "glassDoorsScripts.server", line 3, in <module>
ImportError: No module named numbers
...
[GlassDoors] client loaded 1.2.7: gesture-authoritative interaction
```

日志 SHA-256：`3a8c25850139dea90e0a4e9041bc837ae050e2a8ef5c039a877ced48f7b4b625`。

本版服务端新增 `from numbers import Integral`，但用户目标引擎不提供该模块，整个系统在注册监听之前失败。客户端仍取消原生放置并发送 `DoorAction`，没有服务端接收者，造成所有门无法通过这条路径放置。明确故障是脚本启动失败，不是支持面、纹理或对开状态。原有 207 项本机测试使用完整 Python 标准库，没有覆盖该运行时差异。

## 修改范围

- 删除 `numbers` 依赖，使用内置类型元组：Python 2 为 `(int, long)`，Python 3 离线测试为 `(int,)`。
- 序号仍必须为正整数，显式排除 `bool`；拒绝浮点、字符串、非正数和已执行序号。发送者、距离、方块、持物校验均未改变。
- 对开配对、旧门状态修复、单次手势、红石、事务回滚、整组拆除及掉落代码不变，没有恢复第二套操作入口。
- 双包版本及三份生成器统一为 `1.2.8`，客户端和服务端启动标记均更新；UUID、命名空间、内容声明 `1.21.60`、运行时基线 `1.21.120` 不变。
- 与归档 `1.2.7` 对比，仅双清单及 `server.py` / `client.py` 改变。全部 560 方块、573 物品、606 配方、326 几何、纹理、音效和“门++”标签逐文件保留。
- 未修改 `studio.json` / `work.mcscfg`，保留用户本次运行后的配置。不修改游戏运行时挂载目录。

## 验证

- 214 项自动测试通过；原先 207 项行为、资源及历史发布审计保留。
- 新增 4 项受限导入测试和 3 项严格发布审计。测试对脚本直接执行受限导入，允许已有 `math` / `time` / 网易 SDK 和本地相对导入，拒绝其它外部模块。
- 先从保留的 `1.2.7` 包加载旧脚本，确认它精确抛出 `No module named numbers`；再加载当前脚本，验证系统监听注册和全部 560 门型的客户端到服务端放置、重复回调不重复扣除或开关。
- 覆盖内置 `int`、模拟 Python 2 `long` 分支、大整数、非法序号和延迟重放。`long` 分支为 Python 3 模拟，不声称已经运行实际 Python 2 或网易 SDK。
- 1700 个 JSON 资源闭合检查、8 个脚本的 Python 2 语法检查、运行时兼容性预检及 341 个配方材料 / 299 条原版纹理依赖检查通过。语法兼容并不保证目标标准库完整。

## 实机复测

本轮没有启动目标游戏；离线受限环境仍不是网易引擎。停用旧包并重启后应同时看到：

```text
[GlassDoors] loaded 1.2.8: builtin integer validation + repaired pairs + immediate group removal
[GlassDoors] client loaded 1.2.8: gesture-authoritative interaction
```

1. 确认不再出现 `No module named numbers`，不能仅凭客户端版本标记判断服务端启动成功。
2. 创造和生存分别放置普通玻璃门、Macaw 双格门、活板门和车库门；生存一次放置扣一件，创造不扣。
3. 放置两扇同款门，检查对开方向及同步开关；点击任意上下半门，下一次独立点击能关闭，长按不反复切换。
4. 生存破坏普通单门一次清除上下半门；破坏对开组一次清除四半门，按规则只掉一堆两件。创造不掉落。

交付：`MenPro_NetEase_1.2.8_LocalTest.mcaddon` 和 `MenPro_NetEase_1.2.8_LocalTest_Source.zip`。旧包保留。More Trapdoor 的 All Rights Reserved 许可未改变，只供本地测试，不作为公开发布授权。
