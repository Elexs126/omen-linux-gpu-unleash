# 本地修改、安装快照与上游来源

## 风扇项目

仓库打包时实际找到了原用户工作树，而不是仅从服务目录复制两个文件。
该工作树基于 arfelious/omen-fan-control：

`db3193f2029e7ecb31c2a71a2e03190fa255c90e`（2026-07-28）。

全部17个Git跟踪文件已复制到vendor：GUI、CLI、逻辑库、曲线编辑器、logo、
内核驱动、构建文件、hooks、安装脚本、依赖、README、许可与原始驱动副本。
没有复制它的Git元数据、未跟踪的内核编译产物或私人配置目录。

可直接用Git证实的原工作树差异：

1. Makefile优先使用当前目标内核的platform_profile.h，再回退查找，避免选错头文件。
2. hp-wmi.c的OMEN_MAX_RPM后备值从60改为47（以百RPM为单位）。

这些差异保存在 `patches/local-fan-project.patch`。这里不声称GUI/CLI每一行都是
用户新写的；它们保留在完整项目快照内，版权仍归原作者及贡献者。

安装中的hp-wmi DKMS配置还不同于该工作树，差异保存在
`patches/installed-hp-wmi-dkms.patch`，用于当前Linux7.x的自动构建。
工作树GUI/CLI/逻辑库与当时安装的同名文件哈希一致。

## 本轮整合

`src/`、`systemd/`、`config/`与`kernel/omen-ctgp/`来自最终已部署配置。
`kernel/hp-wmi-omen/`来自实际安装的源代码，而不是尚未应用的profile/timer候选补丁。

CPU/GPU/fan运行时控制逻辑在这次打包时未重新部署到本机。
新增的是通用发布材料：可预览payload的安装/回滚工具、依赖检查、说明、测试和CI。
这些安装路径不是从当前机器执行一次已验证完整安装得到的；本次只做隔离staging测试与构建，
避免再次改动正在运行的硬件策略。

`vendor/local-snapshot.json`记录上游基线和每个风扇快照文件哈希。
本机测量只汇总在README/SAFETY，不上传原始日志、DMI序列号、GPU UUID、进程列表、
用户绝对目录、签名密钥或设备证书。
