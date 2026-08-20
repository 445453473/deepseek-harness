# 通用报文（公共契约事实源）

所有活动共用的 proto 通用 message 的**唯一定义源**，与 `servercode/internal/proto/agactivity.proto` 一致。
design-arch 生成 `hld.md` §3.2 时，**直接引用本文件并列出用到哪些**，不再抄写整段 proto；字段编号以本文件为准，禁止各活动私自改动。

---

## 一、`Prop` — 通用道具

```proto
message Prop {
    int32 propId = 1; // 道具编号
    int32 count  = 2; // 数量
}
```

## 二、`BizCfg` — 配置表版本同步

```proto
message BizCfg {
    string ver = 1; // 版本号（excel 改一次 +1）
    string raw = 2; // 配置表内容（excel 导出原内容，JSON / CSV 文本）
}
```

- 客户端请求带 `map<string,string> bizCfgVers`（配置key → 客户端持有版本号）。
- 服务端比对后，缺/旧时在响应里回传 `map<string,BizCfg> bizCfgs`，客户端已最新则不回传。

## 三、`CurrencyChange` — 资产变化回包

```proto
message CurrencyChange { // 发奖 / 扣费的资产变化
    message CountPropChange {
        int32  propId   = 1; // 道具编号
        int32  delta    = 2; // 变化量（正增 / 负减）
        int64  total    = 3; // 当前总量
        string property = 4; // 道具属性
    }
    message TimePropChange {
        int32  propId   = 1; // 道具编号
        int32  delta    = 2; // 变化量（秒，正增 / 负减）
        int64  endAt    = 3; // 到期时间戳
        string property = 4; // 道具属性
    }
    repeated CountPropChange countPropChanges = 5; // 计数道具变化列表
    repeated TimePropChange  timePropChanges  = 6; // 时效道具变化列表
}
```

---

## 使用约定

- hld §3.2 只写：本活动复用了哪些通用报文（如「复用 `Prop` / `BizCfg` / `CurrencyChange`」），无需重抄字段。
- 通用报文字段编号全局冻结；如需新增通用 message，先在此文件登记再供各活动引用。
- 活动私有的 message（如 `{ActivityKey}QueryResponse`）不属于通用报文，写在 hld §3.2 各 cmd 节里。
