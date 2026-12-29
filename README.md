# OMEN Linux GPU Unleash

**HP OMEN 17 / 暗影精灵 8 Plus（主板 `8A1A`）的 Linux 散热、功耗释放、双模式切换与算力调优工具箱（v0.3.0）。**

---

## 先说清楚：为什么会有这个仓库？

如果你刚点进仓库或 Release，可能会有点懵：*“怎么又是风扇驱动、又是功耗解锁、又是核显/独显切换、又是无桌面模式、又是 P 核绑核和 IOMMU？这是搞了一套什么莫名其妙的定制系统？”*

**不是定制系统，更不是为了折腾而折腾。** 恰恰相反——这套东西全是我在 Ubuntu 上用游戏本跑深度学习 / 强化学习 / 仿真时，一点一点踩坑摸出来的。**最坑的地方在于：惠普和芯片厂商压根没给 Linux 做完整适配，装完系统后一切表面上“都能用、不报错”，但实际上你的机器一直在暗中锁功耗、压不住散热、掉 PCIe 带宽、把重计算塞给小核。** 很多人（包括最初的我）根本不知道这些缺陷的存在，还以为“Linux 下笔记本性能本来就这么差”。

下面是默认装完 Ubuntu 后最典型、却**不会弹出任何报错**的 **8 个暗坑**，也是本仓库每个模块存在的唯一原因：

| # | 默认装完 Linux 的隐形缺陷（不查根本不知道） | 实际后果 | 本仓库对应的模块 |
|---|---|---|---|
| **1** | **官方 OMEN Gaming Hub 没有 Linux 版，独显 cTGP/PPAB 默认锁着** | Windows 下开“狂暴模式”能跑满 175W（150W + 25W Dynamic Boost），装完 Linux 没官方软件，GPU 默默锁在低功耗墙，花钱买的 175W 根本放不出来 | `kernel/omen-ctgp` + `src/omen-hardware`（插电开启 175W cTGP/PPAB，带 >88°C 过温回退保护） |
| **2** | **主线内核 `hp-wmi` 不开放风扇调速，BIOS 自动温控极度保守，且 `8A1A` 固件有停转坑** | 实测长训 GPU 飙到 83°C 还没见顶，原厂 BIOS 风扇却卡在 ~3100 RPM（最高能到 4700 RPM）导致热降频；而自己乱写 `pwm1=0` 还会触发 `8A1A` 固件 bug，让副风扇直接 **0 RPM 锁死 120 秒** | `kernel/hp-wmi-omen`（实机标定 4700 RPM 上限）+ `src/omen-hardware`（平滑双曲线 + 3°C 滞回不抽风 + 安全退出防停转） |
| **3** | **CPU 功耗墙与 `thermald` 默认保守限流** | Linux 下 `thermald` 与 RAPL/EPP 容易过早压低 CPU 功耗，插电干活放不开；但无脑拉满又会撞 100°C 锯齿掉频 | `src/omen-hardware` 统一协调 CPU `PL1=75W / PL2=115W` 与 `thermald` 上界，保留正常高温保护 |
| **4** | **混合显卡在 Linux 上“带出门费电发烫，切纯核显又满屏报错”** | 平时办公想彻底关独显静音续航，`prime-select` 没快捷入口；切纯核显后 `nvidia-powerd` / `nvidia-persistenced` / `nvidia-cdi-refresh` 还会持续报错或唤醒独显 | `tools/gpu-mode`（CLI + 桌面双图标一键切换 `work` / `eco`）+ 纯核显自动跳过 systemd drop-in |
| **5** | **图形桌面白吃显存，关桌面跑训练又容易触发 RTD3 把 GPU 重锁** | Xorg/GNOME 常驻吃掉大量显存和 GPU 调度；但手动切 TTY 关桌面时，没开持久模式的 GPU 会掉进 RTD3 深度休眠导致功耗/解锁状态重锁，关 GDM 还常把人弹回黑屏 `tty1` | `tools/train-mode.sh`（TTY3 一键 `train-mode` / `desktop-mode` + 持久模式与 PCI `power/control=on` 防重锁）+ `nvidia-persistenced` drop-in |
| **6** | **Intel 12 代+ 大小核把重计算与硬件中断派给慢 77% 的 E 核** | 像 i7-12800HX（8P + 8E），Linux 默认调度和中断会把训练/仿真线程以及 GPU/NVMe 中断丢到低频 E 核，造成莫名掉帧与算力波动 | `tools/pcore-run`（自动从 sysfs 识别 P 核并绑核设线程）+ `irqbalance` 排除 E 核 |
| **7** | **开着 VT-d / IOMMU 时，Linux 默认 DMA 模式让 PCIe 4.0 x16 带宽暴跌 ~62%** | 最隐蔽的坑：BIOS 默认开 VT-d，Linux 不报任何错，但实测 GPU 锁页内存 H2D/D2H 带宽从 **`24.6 GB/s` 暴跌到 `9.4 GB/s`** | `package.py doctor` 自动检测提醒 + GRUB 追加 `iommu=pt`（实测恢复 `24.0–25.9 GB/s`） |
| **8** | **X11 150% 小数缩放 2× 超采样拖垮 3D/仿真，首启编译着色器卡几分钟** | 2K 屏开 150% 缩放时 X11 实际渲染 `5120×2880` 再缩放，白白浪费 GPU/Xorg 算力；Isaac Sim / IsaacLab 首启无预热卡 2~3 分钟且默认帧率易空转 | `tools/gnome-temp-scale`（临时 100% 原生缩放不改 `monitors.xml`）+ 可选 `--with-isaac` 启动器与预热脚本 |

