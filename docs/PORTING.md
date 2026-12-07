# 移植对应与验收

当前合并版本为 `1.2.11`，所有可获取内容统一归入“门++”创造标签页，37 个分组保留。本表保留原 Glass Doors 的对应关系；246 种 Macaw 门及其差异见 `MACAWS_PORTING.md`，300 种新增活板门和许可限制见 `MORE_TRAPDOOR_PORTING.md`。历史日志及各次修复记录见 README；双门单扇拆除见 `INDIVIDUAL_DOOR_REMOVAL_1.2.11.md`。本轮资源和模拟测试通过，新版实机待验。

## 功能对应

| 上游功能 | 网易实现 | 主要文件 | 验证状态 |
| --- | --- | --- | --- |
| 7 种玻璃门 | 7 个独立物品 + 7 个隐藏双格方块 | `netease_items_beh/`、`blocks/*_glassdoor_block.json` | 静态检查及模拟 SDK 测试通过，实机待验 |
| 7 种玻璃活板门 | 7 个可获取方块物品及 3D 物品几何 | `blocks/*_glasstrapdoor.json`、`minecraft:item_visual` | 静态检查及模拟 SDK 测试通过，实机待验 |
| 原版双格放置 | 服务端检查上下空间及支撑，事务写入两半 | `glassDoorsScripts/server.py` | 重复事件、阻塞及回滚测试通过 |
| 左右门轴和 4 个朝向 | 独立 `facing/hinge/open/upper` 状态，32 个门几何 | `glassDoorsScripts/common.py`、`models/blocks/glass_doors.geo.json` | 全状态引用及碰撞检查通过，视觉实机待验 |
| 双开门优化（移植扩展） | 同材质同朝向的相邻完整门自动外侧门轴，点击及红石联动，不向第三扇门传播 | `glassDoorsScripts/server.py` | 放置顺序、四朝向、四半门、去重、红石切换、回滚及重载配对测试通过，实机待验 |
| 活板门上下安装及开启 | `facing/half/open` 状态，16 个活板门几何 | 同上 | 状态映射测试通过，视觉实机待验 |
| 木门交互、铁门红石 | 方块使用事件、网易红石 consumer 组件和强度事件 | `glassDoorsScripts/server.py` | 交互、上下任一侧供电、断电测试通过 |
| 拆除与掉落 | 空 loot table，服务端合并两半移除，受游戏规则和工具检查约束 | `loot_tables/empty.json`、`glassDoorsScripts/server.py` | 两半拆除、创造无掉落、铁门工具测试通过 |
| 玻璃板原地改造 | 注册原版方块使用白名单，兼容新 cardinal 和旧 direction | `glassDoorsScripts/server.py` | 开关、门轴、上下半及材料消耗测试通过 |
| 制作与还原 | 28 个工作台无序配方，显式 AlwaysUnlocked | `recipes/` | 配方 JSON 和 identifier 检查通过，游戏配方书待验 |
| 原始像素美术 | 上下门贴图拼合 32×32 atlas；活板门原始面贴图 | `textures/blocks/glass_doors/` | PNG、尺寸、透明像素及预览检查通过 |
| 声音 | 客户端播放对应原版 wooden/iron door/trapdoor 声音 | `glassDoorsScripts/client.py` | 官方 API 核对完成，游戏内待验 |

## 明确差异

1. Java `DoorBlock/TrapdoorBlock` 继承逻辑改写为网易方块状态与 Mod Python，不声称原生逻辑完全等价。
2. 玻璃活板门的窄边由原模组门框像素派生，不是上游引用的原版活板门窄边纹理。
3. 普通门保持原模组的平面物品图标；活板门使用薄板 3D 方块物品几何。隐藏玻璃门世界方块引用的共享物品几何在 `1.2.5` 等比缩小到 15/16，总高 30；世界两格高度和完整 UV 不变。
4. 村民主动开门、僵尸破门、寻路选择及活塞复杂场景不属于此次脚本等价实现范围。设置了 `break_on_push`，其实际掉落与双格清理仍需实测。
5. 非玩家移除（爆炸、命令替换等）由方块移除事件统一合并掉落，受 `tile_drops` 控制；它不完整模拟 Java 的爆炸掉落概率或命令是否要求掉落的细分语义。
6. 活板门通过 `netease:water_source` 和 `GetLiquidBlock/SetLiquidBlock` 保存所含水。`1.2.3` 删除重复的 `netease:water_destory`，其余水处理逻辑不变。含水视觉、破坏后的水保留及区块重载必须实机确认。
7. 承载门的支撑判定使用原版方块 `solid` 属性；边界支撑类型如部分半砖、楼梯和栅栏不保证与 Java 的顶面支撑判定完全一致。
8. 放置是服务端权威脚本实现；多设备的客户端预测、联机同步及与区域保护模组的交互未实机验证。
9. 双开门是此次移植的交互扩展，只配对同方块 identifier、同高度的两扇完整双格门，不向第三扇传播。`1.2.7` 起交互前可修复无歧义的旧反向门轴、相反朝向及上下状态；`1.2.11` 拆除不执行邻门修复，仅清当前扇。Glass Doors 与 Macaw 不混配，不同款式、材质、非兼容朝向、活板门和未改造原版门不联动。车库门和升降栅门使用独立面板组。

