# 控制链与风扇联动

```mermaid
flowchart TD
    T[thermald 温控] <--> P[omen-power-policy CPU边界和EPP]
    N[nvidia-powerd Dynamic Boost] --> CPU[CPU/GPU动态分配]
    P --> CPU
    S[CPU最热核心 + NVIDIA GPU温度] --> F[omen-dual-fan 回差控制]
    F --> H[hp-wmi: 固件自动 / 最大风扇]
    F --> K[omen_ctgp thermal_hold]
    K --> W[HP WMI 0x22 CTGP/PPAB]
    K --> R[AC/电池、休眠、卸载恢复]
```

## CPU

实机跟踪发现thermald后台线程写MSR RAPL PL1，nvidia-powerd另一个线程更新
`scaling_max_freq`。所以CPU服务直接修正thermald的控制器边界，保留其降额区间；
循环只纠正超出用户上界的RAPL值，不把正在温控降额的值强拉回75W。
EPP持续保持balance_performance。初始化解除测试频率限制，Dynamic Boost仍可动态调低CPU频率。

CPU单独上限与GPU单独上限不是一条共享总功耗线，也不意味着CPU实际始终消耗75W。

## GPU模块

限定DMI主板8A1A、thermal policy version1、dstate=1、profile=0x30。
读WMI0x21，复制四个字节，**只改前两个字节**，通过0x22写回并核验。
没有WMI0x1A、任意EC写、GPU电压/频率超频或BIOS刷写。

加载时先保持thermal_hold，温度服务确认后放行；电池/休眠准备/卸载时恢复加载时记录的标志。
模块不将温度传感器读入内核，过温/传感器失败策略由风扇服务负责。

这是小范围实测的固件接口封装，固件返回异常或失败仍可能导致不可预测状态；
软件恢复不是系统崩溃或硬件故障下的保证。

## 新旧风扇程序的关系

`vendor/omen-fan-control/` 是完整本地项目快照，具有GUI、CLI、曲线编辑器、
驱动安装、实验功能、风扇清洁等历史功能。它本身仍保留原工作方式。

系统中保留原 `omen-fan-control.service`，用drop-in替换ExecStart为新双温度守护程序。
旧配置的 `mode=auto` 是交给固件；虽然有curve数组，但这不等于启用了曲线。
新守护程序用两档加回差，配置在 `/etc/omen-dual-fan.json`：

- CPU≥78°C或GPU≥72°C：最大风扇。
- 双温度≤65°C并保持20秒：固件自动。
- GPU>88°C：thermal_hold=1；GPU<78°C：thermal_hold=0。
- 读取失败：最大风扇，暂停cTGP。

**旧GUI的Save Curve不控制新守护程序。** 不要同时运行旧GUI的直接风扇操作、
CLI manual/max/cleaner命令和新守护服务。若需要单独使用旧硬件控制界面，
先停GPU解锁及风扇服务，并理解退出界面后如何恢复服务：

```bash
sudo systemctl stop omen-ctgp omen-fan-control
# 再使用经过理解和确认的旧工具功能，不同时运行多个写入者。
sudo systemctl start omen-fan-control omen-ctgp
```

上述操作会临时失去新守护程序的CPU/GPU联合温度策略，不要在该窗口中进行满载测试。
本包不自动启用清洁反转、禁用BIOS控制或实验机型补丁。

## 失败边界

cTGP服务Requires/BindsTo风扇和CPU策略服务，两者停止时先停止GPU解锁。
显式重启通过PartOf联动。依赖服务意外失败并自动恢复后，cTGP可能保持停止，
需核对状态后手动start；这优于在温度保护缺失时继续解锁。

轮询、固件响应和驱动调度存在延迟。87°C是原厂报告目标，不是绝不越过的硬边界。
模块关闭cTGP后的动态功耗也不保证恰好140W。