> **一句话定位**：这不是魔改系统，而是一套**按需选用、可审查、可一键无损回滚**的补坑工具箱。
> - **HP OMEN 17 (`8A1A`) 用户**：装默认 `--profile full`，一次性补齐上面所有硬件与系统短板（仅要风扇/功耗可装 `--profile core`）。
> - **其他品牌 Intel + NVIDIA 混合显卡 Linux 笔记本用户**：装 `--profile toolkit`，不装任何 `8A1A` 专属内核驱动，直接用双模式切换、P 核调度、防 RTD3 重锁、临时 100% 缩放与 PCIe/sysctl 调优。
> - **不跑 Isaac Sim / IsaacLab 的用户**：默认不安装 `--with-isaac`，零多余依赖。

*(非惠普官方工具；硬件层 DKMS 与风扇服务仍严格校验 `HP / 8A1A` + Linux `7.x`，绝不会在不支持的主板上乱写硬件。)*

---

## 仓库结构

```text
omen-linux-gpu-unleash/
├── src/omen-hardware                  # [Core] 唯一用户态主程序（双曲线风扇 + NVML + CTGP 保护 + CPU 策略）
├── config/omen-hardware.json          # [Core] 统一硬件与风扇曲线配置
├── kernel/
│   ├── hp-wmi-omen/                   # [Core] 8A1A 可写 PWM 风扇控制 DKMS 驱动（OMEN_MAX_RPM=47）
│   └── omen-ctgp/                     # [Core] 8A1A 限定 AC-only 175W cTGP/PPAB DKMS 模块
├── tools/
│   ├── gpu-mode                       # [Toolkit] 模式切换 #1：满血独显 work <-> 纯核显静音 eco（CLI + GUI）
│   ├── train-mode.sh                  # [Toolkit] 模式切换 #2：TTY 无桌面纯计算 train-mode <-> desktop-mode
│   ├── pcore-run                      # [Toolkit] Intel 大小核自动识别与 P 核绑核/OpenMP 线程启动器
│   └── gnome-temp-scale               # [Toolkit] GNOME X11/Wayland 临时 100% 原生缩放切换（不改 monitors.xml）
├── desktop/ & assets/icons/           # [Toolkit] gpu-mode 桌面启动器与 512×512 自定义图标
├── systemd/
│   ├── omen-hardware.service          # [Core] 统一硬件服务（含 8A1A 安全退出兜底）
│   ├── nvidia-powerd.service          # [Optional] 静默日志 + 纯核显自动跳过模板
│   ├── nvidia-persistenced.service.d/ # [Toolkit] 强制开启 --persistence-mode 防 RTD3 休眠重锁（纯核显安全）
│   ├── nvidia-cdi-refresh.*.d/        # [Toolkit] 纯核显模式下自动跳过 NVIDIA Container Toolkit CDI 刷新
│   └── profile.d/omen-train-mode.sh   # [Toolkit] 登录 Shell（含 TTY3）自动载入 train-mode / desktop-mode
├── tuning/
│   ├── 99-compute-opt.conf            # [Toolkit] 计算 sysctl：vm.swappiness=10 + inotify=524288
│   └── nvidia-kms-suspend.conf        # [Optional] 参考 modprobe：KMS modeset=1 + 休眠显存保留
├── extras/isaac-perf/                 # [Optional --with-isaac] Isaac Sim 6.x / IsaacLab 3.x 性能启动与着色器预热
├── scripts/
│   ├── package.py                     # 模块化 doctor / stage / install / status / uninstall
│   └── check_release.py               # 发布卫生检查（阻断私钥、个人路径、非白名单二进制）
└── tests/                             # 打包回滚、风扇曲线/滞回/功耗策略、模式切换与 P 核工具单元测试
```

