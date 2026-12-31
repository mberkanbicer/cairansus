<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — 本地优先、只读、中性代号的多模型代码审计、规划与 Playbook 引擎">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md"><b>中文</b></a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** 是一个 **本地优先（local-first）**、**只读隔离** 且采用 **中性代号** 的多模型代码审查、实施规划与项目工具包（Playbook & `SKILL.md`）**Blackboard** 协作编排平台。

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="三阶段 Blackboard 共识流水线">
</p>

## 核心特性

- **严格只读隔离：** 绝不修改目标仓库；自动排除 `.md`、`.planning/`、日志与数据文件。
- **严格共识门槛与一致签核：** 存在真实 `DISAGREE` 时阻止自动合成（`deadlock_review`）；每份输出均需其余模型全票确认。
- **会话中途切换团队：** 当某模型额度耗尽时，无需丢失先前阶段成果即可一键停用，恢复后一键重新启用。
- **实时控制台与遥测：** 实时追踪工具调用、Token 用量、单轮上下文占用（`0–100%`）、配额变化与阶段耗时。
- **8 种语言 Web UI：** 支持在界面中直接切换 English、Türkçe、Français、Deutsch、Svenska、Русский、中文 与 हिन्दी。

## 快速开始

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## 许可证与引用

本项目采用 **[CC BY-NC 4.0](../../LICENSE)** 协议：允许用于**非商业**科研、教学与学术目的，但**必须署名引用** **Cairensus**（`mberkanbicer`，`https://github.com/mberkanbicer/cairansus`）。引用信息请见 [`CITATION.cff`](../../CITATION.cff)。
