# 配置 excel 落表规则（activity-go）

> 由 `design-arch-skill` §5 在 `bundle.config_excel != false` 时触发。
> 格式唯一事实源：`knowledge/frameworks/gm/config/config-style.md`。

## 触发

- `hld.md` 已生成，且 **§2.1 配置表清单非空** → 必须落表
- §2 无任何配置清单 → 跳过（不算失败）

## 输入 / 输出

| 项 | 值 |
| --- | --- |
| 事实源 | `hld.md` §2；`spec_config.md`（默认/范围补充） |
| 格式 | `config-style.md` |
| 输出 | `.xflow/xc/xtemp/<module>/excel/{ActivityKey}.xlsx` + 同目录 `build_config_xlsx.py` |

## 映射

- **主表**：Sheet 名 = `{ActivityKey}`（大驼峰）；一行数据；A 列 key = `activityKey`（小驼峰）
- **标量** → 主表列（第 2 行类型）
- **`struct{}`** → 主表 `json` 列
- **`struct[]`** → 默认子表（Sheet 名 = 字段名）；主表对应 `sheet` 列留空
- **分类（第 3 行）**：`key` / `server` / `all` / `client` / `null`
- **批注**：仅第 1 行字段名；数据行禁止批注
- **占位**：未知值填占位并批注「待策划确认」，汇报单列清单

## 校验

```text
py -3 .xflow/xc/tools/design-arch/validate_config_xlsx.py <xlsx> [--main {ActivityKey}]
```

退出码非 0 则重写。不改 `hld.md` / `spec_*.md`。
