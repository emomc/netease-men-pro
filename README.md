# 门pro：Glass Doors、Macaw's Doors 与 More Trapdoor 网易移植

将 [kyrptonaught/Glass-Doors](https://github.com/kyrptonaught/Glass-Doors)、[sketchmacaw/MacawsDoors](https://github.com/sketchmacaw/MacawsDoors) 与用户提供的 More Trapdoor `1.4.0 / NeoForge 26.1.2` 合并移植为网易基岩版附加包。当前版本为 `1.2.12`，命名空间仍为 `emoemcmenpro`，原有玻璃门标识符和双包 UUID 保留。

这是依赖网易 Mod Python 的工程，不是可在国际版直接运行的 Java/Forge 模组或纯数据基岩版包。用户提供的 2026-10-11 12:11:54 启动日志确认 `1.2.0` 脚本加载，但同时出现配方和模型错误；`1.2.1` 针对这些错误修正，`1.2.2` 修正随后反馈的活板门开启后点不回去问题，`1.2.3` 去掉 `WaterDestroyComponent` 断言截图所指向的重复水组件配置，`1.2.4` 合并创造标签。2026-10-11 13:18:41 新日志确认 `1.2.4` 加载，但仍报告玻璃门物品几何总高度超限；`1.2.5` 补正该尺寸。随后用户反馈对开门把手朝外、放置及开关多动一下，`1.2.6` 修正世界 UV，但未完整解决配对和重复回调。用户再次反馈一开一关及分次拆除，`1.2.7` 修正门轴判定、手势去重、旧状态修复和整组拆除。最新 21:40:39 日志证明 `1.2.7` 服务端因缺少 `numbers` 模块导入失败，只有客户端加载，造成门无法放置；`1.2.8` 删除这个新增依赖。`1.2.9` 依据 Blockbench 编辑器内部导入坐标修改世界模型，用户随后仍反馈“两边向中间开”。`1.2.10` 更正这一坐标推断，反转开启门板位置，保留关闭 UV。历史两张截图本轮已查看，显示关闭时把手朝外、开启门板集中中间，但没有包版本标记，不能认定为 `1.2.9` 实测。`1.2.11` 按用户要求把整组拆除改为单扇拆除。用户随后反馈红石开关时门会一开一关多次，`1.2.12` 把供电判定改为边沿缓存并消除自身写入回声的反复写入。当前修复仍待新一轮游戏验收，自动测试和离线模型预览不能代替实机验证。

**许可限制：More Trapdoor 声明保留所有权利，不是 MIT。当前 1.2.12 仅作用户提供文件的本地测试移植，不表示获得公开发布、商业使用或上传网易审核的授权。公开再分发前需要原作者许可；打包器默认阻止生成公开版，只允许显式 `--local-test`。旧包仍保留。**

## 1.2.12 红石反复开关修复

- 用户反馈：红石控制开关门时，门会错误地一开一关多次才停留。根因是 `apply_power` 把事件值与实时 `GetStrength` 混做“或”，而脚本刚写过门状态时该 consumer 的读数会短暂返回 0；每次写入又通过 `netease:neighborchanged_sendto_script` 触发邻块回调，把同一扇门重新排入供电队列，形成 开→关→开 的连锁。
- 供电判定改为“边沿唯一权威”：强度事件写入按坐标的缓存，实时读取只在某半块从未上报时使用；目标状态与现状一致时不写、不发声；丢失下降沿只在整组无记录、静默 3 tick 且连续 3 次读到 0 时降级；明确上沿与 0 读数矛盾时把该门标记为读数不可信，此后不用读数关门。
- 新增 `[GlassDoors] redstone <旧> -> <新> at <pos> dim=<n>` 诊断日志，便于下一轮用真实日志核对事件序列。
- 相对 `1.2.11` 仅双清单、服务端脚本和客户端启动标记共 4 个 pack 文件变化，全部模型、纹理、方块定义、配方及其它资源逐字节不变。
- 249 项自动测试通过，新增 9 项红石稳定性测试与 5 项 1.2.12 发布审计；网易资源、兼容性及本地包审计通过；未启动游戏。复测步骤见 `docs/REDSTONE_TOGGLE_FIX_1.2.12.md`。

## 1.2.11 双门单扇拆除

- 按用户最新要求，双门一次只拆被点击的一扇，清除它的上下两半；旁边的另一扇保留，不再按整组清除。此规则替代早期版本的“四半门一起拆、掉一堆两件”。
- 生存按原工具、材质和 `tile_drops` 规则每扇掉落 1 件；创造不掉落。上半、下半、左右两种拆除顺序均适用；同一 tick 连续拆两扇也分别掉落。
- 双门手动开关、红石联动、失败回滚、外部移除重试和重复掉落防护保留。拆除后幸存门重新检查供电：有自己的电源则保持开启，失去唯一电源则关闭；无电手动开启的幸存门保留原开关状态。
- 235 项自动测试通过，覆盖全部 247 种双格门的四朝向、左右放置及单扇拆除。相对 `1.2.10` 仅双清单、服务端脚本及客户端启动标记共 4 个 pack 文件变化，全部模型、纹理、方块定义及其它资源逐字节不变。
- 网易资源、兼容性及本地包审计通过；未启动游戏。复测步骤见 `docs/INDIVIDUAL_DOOR_REMOVAL_1.2.11.md`。

## 1.2.10 中间向两边开启修复

- 开启门板的 JSON X 改为 hinge=1 时 `-8`、hinge=0 时 `5`，世界骨骼 Y 恢复为 `-90 × facing`。关闭时把手在中间的 UV 不变；离线方块坐标下，两扇开启门板分别靠左右外沿。
- `1.2.9` 的编辑器 X 反射/Y 取反不是独立的网易方块渲染证据。本版按与工程其它方块一致的 JSON 模型坐标验证，不能据此声称已确认目标引擎坐标约定。
- 与 `1.2.9` 严格比较仅 5 个 pack 文件改变：双清单、双脚本启动标记及共享玻璃几何。方块定义、碰撞/选取盒、全部 UV、物品模型、活板门、Macaw 模型及运行时行为逻辑不变。
- 226 项自动测试通过，224 个离线视图非空未裁切、64 次门轴/把手 UV 检查通过。另检查全部 194 种 Macaw 旋转门的 3104 个开启姿态；它们在本版采用的方块坐标下已位于外沿，未修改资源。离线预览已人工查看，本版未启动游戏，详情见 `docs/DOUBLE_DOOR_OUTWARD_FIX_1.2.10.md`。

## 1.2.9 历史世界模型修复

本节保留当时记录；其编辑器坐标推断已由 `1.2.10` 更正，不作为当前渲染结论。

- 以 Blockbench 的 Bedrock 导入约定复核：cube X 反射、骨骼 Y 旋转取反。旧预览把 X 再反射回来，不能支持此前“实际开启位置正确”的判断；按修正后的导入计算，旧开启门板位于中缝。
- 修正共享玻璃门的 32 个世界姿态：开启 cube 的序列化 X 改到相反侧，世界骨骼 Y 改为 `+90 × facing`，关闭 north/south 大面 UV 水平翻转。离线计算中开启门板位于两侧外沿、门轴在外、关闭把手在中间，四方向均与现有碰撞/选取盒一致。
- 与 `1.2.8` 严格比较仅 5 个 pack 文件改变：双清单、双脚本启动标记、一个共享玻璃几何文件。放置、单手势开关、整组拆除及受限整数校验逻辑不变；物品模型、活板门、Macaw 模型、纹理和 14 个玻璃方块定义均保留。
- 222 项自动测试通过，224 个离线视图非空且未裁切，64 次局部门轴/把手 UV 检查通过。附件未可靠视觉核验，本版未在目标游戏实测，不认定已解决截图中的全部问题或 Macaw 显示问题。依据及复测步骤见 `docs/DOUBLE_DOOR_RENDER_FIX_1.2.9.md`。

## 1.2.8 放置系统启动修复

- 最新日志中的 `glassDoorsScripts.server` 第 3 行报 `ImportError: No module named numbers`，导致整个服务端系统未注册。客户端仍取消原生放置并转发 `DoorAction`，但没有服务端接收者。不是纹理、门轴或方块支持面的错误。
- 删除 `numbers.Integral`，改用内置 `int/long` 类型校验序号；继续拒绝布尔、浮点、字符串、非正整数及重复请求，不恢复第二套操作入口。
- 与归档 `1.2.7` 比较，运行时代码只改变上述依赖、整数校验和启动版本标记。两包版本升到 `1.2.8`，UUID、内容基线、全部资源、对开和整组拆除逻辑保留。
- 214 项自动测试通过。新增受限导入测试先复现 `1.2.7` 失败，再验证新脚本启动、全部 560 门型的单次放置，以及 Python 2 `long` 分支的模拟校验；不是目标引擎实机测试。详情见 `docs/STARTUP_FIX_1.2.8.md`。

## 1.2.7 对开同步与整组拆除修复

本节为历史记录；整组拆除已在 `1.2.11` 按用户新要求改为单扇拆除，开关联动仍保留。

- 原生服务端回调只拦截，不再执行开关；客户端按独立手势只提交一次操作，服务端用会话和递增序号拒绝重放。物品/方块回调先后顺序及长按不再产生第二次开关。
- 放置第二扇门时同步两扇门的朝向、门轴、开启和红石状态；旧世界中门轴反向、上下半门状态不一致的同款相邻门会在交互前修复为一个对开组。
- 拆除普通双格门时在破坏完成的同一服务端回调清除上下两半；对开组一次清除四个半门，按工具、模式及掉落规则生成一个数量为 2 的物品堆。玩家拆除失败回滚；外部移除后的清理失败保留已移除位置并重试。延迟回调不会重复掉落。
- 不改变活板门独立性及车库/升降栅门的单面板拆除规则。
- 当时 207 项自动测试通过；其中 247 种双格门各运行四朝向、左右放置的客户端到服务端场景，共 1976 组，另覆盖旧状态、延迟回调、不同门型替换后的旧回调、掉落规则及失败回滚。后续实机日志证实服务端导入失败，这些本机测试未覆盖目标运行时标准库缺失；启动修复在 `1.2.8`。详情见 `docs/DOOR_GROUP_FIX_1.2.7.md`。

## 1.2.6 对开方向与交互修复

- 当时将玻璃门问题判断为门轴位于中缝、把手朝外，但实际开启位置和碰撞正确，仅世界贴图相反，并修正 24 个世界几何的竖向大面 UV。此处为历史判断：`1.2.9` 发现旧预览重复反射 X，已修正坐标解释，不再把“仅 UV 错误”作为当前结论。
- 不改门板尺寸、开启位置、碰撞盒、上下接缝及外侧封口，不改物品模型、Macaw 几何或任何活板门几何；原始 PNG 也不变。
- 客户端取消相关方块使用/自定义门物品使用的本地操作，通过 `DoorAction` 交给服务端处理，避免本地预测与服务端状态互相覆盖。服务端校验真实发送者、距离、维度及点击方块/持物快照，过时请求不重新解释。
- 放置成功后登记整组门的短时保护，防止同一次操作的后续上下半门或相邻门回调误触发开关；原有开关去重、单次音效、红石及事务回滚保留。
- 新增全 560 门型的客户端转发测试及相对 `1.2.5` 的严格文件保护测试；181 项测试全部通过。224 个离线视图和 64 次门轴/把手面检查通过，但尚无 `1.2.6` 实机日志。详情见 `docs/DOUBLE_DOOR_INTERACTION_FIX_1.2.6.md`。

## 1.2.5 玻璃门物品尺寸修复

- 新日志明确报错：`geometry.glassdoors.door_item` 在 y 轴的总长度大于 `1 + 14/16ths`，即 30 个模型单位。`1.2.1` 只修正坐标范围，仍保留 32 高度，未解决整体跨度限制。
- 仅将共享物品模型绕 `[0,8,0]` 等比缩小到 `15/16`，两半各高 15，总高 30，y=-7..23。完整上下纹理、UV、外侧封口及内部接缝去重保留。
- 世界放置模型、碰撞/选取盒、门的对开和红石逻辑、“门++”标签及全部其它资源不变。与 `1.2.4` 的全部 pack 文件比较，仅一个几何文件的两个物品 cube 的 origin/size、双清单版本及启动版本标记改变。
- 校验器补上所有 cube 和根骨骼旋转后的整体三轴跨度检查，新增旧 32 高居中模型、分离 cube/骨骼、旋转后超限及恰好 30 的回归测试。日志证据、修改范围和复测步骤见 `docs/ITEM_GEOMETRY_FIX_1.2.5.md`。

## 1.2.4 创造标签页合并

- Glass Doors、Macaw's Doors 和 More Trapdoor 的三个创造标签页合并为一个“门++”；中英文界面均显示用户指定的名称。
- 560 种门类内容、12 种图纸和 1 种框架全部归入同一标签页，共 573 个可获取物品。原有 37 个样式/材质分组及其顺序保持不变，247 个隐藏的双格门世界方块仍为 `none`。
- 复用原玻璃门标签图标和内部分类 `glass_doors`，不修改 identifier、模型、纹理、配方、水组件或开关行为。三个生成器同步修改，重新生成不会恢复独立分页。
- 新增单标签、分组完整性、隐藏方块、本地化及与 `1.2.3` 包逐文件比较的测试；游戏内目录仍待重启确认。

## 1.2.3 水组件冲突修复

- 7 种玻璃活板门和 300 种 More Trapdoor 原来同时声明 `netease:water_source=true` 与 `netease:water_destory=false`。现在只保留含水组件，与网易文档的含水示例一致；`false` 不是取消组件注册。
- 其余 253 种门保持原水组件配置；活板门的水层保存、开关、红石、拆除和事务回滚脚本不变。
- 校验器检查基础组件及各排列的有效配置，阻止同一方块叠加水策略。新增截图错误的回归测试和与 `1.2.2` 包逐文件比较。
- 含水模拟扩展到全部 307 款、四朝向和上下安装，共 2456 组放置/开关/红石/拆除场景；全部 300 款另检查失败写入及扣除时水的回滚。
- 断言是否消除及水中实际表现仍待重启游戏确认，详细证据和复测步骤见 `docs/WATER_COMPONENT_FIX_1.2.3.md`。

## 1.2.2 活板门交互修复

- 修正 More Trapdoor 共享几何的八个开启姿态：原生成器把 Bedrock X 旋转当作右手坐标旋转，门板与选取/碰撞盒落在方块相反两侧；现在上下安装均贴合既有盒，不改变方块状态、材质或 UV。
- 离线预览及几何校验同步改用 Bedrock 坐标约定，4800 个显示状态逐一检查模型与选取/碰撞盒，不再让相同的错误数学计算相互印证。
- 使用事件白名单显式写 `namespace:name:*`，覆盖所有附加值；这是兼容增强，不认定原省略值写法必然只监听关闭状态。
- 新增全部 300 款、四朝向、上下安装、空手/自定义持物/普通持物的回调开→关→开测试，以及长按去重后的下一次关闭。旧世界中的相同 identifier 自动使用修正几何，不需要脚本迁移状态；加载新资源后仍需实机确认。
- 详细证据与复测步骤见 `docs/TRAPDOOR_INTERACTION_FIX_1.2.2.md`。

## 1.2.1 日志修复

- 606 个配方的 `unlock` 从错误的上下文数组改为 `{"context":"AlwaysUnlocked"}`，与当前网易原版工作台配方一致；材料、产量和立即解锁意图不变。
- 玻璃门 3D 物品几何整体下移 8 个模型单位，从 y=0..32 改为 -8..24，保留完整两格高度、UV 和外侧封口；世界模型不变。此版仅修正坐标，未解决 30 单位总跨度，后由 `1.2.5` 补正。
- 6 种车库/升降栅门的 48 个收起状态不再引用空几何，改用单位方块范围内的有效骨骼并显式 `bone_visibility: false`，仍无碰撞且保留关闭位置的选取盒。
- 校验器新增配方解锁结构、非空几何、旋转后尺寸、单位方块相交和收起骨骼隐藏检查；详细日志证据见 `docs/LOADING_FIXES_1.2.1.md`。

## 内容

- 原有 7 种玻璃门、7 种玻璃活板门，保留上下接缝去重、单面透明材质和双开门优化。
- 新增 Macaw's Doors `1.1.5 / 1.20.4 Forge` 发布资源中的全部 246 种门：240 种双格装饰门，以及 4 种车库门、铁升降栅门和木升降栅门。
- 12 种门图纸、原始物品图标、中英文名称，归入统一“门++”创造标签页，按样式分组。
- 新增 More Trapdoor 实际注册的 300 种活板门和 1 种合成框架，310 个配方；归入“门++”，保留 10 个材质分组。支持手动、红石、上下安装、四朝向、含水及 3D 物品几何。
- 全包共 560 种可放置方块、573 种可获取物品、606 个工作台配方，其中 Macaw 配方 268 个、More Trapdoor 配方 310 个。
- 同款、同朝向、同高度的双格门自动外侧门轴配对，点击任一半门和红石输入均联动；不同款式或材质不混配。
- 日式拉门、马厩门等采用原模型的开启位置；车库门/升降栅门按同款、同朝向的宽高平面拼接联动，最多 256 个面板。
- 生存放置成功只扣一件材料，创造不消耗；连续事件去重、写入失败回滚。双门中的每扇可独立拆除，上下两半一起清除并按规则掉 1 件，另一扇保留。
- 原有玻璃板点击原版门/活板门改造，以及 28 个制作/还原配方的材料和产量不变。

有意保留的移植差异见 `docs/PORTING.md`、`docs/MACAWS_PORTING.md` 和 `docs/MORE_TRAPDOOR_PORTING.md`。樱木华夫格门使用同系列模板和原樱木配色补全；More Trapdoor 的“奇怪活板门”引用不存在的 `minecraft:block/s`，本版补为原创框架外观。未注册的末地传送门遗留资源不加入目录。

## 工程目录

```text
behavior_pack/                  方块、配方、创造分类和 8 个 Mod Python 脚本
resource_pack/                  几何、纹理、图标、音效和语言
tools/build_glass_doors.py       固定 Glass Doors 提交的资源生成器
tools/build_macaw_doors.py       固定官方 Macaw 发布 JAR 的资源转换器
tools/build_more_trapdoors.py    用户提供 More Trapdoor JAR 的本地测试转换器
tools/validate_pack.py           资源闭合、状态位数、原版依赖和 Python 2 语法检查
tools/preview_macaw_models.py    代表模型开关状态、正反面的离线纹理渲染
tools/preview_more_trapdoors.py  全部 300 个物品和代表状态的离线纹理渲染
tools/preview_loading_fixes.py   玻璃门物品尺寸及收起面板零像素离线检查
tools/preview_double_doors.py    方块 JSON 坐标与 UV 对开门离线对照
tools/package_addon.py           导入包、标准审核 ZIP 及逐文件压缩包校验
tools/audit_review_zip.py        按审核口径检查上传包范围与 Python 2 语法
tests/                          原玻璃门、Macaw 行为/资源及打包回归测试
docs/PORTING.md                  玻璃门对应表、差异和实机验收清单
docs/MACAWS_PORTING.md           Macaw 内容、特殊门规则和实机验收清单
docs/MORE_TRAPDOOR_PORTING.md    新活板门、许可限制、差异和实机验收清单
docs/ITEM_GEOMETRY_FIX_1.2.5.md  新日志物品总跨度修复、证据和复测步骤
docs/DOUBLE_DOOR_INTERACTION_FIX_1.2.6.md  对开贴图、放置/开关回调修复及复测
docs/DOOR_GROUP_FIX_1.2.7.md     门轴判定、手势去重、旧门修复及整组拆除
docs/STARTUP_FIX_1.2.8.md        最新日志导入失败、内置整数校验及放置复测
docs/DOUBLE_DOOR_RENDER_FIX_1.2.9.md  玻璃门世界坐标、关闭 UV、证据限制及复测
docs/DOUBLE_DOOR_OUTWARD_FIX_1.2.10.md  开启位置反转、坐标依据更正及实机复测
docs/INDIVIDUAL_DOOR_REMOVAL_1.2.11.md  双门单扇拆除、保留联动及实机复测
docs/REDSTONE_TOGGLE_FIX_1.2.12.md  红石反复开关根因、边沿缓存、诊断日志及复测
docs/CODE_REVIEW_ERROR_18.md    审核错误码 18 的提交范围诊断、自检与上传清单
docs/upstream.json               Glass Doors 来源和贴图哈希
docs/macaw_upstream.json         Macaw 固定发布版本、资源哈希和修复记录
docs/moretrapdoor_upstream.json  用户 JAR 哈希、实际注册目录和材质依赖
docs/runtime.json               本机运行时证据与未实测声明
```

## 运行与验证

在 MC Studio 中打开本工程，使用网易基岩版 `3.9.0.401155` 开发测试端。已保留 `CodeEnable`，两包清单及模块版本统一为 `1.2.12`，行为包依赖资源包。

本机已安装的编辑器和该测试端原版资源清单报告内容基线 `1.21.120`。本包最低版本和现代方块格式为 `1.21.60`，不高于该基线；不代表已验证所有较旧网易版本。11 种树皮/菌柄玻璃门依赖目标客户端提供的 11 条原版纹理路径，已检查文件存在，未随包再分发 Minecraft 纹理，实际游戏渲染仍待确认。

已通过 249 项自动测试、1700 个 JSON 的资源闭合检查和运行时兼容性预检。语法检查不能验证嵌入式 Python 的模块是否齐全，`1.2.8` 的受限导入回归保留。全部 326 个几何检查整体跨度；此前 `1.2.10` 生成的 224 个对开门离线视图和 64 次局部门轴/把手 UV 检查记录保留，本轮不重渲染，模型逐字节不变。预览曾人工查看，但模型计算不是独立网易引擎证据。此前 14 个玻璃门物品视图、48 个收起面板零像素、48 个关闭面板对照、564 次 More Trapdoor 和 56 张 Macaw 离线渲染记录保留。本轮重新核对 341 个原版配方材料/附加值及 299 条原版纹理路径。与 `1.2.11` 导入包逐文件对比，当前 pack 仅 4 个文件改变：双清单、服务端脚本和客户端启动版本标记。37 个分组、唯一标签、全部几何、碰撞/选取盒、方块定义、物品、材质、纹理、图标、配方、音效、水组件、标识符及 UUID 均保持不变。运行时代码除启动标记外，仅修改红石供电判定：新增边沿缓存、把实时读数降级为兜底、目标状态一致时不写不发声，并新增只在数值变化时输出的 `[GlassDoors] redstone` 诊断日志。单扇拆除、放置、手势去重、旧门修复与红石联动范围不变。

```powershell
$data = 'D:\MCStudioDownload\game\MinecraftPE_Netease\3.9.0.401155\data'
python -B -m unittest discover -s tests -v
python -B tools/preview_double_doors.py
python -B tools/validate_pack.py --vanilla-data $data
python -B 'C:\Users\Administrator\.codex\skills\netease-minecraft-addon-spec\scripts\check_runtime_compat.py' . --baseline 1.21.120
python -B tools/package_addon.py --vanilla-data $data --local-test
python -B tools/audit_review_zip.py dist/MenPro_NetEase_1.2.12_LocalTest_Source.zip
```

用户的 12:11:54 日志记录 `1.2.0` 加载；后续截图反馈活板门关不上及水组件断言。13:18:41 日志记录 `1.2.4` 加载及共享物品几何高度超限。最新日志始于 2026-10-11 21:40:39，记录 `glassDoorsScripts.server` 导入 `numbers` 失败，仅出现 `[GlassDoors] client loaded 1.2.7`，没有服务端加载成功标记。`1.2.8` 针对这个明确回归修复，`1.2.11` 与 `1.2.12` 保留该修复。用户随后以文字反馈红石开关会一开一关多次，未提供对应日志；`1.2.12` 依据本地运行时模型修复同一扇门被自身写入回声反复翻转的问题。仍没有 `1.2.12` 实机启动日志，不能将模拟测试当作游戏验收。

## 重新生成

工具需要 Python 3 和 Pillow；离线模型预览另需 NumPy。游戏端脚本保持 Python 2.7 兼容语法。上游素材放在工程外，不进入交付包。

全量重建必须按 Glass Doors、Macaw、More Trapdoor 的顺序执行。前者会重置共享纹理索引、语言和创造分类，已添加显式保护，只有传入 `--reset-shared-registrations` 才允许重置。重置后必须立即生成另外两个模组，再运行全包检查：

```powershell
python -B tools/build_glass_doors.py 'D:\MCStudioDownload\work\_GlassDoors_upstream_1_18' --reset-shared-registrations
python -B tools/build_macaw_doors.py 'D:\MCStudioDownload\work\_MacawsDoors_upstream\mcw-doors-1.1.5-mc1.20.4forge.jar' --license 'D:\MCStudioDownload\work\_MacawsDoors_upstream\LICENSE' --vanilla "$data\resource_packs\vanilla"
python -B tools/build_more_trapdoors.py 'D:\Users\Administrator\Downloads\MoreTrapdoor-neoforge-26.1.2-1.4.0.jar' --vanilla-data $data
```

仅更新原玻璃门几何不会重置共享注册：

```powershell
python -B tools/build_glass_doors.py --geometry-only
python -B tools/preview_macaw_models.py --vanilla "$data\resource_packs\vanilla"
python -B tools/preview_loading_fixes.py --vanilla "$data\resource_packs\vanilla"
python -B tools/preview_double_doors.py
```

Macaw 生成器校验固定官方 JAR 的 SHA-1；More Trapdoor 生成器校验用户 JAR 的 SHA-256，另需 `javap` 读取注册事实，不执行 Java 模组代码。同一输入重复生成应保持文件内容一致。

## 交付包

- `dist/MenPro_NetEase_1.2.12_LocalTest.mcaddon`：本地游戏测试导入包，根目录只有两个 `.mcpack`，依赖网易 Mod Python。
- `dist/MenPro_NetEase_1.2.12_LocalTest_Source.zip`：源码包，根目录只有 `behavior_pack/` 与 `resource_pack/`，保留空的 `entities/` 目录和三份第三方许可。审核上传请用这份的字节内容（可另存为 `_CodeReview.zip`），不要提交工程目录：工程里的 `tests/`、`tools/` 是 Python 3 脚本，审核按 Python 2 解析会报错误码 18（31 个越界脚本，见 `docs/CODE_REVIEW_ERROR_18.md`）；上传前用 `tools/audit_review_zip.py` 自检，必须输出 `REVIEW SCOPE OK`。仍不构成已授权的公开发布。

旧版 `1.0.x`、`1.1.0` 和 `1.2.0` 至 `1.2.11` 文件保留供回归比较，不应与新版同时启用。导入前停用旧包，彻底关闭并重启测试客户端与世界，只启用新版 BP/RP，并确认客户端和服务端均显示 `1.2.12`；仅客户端显示版本不代表放置系统启动成功。日志不应再出现 `No module named numbers` 或此前的物品尺寸错误；正常一次红石开关应成对出现 `[GlassDoors] redstone 0 -> 15` 与 `15 -> 0`。创造栏应只有一个“门++”标签。先复测普通门、活板门和车库门能否放置，再检查四朝向玻璃对开门关闭把手在中、开启门板在外，以及双门任意半门拆除只清当前扇、另一扇保留、两次分别按规则掉 1 件。继续验证剩余门手动开关、红石升降沿及补放后重新联动；红石复测按拉杆、按钮、压力板、红石线、拆电源、1 tick 脉冲分项进行。Macaw 和其它门仍需单独验收，本轮未改变任何模型。不要用持续点击“忽略”代替修复。不要将本地测试包直接上传网易公开审核；先解决 More Trapdoor 授权。

## 来源与许可

Glass Doors 固定 `1.18` 分支提交 `75ac1330aa1ad38894777f8b8a6ebecddc4dcc55`，原模组版本 `2.0.0-1.18`，原作者 kyrptonaught，元数据另列 thefirethirteen。MIT 许可保留在 `THIRD_PARTY_LICENSE_GLASS_DOORS.txt` 和两包内。

Macaw GitHub 固定提交 `24b5b4ae1a93c60774f63bd620c53f009e0be7ae`。该仓库未包含完整美术资源，因此使用官方 Modrinth 的 `mcw-doors-1.1.5-mc1.20.4forge.jar`，SHA-1 为 `075515c10b36421ec898783b7714ed83d7fd4eb2`。MIT 许可版权声明为 Sketch Macaw，保留在 `THIRD_PARTY_LICENSE_MACAWS_DOORS.txt` 和两包内；资源文件来源及 SHA-256 见 `docs/macaw_upstream.json`。

More Trapdoor 用户 JAR 的 SHA-256 为 `a90d6ccf69b973d2b66a53e7aa1c01083952000297ac6f3c020a4cec6c7bff47`，作者为 `00theblackwolf00`，许可为 `All Rights Reserved unless otherwise explicitly stated`。许可原文保留在 `THIRD_PARTY_LICENSE_MORE_TRAPDOOR.txt` 和双包内，没有替换为 MIT。Blackwolf Library 1.4.0 仅检查其行为，不加入交付包；游戏端不依赖 Java 库。

本次范围仅限上述固定版本，不包含后续新木种、新版扩展或其它 Macaw 模组。离线预览图片不是游戏截图。