---

## 核心特性（v0.3.0）

### 一、HP OMEN `8A1A` 硬件温控与算力释放（Core）

| 模块 | 实现机制 |
|---|---|
| **单一服务收敛** | 1 服务 + 1 程序 + 1 配置取代早期 5 个拆分服务与 drop-in 补丁 |
| **平滑双曲线风扇** | 实机标定 `pwm1_enable=1` + `pwm1`（`100..255` → ~1800..4700 RPM），CPU/GPU 独立非对称 EMA 滤波 + **3°C 方向温度滞回** + 独立分段曲线取 Max + 急升缓降限速 |
| **8A1A 停转坑防护** | 硬限底 `min_pwm >= 95`（默认 `100`）；退出与 `ExecStopPost` 统一先写 `pwm1=150`（~2700 RPM）→ `pwm1_enable=1` → `pwm1_enable=2`，杜绝 `8A1A` 写 `pwm1=0` 引发 Fan2 0 RPM 锁死 120 秒 |
| **进程内 NVML & 纯核显** | 通过 `ctypes` 直连 `libnvidia-ml.so.1`（零 `nvidia-smi` 子进程），稳态 CPU 占用 ~0.5%；独显 D3 休眠或纯核显（`blacklist-nvidia.conf`）自动跳过不唤醒、0 报错 |
| **插电 / 电池自适应** | 拔电电池模式自动将曲线温度点整体 `+5°C`、常规封顶 ~3900 RPM（紧急高温除外） |
| **175W cTGP 与过温保护** | 仅通过 HP WMI `0x20008 / 0x22` 开关 cTGP/PPAB，保留 dstate/第 4 字节与 `profile=0x30`；GPU 持续 `>88°C` 满 6s 暂停解锁，`<78°C` 满 4s 恢复；拔电/休眠/卸载由内核模块恢复原标志 |
| **CPU 功耗策略** | 默认 `PL1=75W / PL2=115W`、`EPP=balance_performance`，与 `thermald` 对齐上界并保留向下温控降频；纯 `/proc` 检测 PID 避免高频 D-Bus 轮询 |

### 二、双重模式一键切换（Toolkit，跨机型通用）

