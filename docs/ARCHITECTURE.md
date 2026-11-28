# 架构与控制逻辑（v0.2.0）

```mermaid
flowchart TD
    S_CPU[coretemp 24核最高温] --> EMA_C[非对称 EMA + 3°C 方向滞回]
    S_GPU[进程内 NVML GPU 温度<br/>纯核显/休眠自动跳过] --> EMA_G[非对称 EMA + 3°C 方向滞回]
    EMA_C --> CURVE_C[CPU 分段曲线]
    EMA_G --> CURVE_G[GPU 分段曲线]
    CURVE_C --> MAX[取最大值 + 电池偏移 + 升/降速率限幅]
    CURVE_G --> MAX
    MAX --> PWM[hp-wmi pwm1_enable=1<br/>pwm1 100..255 量化步进写入]
    S_GPU --> HOLD[CTGP 过温防抖<br/>>88°C 持续6s / <78°C 持续4s]
    HOLD --> CTGP[omen_ctgp WMI 0x22<br/>保留 profile=0x30 与第4字节]
    T[thermald 温控] <--> CPU_MGR[CpuPowerManager<br/>PL1 75W / PL2 115W / EPP]
    N[nvidia-powerd Dynamic Boost] --> POWER[CPU/GPU 150~175W 动态分配]
    CPU_MGR --> POWER
```

## 1. 单一服务收敛（`omen-hardware.service`）

v0.1.0 由 `omen-fan-control`、`omen-power-policy`、`omen-ctgp`、`omen-auto-fan` 与 drop-in 拼装而成，存在服务联动复杂与多进程轮询开销。
v0.2.0 将四项职责收拢到单一常驻进程 `/usr/local/libexec/omen-hardware` 与单一配置 `/etc/omen-hardware.json`：

1. **驱动预检**：校验 DMI `HP / 8A1A`，确认已签名 DKMS 版 `hp_wmi` 就绪并暴露可写 `pwm1` / `pwm1_enable`；插电且非纯核显模式下按 `enabled=1 thermal_hold=1` 加载 `omen_ctgp`。
2. **双温控平滑风扇**：
   - CPU 与 GPU 独立采样、独立错误计数（连续失败 3 次才触发满速故障保护，避免单次异常误拉满转）。
   - 非对称 EMA：CPU `up=0.35 / down=0.12` 过滤毫秒级睿频毛刺；GPU `up=0.65 / down=0.18` 兼顾热容响应与平滑降温；触及紧急温线（CPU ≥95°C 或 GPU ≥85°C）立即跳过滤波直通。
   - 3°C 方向滞回（`update_hysteresis_temp`）：升温立刻跟随；降温时若回落未满 3°C 保持锚点温度锁定转速，避免波动负载拉锯；跌破曲线下限时自动释放，保证待机稳落静音底速（`pwm1=100` ≈ 1800 RPM）。
   - 速率限幅与硬件量化写入：每 2 秒最多上升 `35 PWM`、下降 `6 PWM`，仅在映射到 `hp-wmi` 47 档转速桶变化、模式漂移、休眠唤醒或 60 秒保活到期时才触发 WMI 写入。
3. **GPU CTGP 保护**：GPU 持续 `>88°C` 达 `hold_delay_s`（6 秒）写 `thermal_hold=1` 暂时恢复原标志，持续 `<78°C` 达 `resume_delay_s`（4 秒）恢复 `thermal_hold=0`；卸载/关机/休眠/拔电仍由 `omen_ctgp.c` 内核回调兜底。
4. **低开销 CPU 策略**：每 6 秒纯 sysfs 检查 RAPL 与 EPP；仅在启动、`/proc/<pid>/comm` 失效、系统休眠唤醒或每 60 秒审计时才调用 `systemctl` / `busctl` 与 `thermald` 对齐，保留 `thermald` 向下温控降额区间。

## 2. 8A1A 驱动底层的 `pwm1=0` 停转坑与安全退出

实机源码审计与测试发现：`hp-wmi.c` 未把主板 `8A1A` 纳入 `victus_s_thermal_profile_boards`，因此在 `8A1A` 上：

- 进入 `pwm1_enable=1` 后，驱动通过 WMI `0x10` + `0x2E` 打开 120 秒手动转速窗口，并由内核 90 秒 `keep_alive_dwork` 续期。
- 直接写 `pwm1_enable=2` 会取消内核保活，但不会立即终止 EC 的 120 秒手动窗口。
- **绝对不能写 `pwm1=0` 试图恢复自动**：在 `8A1A` 固件上 `0x2E [0,0]` 被解释为手动目标 0 RPM，实测会导致 **Fan2 彻底停转至 0 RPM、Fan1 锁死 1800 RPM 持续 120 秒**（即使高负载也不会提速）。

因此 `omen-hardware` 采用双重安全保证：
- 运行期硬限底 `min_pwm >= 95`（默认 `100`，~1800 RPM），配置校验拒绝更低值；
- `finally` 与 systemd `ExecStopPost` 统一先写安全中速 `pwm1=150`（~2700 RPM）→ `pwm1_enable=1` → `pwm1_enable=2`，确保 120 秒过渡期双风扇始终安全运转直至 EC 自然交还 BIOS AUTO。

## 3. 与 `vendor/omen-fan-control/` 的关系

原开源风扇项目（GUI/CLI/曲线控件）完整保存在 `vendor/omen-fan-control/` 中用于溯源与参考。请勿在 `omen-hardware.service` 运行期间同时使用旧 GUI/CLI 的手动风扇控制功能，以免互相抢占 WMI 状态。
