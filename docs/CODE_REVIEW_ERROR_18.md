# 审核错误码 18：提交范围错误

日期：2026-10-24。对应作品 `4691390104177434533`，包版本 `1.2.12`。

## 回执事实

审核以 Python 2.7 解析提交内容里的每一个 `.py`，报出 20 个文件、共 40 余条错误。逐条看文件路径：

| 路径 | 条数 | 典型错误 |
|---|---|---|
| `tests/test_creative_tab.py` | 7 | `Unable to import 'pathlib'`、`No name 'mock' in module 'unittest'`、`Unable to import 'build_glass_doors'` |
| `tests/test_engine_validation.py` | 6 | 同类 |
| `tests/test_moretrapdoors.py` | 5 | 同类 |
| `tests/test_macaw.py` | 5 | 同类，另有 `api_check: ["transform"]` |
| `tests/test_materials.py` | 5 | 同类 |
| `tests/test_geometry.py` | 3 | 同类 |
| `tests/test_imported_door_geometry.py` | 3 | 同类 |
| `tests/test_runtime_imports.py` | 1 | `Unable to import 'builtins'`、`api_check: ["compile","exec"]` |
| `tools/build_macaw_doors.py` | 2 | `pathlib`、`sort_dicts=` 关键字 |
| `tools/build_more_trapdoors.py` | 2 | `pathlib`、`sort_dicts=` 关键字 |
| `tools/preview_double_doors.py` | 1 | `invalid syntax`：`np.array(...) @ rotation.T` |
| `tools/preview_macaw_models.py` | 1 | 同上 |
| `tools/preview_loading_fixes.py` | 1 | 同上 |
| `tools/preview_more_trapdoors.py` | 1 | 同上 |
| `tools/validate_pack.py`、`tools/package_addon.py`、其它 `tests/*` | 各 1–2 | `pathlib`、`package_addon`/`validate_pack` 互相导入 |

**没有一个错误来自 `behavior_pack/glassDoorsScripts/*.py`。** 8 个模组脚本在本次审核里零错误，说明 `mod.server.extraServerApi` / `mod.client.extraClientApi` 的导入是被白名单接受的，代码本身也不需要为审核修改。

## 根因

提交的是**整个工程目录**，不是审核包。工程根目录下有 `tests/`（Python 3 + `pathlib` + `unittest.mock`）、`tools/`（NumPy、`json.dump(sort_dicts=...)`、`@` 矩阵乘）、`docs/`、`dist/`、`studio.json`，审核把其中 39 个 `.py` 全部当包内脚本扫描，其中 31 个位于两个 pack 之外。

这类文件在 Python 2 下必然失败：

- `pathlib`、`unittest.mock`、`builtins`、`typing`、`dataclasses` —— 2.7 没有；
- `sort_dicts=` —— 3.8 才有的参数，2.7 的 `json.dump` 没有；
- `a @ b` —— 3.5 才有的矩阵乘运算符，在 2.7 里是语法错误（回执最后那段 `ast.parse` 崩溃就是这个）。

## 修复

不改任何包内代码，只改提交范围。审核包根目录必须只有两个 pack：

```text
MenPro_NetEase_1.2.12_CodeReview.zip
├─ behavior_pack/     （含空的 entities/ 与三份许可文本，8 个 Python 2 脚本）
└─ resource_pack/     （含三份许可文本）
```

共 2270 个条目，8 个 `.py` 全部位于 `behavior_pack/glassDoorsScripts/`，全部通过 Python 2 语法检查。桌面已放置：`桌面\门pro_1.2.12_审核\`，含审核包、本地导入包和提交说明。

## 自检

新增 `tools/audit_review_zip.py`，按审核的口径检查：根目录只有两个 pack、两个 pack 的清单与三份许可齐全、空的 `entities/` 存在、所有 `.py` 都在 `glassDoorsScripts/` 内、逐个用 Python 2 语法解析、并检查 Python 3 专有模块与关键字。

```text
$ python -B tools/audit_review_zip.py dist/MenPro_NetEase_1.2.12_LocalTest_Source.zip
2270 entries, 8 python scripts
REVIEW SCOPE OK: only behavior_pack/ and resource_pack/; every script parses as Python 2

$ python -B tools/audit_review_zip.py --workspace .
2352 entries, 39 python scripts
  FAIL archive root must be exactly ['behavior_pack', 'resource_pack'], found [... 13 entries]
  FAIL missing empty behavior_pack/entities/ directory entry
  FAIL script outside the addon: tests/pack_preservation.py
  FAIL script outside the addon: tools/validate_pack.py
  ...
REVIEW SCOPE ERROR: 33 problem(s)
```

第二条命令复现的正是这次审核失败：39 个脚本里 31 个越界。工具需要 Python 3.12（`lib2to3` 提供 Python 2 语法解析），3.13 已移除该模块。

## 提交清单

1. 上传 `MenPro_NetEase_1.2.12_CodeReview.zip`，不要上传工程目录。
2. 不要上传 `_LocalTest.mcaddon`（那是给游戏导入的，审核系统读不了双层压缩）。
3. 上传前跑一次 `tools/audit_review_zip.py`，必须输出 `REVIEW SCOPE OK`。
4. 若只能用 MC Studio 的"打包"按钮，先把 `tests/`、`tools/`、`docs/`、`dist/` 移到工程目录之外，打完再移回；否则这些目录会再次进入审核范围。
5. 包标识符、UUID、`studio.json` 与版本号均未改动，本版仍是 `1.2.12`，不需要为了这次失败升版本。

## 授权提醒

包内含 More Trapdoor，作者 `00theblackwolf00` 声明 All Rights Reserved。审核通过不等于获得再分发授权；公开上架前需要作者许可。`tools/package_addon.py` 默认拒绝生成公开包，只允许 `--local-test`，本次审核包是复用本地测试归档的字节内容。
