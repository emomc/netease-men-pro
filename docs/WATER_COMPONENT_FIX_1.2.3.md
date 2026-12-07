# 1.2.3 水组件断言修复

## 证据和判断

2026-10-11 用户截图显示：

```text
Assertion failed: Component conflict WaterDestroyComponent
WaterDestroyComponentDescription::initializeComponent(...)
WaterDestroyComponent.cpp @ 31
```

截图文件为 `C:/Users/Administrator/AppData/Local/Temp/codex-clipboard-342e86cd-a9d0-45d8-8ec3-84b65494700e.png`，不能据此确认已加载的包版本或具体方块。

工作区检查发现：全部 560 种方块声明 `netease:water_destory={"value":false}`，其中 7 种玻璃活板门和 300 种 More Trapdoor 又声明 `netease:water_source={"value":true}`。重复声明水策略高度符合截图中的组件冲突，但没有引擎源码或新版实机结果证明完整内部机制。

本机网易文档镜像 `D:/MCStudioDownload/work/_netease-wiki/mcguide/20-玩法开发/15-自定义游戏内容/2-自定义方块/3-特殊方块/7-自定义含水方块.md`：

- 正式组件拼写就是 `water_destory`，不改成未经文档支持的 `water_destroy`。
- `water_source` 控制水源中的含水表现，官方示例只配置该水组件。
- 文档未显式列出组件互斥规则。本项目采用单一水策略作为保守配置约束，不声称所有引擎版本都已经验证四种水组件的全部组合。

## 修改范围

- 307 种活板门仅删除 `netease:water_destory`，保留 `netease:water_source=true`。
- 其余 253 种门保留 `netease:water_destory=false`，不新增含水能力。
- Glass Doors 与 More Trapdoor 生成器同步修正，重新生成不会恢复重复配置；三个生成器、双清单、依赖和服务端启动标记统一为 `1.2.3`。
- 校验器检查基础组件和各排列合并后的有效配置；即使 `value=false`，重复组件仍被拒绝，并检查值的布尔类型及当前 307/253 分布。
- 水层读写、放置事务、扣除、开关、红石和拆除逻辑不变。几何、UV、纹理、物品图标、配方、音效、方块状态、标识符及 UUID 不变。
- `studio.json`、`work.mcscfg` 和所有旧交付包保持原样。保留全部三个模组的许可及 More Trapdoor 本地测试限制。

## 自动验证

- 全套 140 项测试通过；新增重复水策略、false 值、排列合并和非法字段类型回归。
- 全部 307 款、四朝向及上下安装共 2456 组 SDK 模拟，验证水中放置、手动开关（玻璃铁活板门仍限红石）、红石开关和移除后保留水。
- 全部 300 款 More Trapdoor 的写入/扣除失败共 600 组，验证回滚后水恢复、不扣物品、不掉落。
- 与 `1.2.2` 的双包逐文件比较，只允许 307 个水组件删除、服务端版本标记和双清单版本变更；文件集合相同，其他文件逐字节一致。
- 继续保留 `1.2.1` 的开启角/监听修复对比和更早包的加载修复保护，不放宽为任意资源修改。
- 1700 个 JSON、560 方块、573 物品、606 配方、326 几何、8 个 Python 2 兼容脚本检查通过；原版依赖和 `1.21.120` 兼容预检通过，包/方块最低格式仍为 `1.21.60`。
- 模型本轮不变，保留以前的离线预览；这些证据不是游戏验收。

## 实机复测

1. 退出当前测试客户端，停用同标识符旧包。不要持续点击断言弹窗的“忽略”。
2. 在 MC Studio 重新启动当前工作区，或仅启用 `MenPro_NetEase_1.2.3_LocalTest.mcaddon`。确认实际挂载版本和 `[GlassDoors] loaded 1.2.3:` 标记；检查是否仍有 `WaterDestroyComponent` 断言。
3. 空手及持物分别开关黑色带釉陶瓦、石头、玻璃和原玻璃活板门；复测四朝向、上下安装及旧世界已开启的门。
4. 在水源中放置，验证开关/红石不丢水、流水经过不意外摧毁、拆除后水保留，再保存退出并重载区块。含水原生效果和流水边界不能由 SDK 模拟器保证。
5. 原双格门、双开门、Macaw 拉门/车库、接缝和底部黑条修复回归。

尚无修正后的游戏启动或操作记录，因此不将此版本标记为实机验证完成。如断言仍出现，应取新版完整启动日志核对实际挂载包及相关方块，而不是长期绕过断言。