## 实机验收清单

| 场景 | 预期结果 |
| --- | --- |
| 启动工程 | 两侧日志均出现 `1.2.11` 标记，服务端为 `[GlassDoors] loaded 1.2.11: builtin integer validation + repaired pairs + individual leaf removal`；无水组件断言、schema、配方解锁、模型尺寸或 ImportError |
| 创造栏 | 唯一“门++”标签显示全部 573 个可获取内容，原 7 门和 7 活板门仍按原分组显示；247 个隐藏世界方块不显示 |
| 14 种物品 | 图标/薄板模型正确，手持和掉落正常，无黑块或紫黑纹理 |
| 4 个朝向、2 个门轴 | 门板模型、把手、碰撞及选取盒始终一致，开启后可正常通行 |
| 上下半门接缝 | 开启/关闭、左右门轴和 4 个朝向下，靠近并移动视角时接缝无闪烁；外侧顶部和底部仍封闭 |
| 玻璃窗底部黑条 | 门正反两侧斜向俯视/仰视，窗内不出现封口背面造成的黑条；7 种门与活板门仍透明，外侧封口保留 |
| 双门并排 | 7 种门、4 个朝向，左右两种放置顺序和不同点击位置均能配对；门轴在外侧，开启后中间可通行 |
| 点击门上半及下半 | 单门两半同步；双门任意四个半门点击均联动，连续按住或两类使用事件不反复开关，单次仅一声 |
| 双门边界 | 不同材质、朝向或高度不联动；第三扇不会抢走已配对门；相邻活板门仍分别开关 |
| 生存/创造放置 | 生存仅扣 1 件物品，创造不扣；上方被阻挡时不放置、不扣物品 |
| 玻璃板改造 | 7 种原版门与活板门均可改造；只扣 1 玻璃板且不产生原版门掉落 |
| 红石 | 拉杆、按钮、压力板、红石粉及实体红石方块可供电；上半、下半任一侧均有效 |
| 断电 | 移除电源、按钮复位和破坏红石线后两半门都关闭，无无源持续开启 |
| 双门供电 | 任意四个半门均可供电；任一输入仍有电时整对保持带电，多电源同 tick 切换无短暂关门，最后断电后整对关闭 |
| 铁门及铁活板门 | 不可手动开关；镐破坏有掉落，空手或非镐破坏无掉落 |
| 拆除门任一半 | 另一半同步消失，生存最多掉落 1 门，创造不掉落 |
| 拆除双门一扇 | 只移除该扇两半并按规则掉落 1 门；另一扇保留，若失去唯一电源则关闭 |
| 拆除支撑、活塞、爆炸 | 无悬空残留上半，无重复掉落；与上述差异描述一致 |
| 活板门安装 | 上下位置和 4 个侧面安装正确，开关不会跳转方向 |
| 活板门含水 | 放置/改造/开启后水不丢失；破坏与重新加载后仍符合验收预期 |
| 合成与还原 | 28 个配方可用，原版门 + 玻璃板产出 1 件；还原不退玻璃板 |
| 存档和联机 | 保存退出后上下状态一致且双门仍能配对；第二个客户端能看到联动开关与掉落 |

未完成该表的目标运行时实测前，应视为待验移植版本，不是已验收发布版本。

## 官方参考

- [网易方块事件](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/事件/方块.html)
- [网易物品事件](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/事件/物品.html)
- [方块管理](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/接口/世界/方块管理.html)
- [方块状态与附加值](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/接口/方块/方块状态与附加值.html)
- [红石](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/接口/方块/红石.html)
- [玩家背包](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/接口/玩家/背包.html)
- [音效](https://mc.163.com/dev/mcmanual/mc-dev/mcdocs/1-ModAPI/接口/音效.html)
- [Bedrock 方块材质](https://learn.microsoft.com/en-us/minecraft/creator/reference/content/blockreference/examples/blockcomponents/minecraftblock_material_instances?view=minecraft-bedrock-stable)：`alpha_test` 绘制背面；`alpha_test_single_sided` 启用背面剔除。目标测试端的 `vanilla/materials/terrain.material` 也包含 `terrain_alpha_single_side`，而 `terrain_alpha` 显式启用 `DisableCulling`。

联网文档可能继续更新；实际运行侧和版本以本机选定测试端为准。
