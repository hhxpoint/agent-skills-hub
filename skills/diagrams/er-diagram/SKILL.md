---
name: er-diagram
description: 用 Mermaid 绘制 ER 图/数据库表结构/实体关系图。当用户要求"画 ER 图""设计数据表关系""画数据库模型""表之间怎么关联"时使用。输出实体、主键、外键基数与索引要点，可用于 DDL 前的设计评审。
license: MIT
---

# ER 图绘制（Mermaid erDiagram）

## 何时用

- 新系统做数据建模，需要先对齐表与关系
- 从已有代码库反推数据库结构
- 撰写设计文档时说明多对多、级联删除等约束

输出目标：**评审者看着图就能写出 DDL**。

## 顺序

1. **列实体**：只画业务实体，中间表（如 `user_role`）在基数关系复杂时显式建实体，简单多对多可用 `}o--o{` 直连。
2. **定主键**：每个实体必须有 `PK`，优先无业务含义的自增/UUID。
3. **画关系并标基数**，四种组合要能读出来：
   - `||--||` 一对一，`||--o{` 一对零或多，`}o--||` 多对一，`}o--o{` 多对多
4. **标外键与级联**：`FK` 字段写在属性里，级联行为放实体注释。
5. **补索引**：高频查询字段（如 `created_at`、状态位）在图下用列表说明，不塞进图里。

## 语法

```mermaid
erDiagram
    USER ||--o{ ORDER : "下单"
    ORDER ||--|{ ORDER_ITEM : "包含"
    PRODUCT ||--o{ ORDER_ITEM : "被购买"
    USER {
        bigint id PK
        varchar email UK "唯一，登录用"
        varchar nickname
        datetime created_at
    }
    ORDER {
        bigint id PK
        bigint user_id FK
        varchar status "pending/paid/closed"
        decimal total_amount
        datetime created_at
    }
    ORDER_ITEM {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        int quantity
        decimal unit_price
    }
    PRODUCT {
        bigint id PK
        varchar title
        decimal price
        int stock
    }
```

- 关系标签用中文动词短语（「下单」「包含」），比 `has`/`belongs_to` 更直观
- 属性注释用双引号，写枚举取值或约束含义
- 表名统一大写，字段统一 snake_case，全图一致

## 建模红线

| 反模式 | 后果 | 修法 |
| --- | --- | --- |
| 把状态位做成多张表 | 表爆炸、查询要多次 join | 单表 + 状态字段 + 状态机 |
| 多对多直连但需要记录时间/操作人 | 关系属性无处安放 | 升格为显式中间实体 |
| 金额用 float | 精度丢失 | `decimal(12,2)` 或整数分 |
| 外键无索引 | 关联查询全表扫 | 所有 `FK` 字段建索引 |

## 交付格式

1. ER 图代码块
2. 「关系说明」列表：每行一条 `A 1:N B —— 业务含义 + 删除策略`
3. 「待确认」：如软删除策略、历史表拆分，明确标出需业务方拍板的点
