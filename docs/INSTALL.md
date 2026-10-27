# 安装、检查与回滚

## 前提

唯一允许安装的硬件为 HP 主板 **8A1A**、active intel_pstate。
当前发布的DKMS范围为Linux7.x；实机仅验证7.0.0-31-generic。
内核主版本匹配并不意味着每个小版本都已测试。

需要：Python3、systemd/busctl、thermald、正常工作的NVIDIA驱动及
nvidia-smi/nvidia-powerd、DKMS、make、GCC、当前内核头文件。
旧CLI需要click；旧GUI另外需要PyQt6。

Ubuntu上可按自己的发行版与驱动版本准备依赖，例如：

```bash
sudo apt install dkms build-essential linux-headers-$(uname -r) thermald python3-click
# 可选，仅旧GUI需要：
sudo apt install python3-pyqt6
```

NVIDIA驱动和包含nvidia-powerd的包请使用发行版支持的版本，不要照搬本机版本号。
安装器不自动安装依赖，也不处理网络下载。

### Secure Boot

开启Secure Boot时，必须事先拥有**本机**已登记的DKMS签名密钥。
Ubuntu安装器检查 `/var/lib/shim-signed/mok/MOK.der` 对应密钥是否已登记。
每台机器都需要自己的私钥；仓库不含MOK、证书、签名模块或NVIDIA二进制。
如不符合预检，先按发行版流程处理，不要关闭校验或借用他人私钥。

## 只读与离线检查

```bash
python3 scripts/package.py doctor
python3 scripts/package.py stage /tmp/omen-unleash-review
python3 scripts/package.py install
```

`doctor`只读取；`stage`只向指定的空目录复制payload，生成哈希清单；
不加`--apply`的install只打印计划。staging不执行DKMS、systemctl或硬件写入。

## 正式安装

先阅读硬件边界，再显式执行：

```bash
sudo python3 scripts/package.py install --apply --accept-hardware-risk
```

安装器会：

1. 验证主板、内核、工具、NVIDIA访问与Secure Boot。
2. 对已存在的同版本DKMS源码进行哈希比较：不同就拒绝覆盖。
3. 备份将替换的文件、原服务状态、CPU运行时值。
4. 暂停冲突的风扇写入服务，安装完整本地风扇源码及辅助脚本。
5. 安装/复用 `hp-wmi-omen/1.0` 和 `omen-ctgp/1.0`，构建与签名由本机DKMS执行。
6. 检查systemd配置，启动顺序为风扇 → CPU策略 → cTGP。
7. 保存 `/var/lib/omen-linux-gpu-unleash/install-state.json` 和
   `/var/backups/omen-linux-gpu-unleash/<timestamp>/`。

失败时尝试按备份回滚。如果内核不允许卸载占用中的模块或恢复失败，会明确保留记录供人工处理；
不会为了完成安装强制卸载NVIDIA图形栈、重启、刷固件或删除未知文件。

安装器不支持无记录的强制升级。同版本源码不同或已存在本包安装记录时，
先审查/卸载，再安装新版。已有同版本DKMS注册但未为当前内核安装时，需先单独处理该DKMS状态。

## 状态

```bash
sudo python3 scripts/package.py status
systemctl status omen-power-policy omen-fan-control omen-ctgp --no-pager
sudo cat /sys/module/omen_ctgp/parameters/status
nvidia-smi --query-gpu=power.draw,enforced.power.limit,temperature.gpu --format=csv -l 1
```

cTGP服务为oneshot，`active (exited)`正常。期望插电、有效传感器、GPU低于恢复阈值、
profile=30时读到 `gpu=01,01,01,00`。第4字节必须以实际固件读取为准，代码不会硬编码覆盖它。

- `/run/omen-power-policy/status.json`：CPU控制器和RAPL状态。
- `/run/omen-dual-fan/status.json`：双温度、转速、cTGP回差和传感器异常。
- 默认配置：`/etc/omen-power-policy.json`、`/etc/omen-dual-fan.json`。

当前快照的CPU程序限定75/115W与balance_performance；不是任意参数编辑器。
修改这组值需要同步修改、测试代码校验。本包不声称自动满足固定整机瓦数预算。

## 卸载

```bash
sudo python3 scripts/package.py uninstall
```

会拒绝覆盖安装后又被改动的文件，需要先自行保留并审阅这些改动。
成功时恢复原文件和服务启用状态，删除仅由本次新增的DKMS注册，并恢复一次原CPU运行时值。
已有DKMS注册不会被当作本包新建而删除。备份保留。
原服务恢复后可能再次调整运行时参数。CPU/固件状态的恢复不等同于重启后的全系统快照。

## 对已有手动部署机器

本包来自一台已经手动部署的机器。仓库构建/测试不会重新安装或修改这台机器。
如果以后在该机器运行安装器，它会备份手动部署文件；卸载回到手动部署状态，
不会删除本次安装前就存在的hp-wmi或cTGP DKMS注册。
