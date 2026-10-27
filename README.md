# OMEN Linux GPU Unleash

**HP OMEN 17 / 暗影精灵 8 Plus（主板 `8A1A`）的 Linux 性能与风扇整合包。**

把这台机器上使用的 CPU 功率边界、NVIDIA cTGP/PPAB、双温度风扇、
Secure Boot/DKMS 与开机服务放在同一个可审阅的源码包中。不是惠普官方工具，
也不是所有 OMEN 型号通用的“一键175W”。

[English overview](docs/README.en.md) · [安装与回滚](docs/INSTALL.md) ·
[架构与风扇联动](docs/ARCHITECTURE.md) · [本地修改来源](docs/PROVENANCE.md) ·
[风险与测试边界](docs/SAFETY.md)

## 包含什么

| 组件 | 行为 |
|---|---|
| CPU 调度 | `max_perf_pct=100`、`balance_performance` EPP；保留正常温控降频 |
| CPU 功率 | 本机配置 PL1 上界75W、PL2 115W；同步 MSR/MMIO RAPL 与 thermald 控制边界 |
| GPU 解锁 | 仅通过 HP WMI `0x20008 / 0x22` 开启 cTGP/PPAB，保留 dstate 和第4字节温度参数 |
| OMEN 档位 | 要求已处于 `0x30`；不写 `0x1A`，不强制保持 `0x31`，不直接写 EC |
| 风扇 | CPU≥78°C 或 GPU≥72°C → 原生全速；两者≤65°C持续20秒 → 固件自动 |
| GPU 回差保护 | GPU>88°C暂停cTGP，GPU<78°C恢复；不是固定140W限幅器 |
| 自动恢复 | systemd开机启动、服务依赖、传感器故障保护；模块处理AC/电池、休眠与卸载 |
| 修改版风扇程序 | 完整保留本地 GUI、CLI、逻辑库、曲线控件、资源、驱动与原许可 |

`nvidia-powerd`继续动态调配功率。这些独立功率边界**不构成已验证的整机总瓦数上限**。
75W/115W是本机用户选择的配置，不宣称所有设备都获原厂双烤安全认证。

## 支持范围与真实验证

- **唯一实机范围**：HP OMEN by HP Laptop 17-ck1xxx，主板8A1A，i7-12800HX，
  RTX 3080 Ti Laptop GPU 16GB，BIOS F.14。
- 本地环境：Ubuntu 24.04.5、Linux 7.0.0-31-generic、NVIDIA 595.91.07、thermald 2.5.6。
- 短负载曾读到174.65W；另一次CPU45W/65W、只开cTGP时，连续约27.4秒，
  稳态采样平均约169.3W，GPU到85°C时由当时测试脚本提前停止。
- 已部署服务**没有85°C人工停止线**。原厂报告目标87°C、Slowdown96°C；
  本包保持原厂第4字节，不保证温度永远不超过目标值。
- 最终75W/115W方案验证了服务重启、四字节读回、cTGP暂停/恢复和开机启用状态；
  **未做长期双烤，也没有实测冷启动、睡眠/唤醒或所有拔插电源场景。**

其他主板会被安装器和模块拒绝。不要仅凭同系列名称删除DMI检查后试用。

## 快速开始

先阅读[安装与回滚](docs/INSTALL.md)，确认电源适配器和散热条件。

```bash
git clone https://github.com/Elexs126/omen-linux-gpu-unleash.git
cd omen-linux-gpu-unleash
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install  # 只显示计划，不修改机器
```

准备好本机依赖与Secure Boot签名后，显式安装：

```bash
sudo python3 scripts/package.py install --apply --accept-hardware-risk
sudo python3 scripts/package.py status
```

卸载会检查安装文件是否被另行修改，并按备份恢复：

```bash
sudo python3 scripts/package.py uninstall
```

请勿运行 `curl ... | sudo bash`。安装器不会联网下载驱动、导出密钥、关闭Secure Boot、
刷BIOS或运行压力测试。它需要现有的 NVIDIA 驱动、nvidia-powerd、thermald 和 DKMS。

## 旧风扇 GUI 与新守护服务

你看到的原风扇程序完整保存在 `vendor/omen-fan-control/`，并被安装到
`/usr/local/lib/omen-fan-control/`。它不是被几行新脚本替换后丢弃了。

不过，**新服务的自动调速策略由 `/etc/omen-dual-fan.json` 控制**。
旧GUI的“Save Curve”修改的是旧配置，不能假装已经控制了新双温度服务。
旧GUI/CLI有直接写风扇、驱动安装、风扇清洁/反转等高级功能：不要在新服务运行时同时使用它们。
详见[控制权与联动](docs/ARCHITECTURE.md)。

## 开发验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/package.py stage /tmp/omen-unleash-stage
make -C kernel/omen-ctgp
make -C kernel/hp-wmi-omen
```

构建需要匹配的内核头文件。不要把编译产物、私钥、日志或本机状态文件提交到仓库。
当前机器的运行服务不会因为编辑/测试这份仓库而被修改。

## 许可

这是多个有明确边界的开源组件的集合：风扇项目及新用户态工具为GPL-3.0-or-later；
HP WMI驱动保留GPL-2.0-or-later；cTGP模块保留GPL-2.0-only。
见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
