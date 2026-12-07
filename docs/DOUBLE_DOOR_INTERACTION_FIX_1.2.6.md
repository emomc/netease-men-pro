# 1.2.6 对开方向及放置/开关交互修复

## 用户证据与边界

2026-10-11 用户反馈：

1. “对开没有对着是反了的”。
2. 放置及开关时会多余地一开一关、动一下。

截图路径：
`C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-363b3fa9-02a8-4f53-b001-fba95ef4f17f.png`

截图中两扇门的铰链集中在中缝、把手位于两侧，证明关闭贴图方向不符合对开门；截图不含加载版本标记。重复运动没有新日志或视频，因此交互修复针对代码中已确认的重复回调路径和客户端/服务端竞争，不将模拟测试认定为实机原因已完全排除。

## 对开 UV

原有配对状态、外侧开启位置和碰撞盒无需改动。玻璃门源贴图的铰链位于低 U，把手位于高 U，而 Bedrock 的 north 面 U 从原始 cube 的低 X 开始。

关闭模型使用与真实门轴对应的镜像关系。开启模型把同一张正面/背面 UV 映射到刚性四分之一转动后的面，铰链仍在外侧原门轴位置，把手位于门板自由端。

相对 `1.2.5`：

- 16 个关闭世界模型修改 north/south 的水平 UV。
- 8 个 hinge=0 的开启世界模型修改 east/west 的水平 UV。
- 共 24 个世界模型的两个竖向面变化。
- cube origin/size、骨骼、上/下外侧封口、内部接缝去重、物品模型及全部活板门模型保持原样。
- Macaw 模型、PNG、碰撞/选取盒及 identifier 均不修改。

新增预览器使用 Blockbench `v4.12.3` 的 Bedrock 导入坐标约定：导入 cube 时先镜像 X，再沿面分配 UV，并处理 up/down 的 UV 起点。直接使用原来的 Java 面顶点约定会让对照图的水平贴图方向反转，因此本次工具单独纠正，不改写历史预览记录。

参考实现：

- `https://raw.githubusercontent.com/JannisX11/blockbench/v4.12.3/js/io/formats/bedrock.js`，`parseCube` 的 origin/from X 转换、面 UV 导入。
- `https://raw.githubusercontent.com/JannisX11/blockbench/v4.12.3/js/outliner/cube.js`，`CubeFace.getVertexIndices` 和 `UVToLocal`。

## 唯一服务端交互

客户端新增监听 `ClientBlockUseEvent` 与 `ClientItemUseOnEvent`：

- 自定义门使用时设置 `cancel=True`；自定义门物品使用时设置 `ret=True`。
- 同一操作通过 `NotifyToServer("DoorAction", ...)` 转发，由原服务端开关/放置函数负责最终状态。
- 玻璃板改造原版门也走服务端，不额外触发原版开关。
- 原版普通交互不拦截；潜行持物放置、同款车库搭建保留 item 事件处理，因为 block 事件不提供 face。
- 服务端仍保留原引擎事件路径，和转发事件共用去重。

服务端只接受引擎附带的 `__id__` 与 `playerId` 一致、在线、8 格范围内的请求；使用服务端维度和持物，检查整数坐标、action、face、局部点击坐标以及方块/持物名称快照。放置前点击水或空气的旧请求不能在稍后被重新解释为对新门的开关。

放置成功调用 `mark_placed`，给放置者与完整门组登记 6 tick 保护；同一次操作持续回调会延长保护。该保护防止上下半门、已存在的另一侧门扇或车库面板被误开关，不阻断红石或其他玩家。已有的开关去重、单次音效、库存扣除及失败回滚保留。实际网络、触屏/键鼠事件顺序仍需实测。

官方接口核验：

