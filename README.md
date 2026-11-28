# OMEN Linux GPU Unleash

**HP OMEN 17 / 暗影精灵 8 Plus（主板 `8A1A`）的 Linux 统一散热与功耗控制套件。**

将本机所需的 **平滑双温控风扇曲线、NVIDIA 175W cTGP/PPAB 解锁与过温保护、CPU RAPL 功耗边界、DKMS 内核驱动（兼容 Secure Boot）** 收敛为一个清晰、可审阅、可回滚的统一守护服务（`omen-hardware.service`），不是惠普官方工具，也不是所有 OMEN 机型通用的“一键 175W”。

[English overview](docs/README.en.md) · [安装与回滚](docs/INSTALL.md) ·
[架构与控制逻辑](docs/ARCHITECTURE.md) · [硬件风险与实测边界](docs/SAFETY.md) ·
[本地修改来源](docs/PROVENANCE.md) · [变更记录](CHANGELOG.md)

---

## v0.2.0 核心升级（相对 v0.1.0）

1. **架构大收敛（5 服务 + 补丁 + 6 脚本 → 1 服务 + 1 程序 + 1 配置）**：
   - 将 v0.1.0 互相耦合的 `omen-fan-control`、`omen-power-policy`、`omen-ctgp`、`omen-auto-fan` 及 drop-in 补丁统一重构为单一守护进程 `omen-hardware`（`/usr/local/libexec/omen-hardware` + `/etc/omen-hardware.json` + `omen-hardware.service`）。
2. **风扇控制从“0/2 满转开关”升级为“实机标定平滑双曲线 + 3°C 方向滞回”**：
   - 实机验证 `8A1A` + `hp-wmi-omen` 完整支持 `pwm1_enable=1` + `pwm1`（`100..255`）连续线性调速（~1800 至 ~4700 RPM，双风扇同步）。
   - 采用工业界成熟的 **非对称 EMA 低通滤波 + 3°C 方向温度滞回（FanControl / ThinkPad 同源）+ 独立双曲线取 Max + 急升缓降限速**：消除瞬时 CPU 毛刺导致的“起飞抽风”与波动负载下的“拉风箱”变调。
   - **规避实机抓出的 `8A1A` 底层停转坑**：运行时硬限底 `pwm1 >= 100`（绝不写 `0`），退出/停服先设安全中速 `pwm1=150`（~2700 RPM）再切 `pwm1_enable=2` 取消内核保活，杜绝 WMI `0x2E [0,0]` 导致 Fan2 0 RPM 停转 120 秒的风险。
3. **进程内 NVML 零子进程读温 + 纯核显友好**：
   - 通过 `ctypes` 直接调用 `libnvidia-ml.so.1` 读取 GPU 温度，彻底去掉每 2 秒 fork `nvidia-smi` 与高频 `systemctl/busctl` 轮询（后台 CPU 开销降低约 4 倍，稳态约 0.5%）；独显 D3 休眠或纯核显模式下自动跳过，不唤醒独显、0 报错。
   - 附带优化版 `nvidia-powerd.service` 模板（`ConditionPathExists=!/lib/modprobe.d/blacklist-nvidia.conf` + `LogLevelMax=warning`），纯核显下不空转、消除高负载下 JPAC 日志刷屏。

---

## 核心功能一览

| 模块 | 实现策略 |
|---|---|
| **平滑双温控风扇** | CPU（i7-12800HX）与 GPU（RTX 3080 Ti）各自独立平滑滤波、独立 3°C 方向滞回与独立分段曲线，取 `max(pwm_cpu, pwm_gpu)`；升速快（`+35 PWM/2s`）、降速缓（`-6 PWM/2s`） |
| **插电 / 电池自适应** | 自动检测 `ADP1/online`：拔电电池模式下曲线温度点整体 `+5°C`、常规封顶 ~3900 RPM（紧急高温除外） |
| **GPU 175W cTGP/PPAB** | 仅通过 HP WMI `0x20008 / 0x22` 开启 cTGP/PPAB，保留 dstate 与第 4 字节温度参数，保持 EC `profile=0x30`（不写 `0x1A`、不强切 `0x31`、不直接写 EC） |
| **GPU 过温回调保护** | GPU 持续 `>88°C` 满 6 秒暂停 cTGP（回退原标志），持续 `<78°C` 满 4 秒恢复；插电/电池、休眠与卸载由内核模块自动恢复原标志 |
| **CPU 功耗与调度** | 默认 `PL1=75W / PL2=115W`、`EPP=balance_performance`、`max_perf_pct=100`；同步 MSR/MMIO RAPL 与 `thermald` 上界，保留向下温控降频空间 |
| **容错与安全兜底** | CPU/GPU 传感器解耦容错（连续失败 3 次才进入满速保护 + 暂停 cTGP）；检测睡眠唤醒自动补刷 PWM；`systemd` watchdog + `ExecStopPost` 安全停服 |
| **历史参考保留** | 原 `vendor/omen-fan-control/` 完整快照、上游差分补丁与许可声明继续保留在仓库中 |

---

## 8A1A 实机标定与 4 方案同场实测

### 1. 实机 `pwm1 → RPM` 稳态标定（`hp-wmi-omen`，`OMEN_MAX_RPM=47`）

| `pwm1` | 驱动目标档（×100 RPM） | 实测 `fan1` (CPU) | 实测 `fan2` (GPU) | 定位 |
|---:|---:|---:|---:|---|
| `100` | 18 | 1784 RPM | 1764 RPM | 静音待机底速 |
| `140` | 25 | 2504 RPM | 2495 RPM | 低噪轻载 |
| `175` | 32 | 3208 RPM | 3199 RPM | 中载平衡 |
| `210` | 38 | 3776 RPM | 3809 RPM | 中高载 |
| `235` | 43 | 4321 RPM | 4312 RPM | 高载强冷 |
| `255` | 47 | 4687 RPM | 4707 RPM | 满速（与 `mode=0 MAX` 一致） |

