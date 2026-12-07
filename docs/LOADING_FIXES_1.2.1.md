# 1.2.1 启动日志修复记录

## 实机证据

用户提供的日志始于 **2026-10-11 12:11:54**。文件 SHA-256：
`d83f5611fc1b66658a55e3073908a61f811607bc5e68116a2b927bbae8100ee3`。

日志出现 `[GlassDoors] loaded 1.2.0: Glass Doors + 246 Macaw doors + 300 More Trapdoors`，无 Python traceback。它证明脚本加载，但不能证明资源或交互正常。

| 明确的附加包错误 | 数量 | 根因与修改 |
| --- | --- | --- |
| `has an invalid unlock ingredient` | 606 | `unlock` 错写为上下文数组；改为 `{"context":"AlwaysUnlocked"}` 对象 |
| `geometry.glassdoors.door_item ... outside the error bounds` | 1 | 门物品 y=0..32 越界；整模型下移 8 单位，y=-8..24 |
| `geometry.macaw.aaf2fe92cee6e8dedd4c ... not included within the unit cube` | 1 | Java air 转为空 cube 列表，引擎拒绝加载；改为有界实体骨骼并显式隐藏 |
| `cannot find geometry.macaw.aaf2fe92cee6e8dedd4c geometry JSON` | 96 | 上述空几何被拒绝后的连带报错；修复所有 48 个方块状态引用 |

606 条 `Recipe ingredient is invalid` 与解锁报错一一对应，不据此更换有效配方材料。`get_world_record: None`、`global_chat_mgr`、error dump 和断开日志连接属于编辑器日志，尚无证据说明由本附加包造成。

## 目标运行时依据

当前网易 `3.9.0.401155` 原版内容清单报告 `1.21.120`。包最低版本和方块格式继续保持 `1.21.60`。

安装目录 `data/behavior_packs/vanilla/recipes/crafting_table.json` 与 `crafting_table_default.json` 都使用 `format_version: "1.20.10"` 及 `unlock: {"context":"AlwaysUnlocked"}`。解锁修正沿用这份本机原版结构，不提高格式版本、不改变材料、产量或立即解锁意图。

引擎日志给出的坐标边界为每轴 -0.875..1.875。换算模型空间后 x/z 为 -22..22，y 为 -14..30；完整门物品下移后仍高 32，且在这些边界内。上下半的 UV、外侧封口和世界放置模型不变。

收起面板使用 `geometry.macaw.95857e1b8e666f356134`，唯一骨骼 `retracted_panel` 内含 1×1×1 cube，位于模型空间 `[0,8,0]`，几何合法且与单位方块相交。所有引用使用 `minecraft:geometry` 对象，将该骨骼显隐设为 `false`。隐藏来自方块组件，不依赖透明贴图或零尺寸；开启时仍无碰撞，选取盒仍取对应关闭模型。六类模块门、四朝向、底部/中部共 48 个状态修改，顶部保留上游开启模型。

## 验证

- 128 项自动测试通过，含对原错误数据的拒绝测试；旧包保留检查只放行三个明确修改。
- 1700 JSON、560 方块、573 物品、606 配方、326 几何及 8 个 Python 2 兼容脚本闭合；最大 6 状态位。
- 341 个原版配方材料/附加值与 299 条纹理路径核对通过；运行时版本预检通过。
- 56 次 Macaw、564 次 More Trapdoor 离线渲染重新通过。
- 14 个完整玻璃门物品视图非空且无边缘裁切；48 个收起状态绘制零像素，48 个关闭状态对照非空。见 `loading-fixes-preview.png` 和 `loading-fixes-preview-validation.json`。
- 与 1.2.0 包比对，617 个 pack 文件变化：606 配方、6 个模块门定义、2 几何、2 清单及 1 脚本版本标记。其余文件内容未改，旧包没有覆盖或删除。

以上为文件、模拟 SDK 和离线渲染验证，**尚无 1.2.1 实机日志，不能宣称游戏报错已经消除**。

## 重测

停用旧版，导入 `MenPro_NetEase_1.2.1_LocalTest.mcaddon` 并重启测试世界，确认加载标记为 `1.2.1`。检查启动日志不再出现以上三类根因错误，再测试工作台配方、玻璃门物品/手持/掉落、车库及栅门开关、收起面板无小方块残留、关闭位置仍可选取，以及原对开/红石/含水行为。

含 More Trapdoor 的包仍仅用于本地测试。`All Rights Reserved` 许可保留，公开发布或上传网易审核需要原作者授权。

## 2026-10-11 后续勘误

13:18:41 开始的新日志确认 `1.2.4` 加载，13:18:51 报告共享玻璃门物品模型 `Total length of parts ... on axis y is greater than 1 + 14/16ths`。本记录的下移修复只解决坐标范围，32 单位总高仍超过引擎明确要求的 30；此前校验器也漏检了整体跨度，离线可渲染不能证明引擎接受。`1.2.5` 将物品几何绕 y=8 等比缩小到 15/16，总高 30、y=-7..23，世界模型和 UV 不变，新增整体跨度检查及旧模型拒绝测试。详见 `ITEM_GEOMETRY_FIX_1.2.5.md`；以上历史验证记录不是新版实机通过的声明。