- 网易 ModAPI `事件/方块.html`：ClientBlockUseEvent 包含 playerId、blockName、xyz、clickXYZ、cancel，但没有 face；cancel 阻止对应服务端网络事件。
- `事件/物品.html`：ClientItemUseOnEvent 包含 face、blockName、clickXYZ、itemDict；ret=True 阻止 ServerItemUseOnEvent。
- `接口/通用/事件.html`：NotifyToServer 发送客户端自定义事件，监听端自动收到真实发送者 `__id__`。
- `接口/世界/实体管理.html`：GetPlayerList 无参数，返回所有维度在线玩家。
- `接口/玩家/背包.html`、`行为.html` 及实体坐标/维度接口：客户端持物/潜行查询及服务端位置、维度查询。

## 严格改动范围

交付 pack 相对归档 `1.2.5` 只允许以下 6 个文件改变：

1. `behavior_pack/manifest.json`
2. `resource_pack/manifest.json`
3. `behavior_pack/glassDoorsScripts/server.py`
4. `behavior_pack/glassDoorsScripts/client.py`
5. `behavior_pack/glassDoorsScripts/garage.py`
6. `resource_pack/models/blocks/glass_doors.geo.json`

清单仅改版本；服务端旧逻辑除已枚举的监听、放置保护和防抖插入外逐 AST 比较；车库仅增加放置保护；旧音效处理不变；几何变化逐字段枚举。所有其余 pack 文件逐字节相同。历史 release 测试固定使用归档 1.2.5，当前 1.2.6 另有严格保护测试。

保留 560 种门类方块、573 个可获取物品、606 个配方、唯一创造标签“门++”、37 组及 247 个隐藏世界方块。保留之前的 30 单位物品总高、接缝、底面、含水、红石、活板门碰撞和特殊门选取修复。

本轮起始配置 SHA-256，与完成时一致，未回退用户的配置：

- `studio.json`: `a2ee541e251ffa73cb6d3c24b89bed8d4ed0e2204073562b3cc1f72a9b0626a0`
- `work.mcscfg`: `f1a53b18922b8f4ee85cc919a97edc780a56bdabf61318447d4570169999e8d2`

## 已执行检查

- 181 项 unittest 通过，含全部 560 型的客户端放置及空手/普通持物开关，共 1120 组转发放置与开关回合。
- 新增重复回调、原生/转发事件乱序、无 face 方块事件、过时点击、发送者冒用、维度与距离、监听释放、红石及其他玩家不被保护误阻断测试。
- 四朝向、上下半门、开关及正反面共 64 次铰链/把手面位置检查。
- 两个版本、7 材质、4 朝向、开关和正反面共 224 个离线视图非空、未裁切；对照图和 JSON 见同目录 `double-doors-preview-1.2.6.png` 与 `double-doors-preview-validation-1.2.6.json`。
- 1700 个 JSON、560 方块、573 物品、606 配方、326 几何及 8 个 Python 2 兼容脚本检查通过。
- 341 个原版配方材料/附加值、299 条原版纹理路径核验通过；运行时 `1.21.120` 兼容预检通过。

离线预览不是游戏截图，SDK 模拟不是网易客户端实测。

## 实机复测

1. 停用旧包并重启测试客户端/世界，确认 `[GlassDoors] loaded 1.2.6`，排除双版本覆盖和资源缓存。
2. 七种玻璃门分别检查四朝向、两种放置先后顺序，关闭时正反面把手应在中缝，门轴在外。
3. 点击任一扇的上/下半门，应同步开或关一次，仅播放一次声音；开启时仍沿外侧门轴，中央通道畅通。
4. 放置单门、第二扇配对门、活板门及车库面板后持续按住，再松开后点击：不应放置完立刻多开关一次，下一次独立点击应正常响应。
5. 分别测试空手、持门物品、普通方块、潜行侧面放置和玻璃板改造；生存仅扣一件，创造不扣除。
6. 测试红石上升/下降沿、含水活板门、两名玩家交互，以及触屏/键鼠和联机环境。

`dist/MenPro_NetEase_1.2.6_LocalTest.mcaddon` 仅供本地测试；More Trapdoor 保留所有权利，未取得公开再分发或网易公开审核授权。旧包保留用于回归比较，不应同时启用。