| 模式切换 | 命令 / 入口 | 解决的痛点与机制 |
|---|---|---|
| **模式切换 #1：独显工作 ↔ 纯核显省电** | `gpu-mode status`<br>`gpu-mode eco [--reboot\|--gui]`<br>`gpu-mode work [--reboot\|--gui]`<br>`gpu-mode on-demand`<br>（附 2 枚自定义 512×512 桌面图标） | 一键在纯核显静音续航（彻底关闭独显）与纯独显满血 175W 间切换；GUI 点击自动适配 `sudo` / `pkexec` 图形授权弹窗；配合 `nvidia-cdi-refresh` 与 `nvidia-persistenced` 的纯核显 drop-in，`eco` 模式下 0 报错、0 唤醒；`status` 实时显示 GPU 功耗/温控/`omen_ctgp`/持久模式与可选 `gpu_unlock` 状态。 |
| **模式切换 #2：TTY 无桌面极限训练 ↔ 图形桌面** | 切 `Ctrl+Alt+F3` 后执行：<br>`train-mode`<br>训练完执行：<br>`desktop-mode` | 关闭 `display-manager` 彻底释放 Xorg/GNOME 占用的显存与 GPU 周期；内置桌面防误触保护、两次 `chvt` 防焦点跳回空白 `tty1`；**自动拉起 `nvidia-persistenced` 并临时锁定 PCI `power/control=on`（退回桌面时还原），杜绝关桌面触发 RTD3 D3cold 导致 GPU 重锁**；自动按物理 P 核数导出 CUDA/Warp/Triton/TorchInductor/OpenMP 环境变量，纯 ASCII 英文输出防 Linux TTY 中文乱码。 |

### 三、CPU / GPU / PCIe 系统级算力调优（Toolkit + 手动核对）

| 调优项 | 机制与实测收益 |
|---|---|
| **`pcore-run`（自动 P 核调度）** | 自动读取 `/sys/devices/cpu_core/cpus`（如 i7-12800HX 的 `0-15`）与拓扑物理核数（`8`），通过 `taskset` 避开慢 77% 的 E 核并自动设置 `OMP/MKL/OPENBLAS_NUM_THREADS`；在非大小核 CPU 上自动无感透传。`pcore-run --info` 可一键输出推荐的 `irqbalance` 排除列表。 |
| **`nvidia-persistenced` 持久模式** | `systemd/nvidia-persistenced.service.d/99-persistence-mode.conf` 开启 `--persistence-mode`（纯核显模式自动跳过），消除冷启/切 TTY 时 GPU 状态重置与 RTD3 重锁。 |
| **`gnome-temp-scale`（临时 100% 缩放）** | 通过 GNOME `Mutter.DisplayConfig` `method=1` 临时将 150% X11 小数缩放切回原生 100%（消除 Xorg 2× 超采样合成开销），不覆写 `monitors.xml`，多屏自动跳过。 |
| **计算 `sysctl`（`99-compute-opt.conf`）** | `vm.swappiness=10` 减少训练/仿真内存换出；`fs.inotify.max_user_watches=524288` 适配大型代码库与仿真项目。 |
| **GRUB `iommu=pt`（强烈建议手动开启）** | 开启 Intel VT-d / AMD-Vi 的 Linux 笔记本在默认 DMA-FQ 模式下，PCIe 4.0 x16 锁页带宽会断崖暴跌 **~62%**（`24.6 → 9.4 GB/s`）；追加 `iommu=pt` 实测恢复至 **H2D `24.01 GB/s` / D2H `25.86 GB/s`**。 |
| **`irqbalance` 排除 E 核（强烈建议）** | 在 `/etc/default/irqbalance` 设置 `IRQBALANCE_BANNED_CPULIST="<E核范围>"`（如 i7-12800HX 为 `16-23`），阻止 GPU/NVMe 中断漂移至 E 核。 |

### 四、可选仿真 / RL 训练启动套件（`--with-isaac`）

