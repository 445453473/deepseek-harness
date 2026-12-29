# 内容包规范

技能包只认这一份规范。游戏知识库、模板、profile、阶段 yaml 不放进 harness，也不放进 playline 技能包。

## 固定位置

当前会话工作区：

```text
<工作区>/packs/<type>/
```

`<type>` 与 `req/xc_spce_info.json` 的 `project_profile` 相同，例如 `game-mahjong`、`game-zipai`。换类型就换目录，不改技能包。

技能包里的 `pack-standard/example/` 只是范例，运行时不读取。

## 必备文件

```text
packs/<type>/
  pack.yaml
  README.md
  profile.yaml
  contract.yaml          有契约检查时提供
  frameworks/
    server/              lanes.server 为 true 时必备。类型已经写在包目录名上，这里不再套一层类型名
    client/              lanes.client 为 true 时必备
    test/                lanes.test 为 true 时必备
    shared/              跨端职责、特性边界
  specs/                 本类型澄清基线。本局原文和编号卡放 req/，不放这里
  template/              本类型脚本和脚手架
  stage-yaml/
    <skill目录名>/       该子技能的家族 yaml
```

## pack.yaml

```yaml
type: <type>
standard: 1
title: <给人看的名字>
```

`type` 必须等于目录名。`standard` 必须等于本规范版本 `1`。

## 引擎怎么用

1. 读工作区 `req/xc_spce_info.json` 的 `project_profile`。
2. 打开 `<工作区>/packs/<project_profile>/`。
3. 先跑 `py -3 <技能包根>/scripts/common/tool-common-check-pack.py`，非 0 停止。
4. 知识路径 `knowledge/...` 展开成该内容包下的完整路径。需求澄清里的 `knowledge/<库名>/` 解析到 `packs/<type>/specs/<库名>/`。
5. profile 读该包的 `profile.yaml`。
6. 家族阶段配置读该包的 `stage-yaml/<skill目录名>/`。

缺包、类型不一致、必备目录缺失，一律停止。不回落到技能包，不回落到其它类型。

## 新类型

复制 `pack-standard/example/` 到 `<工作区>/packs/<新类型>/`，改 `pack.yaml` 的 `type` 和目录名，再按本类型补齐 `frameworks/`、`specs/`、`template/`、`stage-yaml/`。
