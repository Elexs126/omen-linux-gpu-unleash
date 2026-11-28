# OMEN Linux GPU Unleash

**HP OMEN 17 / 暗影精灵 8 Plus（主板 `8A1A`）的 Linux 统一散热与功耗控制套件（v0.2.0）。**

把这台机器所需的 **平滑双温控风扇曲线、NVIDIA 175W cTGP/PPAB 解锁与过温保护、CPU RAPL 功耗边界、DKMS 内核驱动（支持 Secure Boot）** 收敛为一个极简、可审阅、可回滚的统一服务。不是惠普官方工具，也不面向其他 OMEN 主板。

---

## 仓库结构（极简、零冗余）

```text
omen-linux-gpu-unleash/
├── src/omen-hardware           # 唯一用户态主程序（风扇曲线 + NVML + CTGP 保护 + CPU 策略）
├── config/omen-hardware.json   # 唯一配置文件
├── systemd/
│   ├── omen-hardware.service   # 唯一核心系统服务（含安全退出兜底）
│   └── nvidia-powerd.service   # 可选：静默日志 + 纯核显自动跳过模板
├── kernel/
│   ├── hp-wmi-omen/            # 8A1A 可写 PWM 风扇控制 DKMS 驱动（OMEN_MAX_RPM=47）
│   └── omen-ctgp/              # 8A1A 限定 AC-only cTGP/PPAB DKMS 模块（保留 profile=0x30）
├── scripts/
│   ├── package.py              # 只读预检、离线预览、安装、状态查询与安全卸载
│   └── check_release.py        # 发布卫生检查（防止私钥/个人路径误提交）
└── tests/                      # 打包安全与曲线/滞回/功耗策略单元测试
```

*(旧版 v0.1.0 的 5 服务拆分架构与完整 GUI 快照保留在 Git 历史 `ca44fdc` 中，仓库当前仅保留真正在运行的核心代码。)*

---

## 核心特性（v0.2.0）

| 模块 | 实现机制 |
|---|---|
| **单一服务收敛** | 1 服务 + 1 程序 + 1 配置取代旧版 5 个拆分服务与 drop-in 补丁 |
| **平滑双曲线风扇** | 实机标定 `pwm1_enable=1` + `pwm1`（`100..255` → ~1800..4700 RPM），CPU/GPU 独立非对称 EMA 滤波 + **3°C 方向温度滞回** + 独立分段曲线取 Max + 急升缓降限速 |
| **8A1A 停转坑防护** | 硬限底 `min_pwm >= 95`（默认 `100`）；退出与 `ExecStopPost` 统一先写 `pwm1=150`（~2700 RPM）→ `pwm1_enable=1` → `pwm1_enable=2`，杜绝 `8A1A` 写 `pwm1=0` 引发 Fan2 0 RPM 锁死 120 秒 |
| **进程内 NVML & 纯核显** | 通过 `ctypes` 直连 `libnvidia-ml.so.1`（零 `nvidia-smi` 子进程），稳态 CPU 占用 ~0.5%；独显 D3 休眠或纯核显（`blacklist-nvidia.conf`）自动跳过不唤醒、0 报错 |
| **插电 / 电池自适应** | 拔电电池模式自动将曲线温度点整体 `+5°C`、常规封顶 ~3900 RPM（紧急高温除外） |
| **175W cTGP 与过温保护** | 仅通过 HP WMI `0x20008 / 0x22` 开关 cTGP/PPAB，保留 dstate/第 4 字节与 `profile=0x30`；GPU 持续 `>88°C` 满 6s 暂停解锁，`<78°C` 满 4s 恢复；拔电/休眠/卸载由内核模块恢复原标志 |
| **CPU 功耗策略** | 默认 `PL1=75W / PL2=115W`、`EPP=balance_performance`，与 `thermald` 对齐上界并保留向下温控降频；纯 `/proc` 检测 PID 避免高频 D-Bus 轮询 |

---

## 8A1A 实机标定与四方案同场横评

### 1. 实机 `pwm1 → RPM` 稳态标定（双风扇同步，0 内核报错）

| `pwm1` | 驱动目标（×100 RPM） | 实测 `fan1` (CPU) | 实测 `fan2` (GPU) | 定位 |
|---:|---:|---:|---:|---|
| `100` | 18 | 1784 RPM | 1764 RPM | 静音待机底速 |
| `140` | 25 | 2504 RPM | 2495 RPM | 低噪轻载 |
| `175` | 32 | 3208 RPM | 3199 RPM | 中载平衡 |
| `210` | 38 | 3776 RPM | 3809 RPM | 中高载 |
| `235` | 43 | 4321 RPM | 4312 RPM | 高载强冷 |
| `255` | 47 | 4687 RPM | 4707 RPM | 满速（与 `mode=0 MAX` 一致） |