零修改 Isaac Sim / IsaacLab 官方源码，通过外部包装脚本释放全部性能：
- `isaac-sim-fast`：启动前临时切 100% 原生缩放 + 1.35 字体（多实例文件锁 + 崩溃自愈恢复）、自动绑 P 核、PRIME Offload、关 Telemetry、默认 60 Hz 限帧防 CPU 空转、按需 `--mode full|fabric|newton|base` 与 `--with-ros`。
- `isaac-lab-fast`：自动绑 P 核 + 4 GB CUDA/Warp/Triton/TorchInductor 持久化缓存，支持 `--offline` 适配 TTY3 无桌面离线训练。
- `isaac-sim-warmup`：驱动升级后一次性静默预热着色器，直接写入 `~/.cache/ov/shaders/nv_shadercache`（修复官方 `--portable` 路径错位问题）。

---

## 安装、预览与卸载

### 1. 准备依赖（Ubuntu）

```bash
# 仅安装通用工具集 (--profile toolkit)
sudo apt install nvidia-prime zenity irqbalance

# HP OMEN 8A1A 完整安装 (--profile full / core) 还需 DKMS 与 thermald
sudo apt install dkms build-essential linux-headers-$(uname -r) thermald
```

### 2. 只读体检与离线预览（不改动系统）

```bash
git clone https://github.com/Elexs126/omen-linux-gpu-unleash.git
cd omen-linux-gpu-unleash

# 检查硬件/依赖，并输出 iommu=pt、irqbalance、持久模式等调优建议
python3 scripts/package.py doctor                    # HP OMEN 8A1A 完整体检
python3 scripts/package.py doctor --profile toolkit  # 非 8A1A 通用笔记本体检

# 离线演练查看全部将落盘的文件与哈希
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install
```

### 3. 正式安装（按机型选择 Profile）

```bash
# A) HP OMEN 17-ck1 (8A1A) 完整安装：核心温控/175W CTGP/DKMS + 双模式切换 + 系统调优
sudo python3 scripts/package.py install --apply --accept-hardware-risk

#    如需同时安装 Isaac Sim / IsaacLab 加速启动器，追加 --with-isaac：
sudo python3 scripts/package.py install --apply --accept-hardware-risk --with-isaac

# B) 任意其他 Intel + NVIDIA 混合显卡 Linux 笔记本（不装 8A1A DKMS/风扇服务）
sudo python3 scripts/package.py install --apply --profile toolkit
#    （可选追加 --with-isaac）

# C) 仅安装 HP OMEN 8A1A 极简核心 9 文件（同 v0.2.0）
sudo python3 scripts/package.py install --apply --accept-hardware-risk --profile core
```

查看运行状态：

```bash
sudo python3 scripts/package.py status
```

### 4. 安全卸载（校验文件哈希后按备份完整回滚）

```bash
sudo python3 scripts/package.py uninstall
```

---

## 推荐手动系统调优（安装器不自动改 GRUB / `/etc/fstab`）

```bash
# 1. GRUB 追加 iommu=pt（恢复 PCIe 4.0 x16 满血 ~25 GB/s DMA 带宽）
#    编辑 /etc/default/grub，在 GRUB_CMDLINE_LINUX_DEFAULT 中加入 iommu=pt 后执行：
sudo update-grub

# 2. Intel 大小核启用 irqbalance 并排除 E 核（先用 pcore-run --info 查看你的 E 核范围）
pcore-run --info
sudo apt install -y irqbalance
ECORES="$(pcore-run --print-ecores)"
if [ -n "$ECORES" ]; then
  sudo sed -i "s/^#\?IRQBALANCE_BANNED_CPULIST=.*/IRQBALANCE_BANNED_CPULIST=\"${ECORES}\"/" /etc/default/irqbalance
  sudo systemctl enable --now irqbalance
fi

# 3. 可选：启用 NVIDIA 休眠显存保留（参考 tuning/nvidia-kms-suspend.conf）
# sudo install -m 0644 tuning/nvidia-kms-suspend.conf /etc/modprobe.d/nvidia-graphics-drivers-kms.conf

# 4. 可选：给 /home 分区在 /etc/fstab 中增加 noatime 减少 NVMe 写入发热（保留本机原 UUID）
```