### 2. 默认曲线（AC 插电，可在 `/etc/omen-hardware.json` 自由调整）

- **CPU 曲线**（`cpu_ema_up=0.35 / down=0.12`，`3°C` 滞回，防短时毛刺起飞）：
  `58°C(100) → 70°C(125) → 80°C(170) → 87°C(215) → 92°C(240) → 96°C(255)`
- **GPU 曲线**（`gpu_ema_up=0.65 / down=0.18`，`3°C` 滞回，提前 4°C 抵消风扇惯性）：
  `52°C(100) → 62°C(125) → 70°C(165) → 75°C(205) → 80°C(235) → 83°C(255)`

### 3. 四套主流温控范式实机横评（同起点 + 同 64 秒 DL/RL 复合负载）

实机在同一预冷基线（CPU 59°C / GPU 55°C）下，用 **3 秒 16 核 CPU 突刺 → 16 秒 RL 波动交替 → 28 秒 PyTorch FP32 满血 GPU 训练 → 14 秒退温** 实测对比：

| 方案范式 | 28s 满血 GPU 峰值 / 稳态 | 稳态 GPU 功耗 / 频率 | RL 波动转速变向 | 全程平均转速 | 关键表现 |
|---|---:|---:|---:|---:|---|
| **HP 原厂 BIOS AUTO (`0x30`)** | 83.0°C / 81.1°C（未见顶） | 168.5W / 975 MHz | 0 次 | 2590 RPM | 短负载极静，但 83°C 仍卡 ~3100 RPM，长训压不住 |
| **ThinkPad / NBFC 滞回阶梯表** | 80.0°C / 78.7°C | 164.1W / 953 MHz | 1 次 | 3684 RPM | 听感极稳，但对短时 CPU 突刺较敏感 |
| **Apple / Steam Deck PI + 功耗前馈** | 80.0°C / 78.9°C | 158.3W / 907 MHz | 2 次 | 3666 RPM | 变负载下存在 PID 回调 |
| **FanControl / CoolerControl 平滑曲线** | 79.0°C / 78.0°C | 165.8W / 963 MHz | 2 次 | 3875 RPM | 压温与算力保持最强，但缺少温度滞回锁档 |
| **最终融合版（当前 v0.2.0 默认）** | **~79°C** | **满额功耗无热降频** | **0 次（实测验证）** | **中载降 ~200 RPM** | 融合非对称 EMA 抗毛刺 + 3°C 方向滞回零抽风 + 83°C 满转压温 |

---

## 支持范围与实测功耗边界

- **唯一实机验证范围**：HP OMEN by HP Laptop `17-ck1xxx`，主板 **`8A1A`**，Intel i7-12800HX，RTX 3080 Ti Laptop GPU 16GB，BIOS F.14。
- **验证环境**：Ubuntu 24.04.5 LTS，Linux `7.0.0-31-generic` / `7.0.0-44-generic`，NVIDIA `595.91` / `595.99`，`thermald 2.5.6`。
- **实测热与功耗表现（4 年原厂硅脂实态）**：
  - GPU 开启 `omen_ctgp` 后基础墙由 115W 升至 **150W**，配合 `nvidia-powerd` Dynamic Boost 最高可借电至 **175W**（实测短载 174.65W；PyTorch CUDA 持续负载下因 CPU 同时消耗 25~35W，实测动态限额约 160~170W，满转 4700 RPM 可无热降频跑满功耗墙 `0x4`）。
  - **CPU + GPU 双烤实测**（4700 RPM 满转）：稳态约 **200W**（CPU 55~57W @ 96~97°C + GPU 145W @ 87°C，无 GPU 热降频）。硅脂新旧与进风条件会显著影响实际温度和双烤空间，软件不承诺所有机器恒定某一温度。
- **主板强校验**：安装器、用户态服务与 `omen_ctgp` 内核模块均限定 DMI `HP / 8A1A`，其他主板会被直接拒绝。

---

## 快速开始

先阅读 [安装与回滚](docs/INSTALL.md) 与 [硬件风险与实测边界](docs/SAFETY.md)。

```bash
git clone https://github.com/Elexs126/omen-linux-gpu-unleash.git
cd omen-linux-gpu-unleash

# 只读检查与离线预览（不会修改系统）
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install
```

确认环境与 Secure Boot DKMS 签名密钥就绪后，显式安装：

```bash
sudo python3 scripts/package.py install --apply --accept-hardware-risk
sudo python3 scripts/package.py status
```

日常查看实时状态与微调曲线：

```bash
cat /run/omen-hardware/status.json
sudo nano /etc/omen-hardware.json
sudo systemctl restart omen-hardware.service
```

安全卸载（会校验文件哈希并按备份恢复）：

```bash
sudo python3 scripts/package.py uninstall
```

---

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
python3 scripts/package.py stage /tmp/omen-unleash-stage
python3 scripts/check_release.py
make -C kernel/omen-ctgp
make -C kernel/hp-wmi-omen
```

## 许可

本项目由多个边界清晰的开源组件组成：用户态控制器、安装脚本与风扇快照为 `GPL-3.0-or-later`；`hp-wmi-omen` 驱动为 `GPL-2.0-or-later`；`omen-ctgp` 模块为 `GPL-2.0-only`。详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