### 2. 默认曲线（AC 插电，修改 `/etc/omen-hardware.json` 重启即生效）

- **CPU（i7-12800HX，`ema_up=0.35 / down=0.12`，`3°C` 滞回）**：`58°C(100) → 70°C(125) → 80°C(170) → 87°C(215) → 92°C(240) → 96°C(255)`
- **GPU（RTX 3080 Ti，`ema_up=0.65 / down=0.18`，`3°C` 滞回）**：`52°C(100) → 62°C(125) → 70°C(165) → 75°C(205) → 80°C(235) → 83°C(255)`

### 3. 四套主流温控范式实机横评（同起点 CPU 59°C / GPU 55°C，64 秒 DL/RL 复合负载）

负载顺序：3 秒 16 核 CPU 突刺 → 16 秒 RL 波动交替 → 28 秒 PyTorch FP32 满血 GPU 训练 → 14 秒退温。

| 方案范式 | 28s 满血 GPU 峰值 / 稳态 | 稳态 GPU 功耗 / 频率 | RL 波动变向 | 全程平均转速 | 实测结论 |
|---|---:|---:|---:|---:|---|
| **HP 原厂 BIOS AUTO (`0x30`)** | 83.0°C / 81.1°C（未见顶） | 168.5W / 975 MHz | 0 次 | 2590 RPM | 短负载最静，但 83°C 仍卡 ~3100 RPM，长训压不住 |
| **ThinkPad / NBFC 滞回阶梯表** | 80.0°C / 78.7°C | 164.1W / 953 MHz | 1 次 | 3684 RPM | 听感极稳，但对短时 CPU 突刺较敏感 |
| **Apple / Steam Deck PI + 功耗前馈** | 80.0°C / 78.9°C | 158.3W / 907 MHz | 2 次 | 3666 RPM | 变负载存在 PID 回调 |
| **FanControl / CoolerControl 纯曲线** | 79.0°C / 78.0°C | 165.8W / 963 MHz | 2 次 | 3875 RPM | 压温算力最强，但缺温度滞回锁档 |
| **最终融合版（本仓库默认）** | **~79°C** | **满额功耗无热降频** | **0 次（实测验证）** | **中载降 ~200 RPM** | 融合非对称 EMA 抗毛刺 + 3°C 滞回零抽风 + 83°C 满转压温 |

---

## 硬件范围与安全边界

- **唯一实机验证型号**：HP OMEN by HP Laptop `17-ck1xxx`（主板 **`8A1A`**，i7-12800HX，RTX 3080 Ti Laptop 16GB，BIOS F.14），Ubuntu 24.04.5 LTS，Linux `7.0.0-31` / `7.0.0-44`，NVIDIA `595.91` / `595.99`，`thermald 2.5.6`。
- **实测功耗表现**：开启 `omen_ctgp` 后 GPU 基础墙为 **150W**，Dynamic Boost 最高借电至 **175W**（短载实测 174.65W；持续 PyTorch CUDA 训练下因 CPU 占 25~35W，动态上限约 160~170W；4 年原厂硅脂实态下 4700 RPM 双烤稳态约 **200W** = CPU 55~57W @ 96~97°C + GPU 145W @ 87°C）。不同机器硅脂新旧与进风条件差异明显，不承诺恒定温度。
- **硬性限制**：安装器、服务与内核模块均强制校验 DMI `HP / 8A1A` 与 Linux `7.x`，不提供跳过校验参数；不刷 VBIOS、不超频、不直接写 EC；开启 Secure Boot 时需本机已登记 DKMS MOK 签名密钥（`/var/lib/shim-signed/mok/MOK.der`）。

---

## 安装、调参与卸载

依赖准备（Ubuntu）：

```bash
sudo apt install dkms build-essential linux-headers-$(uname -r) thermald
```

只读检查与离线预览（9 个核心安装文件，不改动系统）：

```bash
git clone https://github.com/Elexs126/omen-linux-gpu-unleash.git
cd omen-linux-gpu-unleash
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install
```

正式安装（会自动备份原文件、禁用旧版 v0.1 拆分服务、编译签名 DKMS 并启用 `omen-hardware.service`）：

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

安全卸载（校验文件未被另行改动后按备份完整回滚）：

```bash
sudo python3 scripts/package.py uninstall
```

---

## 开发测试与许可

```bash
python3 -m unittest discover -s tests -v
python3 scripts/package.py stage /tmp/omen-stage
python3 scripts/check_release.py
```

许可边界：用户态与脚本 `GPL-3.0-or-later`、`hp-wmi-omen` `GPL-2.0-or-later`、`omen-ctgp` `GPL-2.0-only`。详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
