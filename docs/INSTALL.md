# 安装、检查与回滚（v0.2.0）

## 前提

- 唯一允许安装的硬件：HP 主板 **`8A1A`**、启用 `intel_pstate`。
- DKMS 限定内核范围：Linux `7.x`（实机已验证 `7.0.0-31-generic` 与 `7.0.0-44-generic`）。
- 依赖：Python 3、`systemd` / `busctl`、`thermald`、`dkms`、`build-essential`、当前内核头文件；独显模式需要已安装的 NVIDIA 驱动（提供 `libnvidia-ml.so.1` 与 `nvidia-powerd`），纯核显模式（存在 `/lib/modprobe.d/blacklist-nvidia.conf`）会自动跳过 NVIDIA 检查。

```bash
sudo apt install dkms build-essential linux-headers-$(uname -r) thermald
```

### Secure Boot

开启 Secure Boot 时，必须事先在本机登记 DKMS MOK 签名密钥（Ubuntu 默认检查 `/var/lib/shim-signed/mok/MOK.der`）。本仓库不含私钥、证书或已签名内核模块，也不会自动关闭 Secure Boot。

## 只读预检与离线审阅

```bash
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install
```

## 正式安装

```bash
sudo python3 scripts/package.py install --apply --accept-hardware-risk
```

安装器会依次执行：
1. 校验主板、内核、依赖、NVML/纯核显状态与 Secure Boot；
2. 校验已有同版本 DKMS 源码哈希（若不同则中止，避免误覆盖）；
3. 备份原有文件、服务状态与当前 CPU 运行时限额至 `/var/backups/omen-linux-gpu-unleash/<timestamp>/`；
4. 停止并禁用旧版 v0.1.0 拆分服务（`omen-fan-control`、`omen-power-policy`、`omen-ctgp`、`omen-auto-fan`）；
5. 安装 `/usr/local/libexec/omen-hardware`、`/etc/omen-hardware.json`、`/etc/systemd/system/omen-hardware.service`、参考快照及两套 DKMS 源码；
6. 若系统缺失 `nvidia-powerd.service` 且本机存在 `nvidia-powerd`，安装优化版模板（纯核显自动跳过 + `LogLevelMax=warning`）；
7. 校验并启用 `omen-hardware.service`。

## 状态查看与自定义曲线

```bash
sudo python3 scripts/package.py status
cat /run/omen-hardware/status.json
systemctl status omen-hardware.service --no-pager
journalctl -u omen-hardware.service -n 40 --no-pager
```

修改风扇曲线、滞回、CTGP 保护或 CPU 功耗：

```bash
sudo nano /etc/omen-hardware.json
sudo systemctl restart omen-hardware.service
```

## 安全卸载

```bash
sudo python3 scripts/package.py uninstall
```

卸载前会校验安装文件哈希（若安装后被手动改动则中止保护），随后安全停止 `omen-hardware.service`（经由 2700 RPM 过渡回退 BIOS AUTO）、卸载 `omen_ctgp`、按备份还原原文件与服务状态并恢复一次 CPU 运行时限额。