> **关于第三方 `gpu_unlock` 兼容性**：如你在本机自行安装了第三方 `gpu-unlock-dkms`（并在 GRUB 配置了 `gpu_unlock.targets=all`），本套件的 `nvidia-persistenced` 持久模式、`train-mode` PCI `power/control=on` 防 RTD3 保护与 `gpu-mode status` 均已天然协同兼容；本仓库不内置也不分发任何第三方固件或闭源二进制。

---

## 日常使用速查

```bash
# 显卡工作/省电模式切换（桌面应用菜单亦提供 2 枚快捷图标）
gpu-mode status
sudo gpu-mode eco --reboot          # 切纯核显省电静音
sudo gpu-mode work --reboot         # 切回满血独显

# TTY3 无桌面极限训练（先保存桌面，按 Ctrl+Alt+F3 登录终端）
train-mode                          # 关桌面、防 RTD3 重锁、自动导出 CUDA/OMP 环境
pcore-run python train.py           # 任意脚本自动绑 P 核运行
desktop-mode                        # 训练结束重启图形登录屏

# 桌面临时 100% 原生缩放 & 实时硬件状态
gnome-temp-scale status
cat /run/omen-hardware/status.json
sudo nano /etc/omen-hardware.json && sudo systemctl restart omen-hardware.service
```

---

## 8A1A 实机标定与实测基准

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

### 4. 最新驱动 & PCIe 带宽实测验证（Kernel `7.0.0-44` / `7.0.0-56`，NVIDIA `620.73` / `620.85-open`）

- **175W 持续温控稳态（64s DL/RL 混合，NVIDIA 620.xx vs 595.xx）**：28s 持续训练稳态功耗从 `165.8W → 174.3W`（`+5.13%`），稳态频率 `963 → 1043 MHz`（`+80 MHz`），稳态温度 `79.3°C`（峰值 `80.0°C`），热节流 `0 s`，NVML 功耗毛刺 `0 次`。
- **PyTorch `8192×8192` 持续 175W 算力**：BF16 `76.2 TFLOPS` / FP16 `71.8 TFLOPS` / TF32 `35.6 TFLOPS` / FP32 `14.9 TFLOPS`。
- **GRUB `iommu=pt` 锁页 PCIe 4.0 x16 带宽**：实测 H2D **`24.01 GB/s`** / D2H **`25.86 GB/s`**（相比默认 DMA-FQ 的 `~9.4 GB/s` 恢复完整 PCIe 带宽）。

---

## 硬件范围与安全边界

- **Core（`--profile full / core`）唯一实机验证型号**：HP OMEN by HP Laptop `17-ck1xxx`（主板 **`8A1A`**，i7-12800HX，RTX 3080 Ti Laptop 16GB，BIOS F.14），Ubuntu 24.04.5 LTS，Linux `7.0.0-31` / `7.0.0-44` / `7.0.0-56`，NVIDIA `595.xx` / `620.85.02-open`，`thermald 2.5.6`。
- **Toolkit（`--profile toolkit`）适用范围**：任意运行 Ubuntu/Linux 的 Intel + NVIDIA 混合显卡笔记本（`gpu-mode`、`train-mode`、`pcore-run`、`gnome-temp-scale`、`nvidia-persistenced` 与计算 `sysctl` 均不依赖特定主板）。
- **硬性限制**：Core 安装器、服务与内核模块强制校验 DMI `HP / 8A1A` 与 Linux `7.x`，不提供跳过校验参数；不刷 VBIOS、不超频、不直接写 EC；开启 Secure Boot 时需本机已登记 DKMS MOK 签名密钥（`/var/lib/shim-signed/mok/MOK.der`）。

---

## 开发测试与许可

```bash
python3 -m unittest discover -s tests -v
python3 scripts/package.py stage /tmp/omen-stage-full
python3 scripts/package.py stage /tmp/omen-stage-toolkit --profile toolkit --with-isaac
python3 scripts/check_release.py
```

许可边界：用户态脚本与工具 `GPL-3.0-or-later`、`hp-wmi-omen` `GPL-2.0-or-later`、`omen-ctgp` `GPL-2.0-only`。详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
