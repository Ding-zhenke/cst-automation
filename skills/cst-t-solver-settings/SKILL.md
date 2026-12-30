---
name: cst-t-solver-settings
description: CST 时域 T 求解器设置建议。用于瞬态宽带激励、FIT 六面体网格、时间步、稳态终止条件、远场功率检查和 S 参数镜像分组。
---

# CST 时域 T 求解器设置

遵守[完整阅读规则](../README.md#完整阅读规则)。先核对激励、所需频带、端口、监视器和已有设置。工程改动走[所属会话](../cst-sessions/SKILL.md)，运行按[EM 仿真](../cst-simulation/SKILL.md)核对授权。

1. **频带与激励**。宽带任务先检查一次瞬态激励能否覆盖目标频带。新建时按[时域初始化与默认收敛设置](../cst-simulation/references/solver-settings.md#时域-t-求解器默认收敛设置)选择 T 求解器，再用 `set_frequency_range("fmin", "fmax")` 绑定模型频带。已有工程先保留原设置，避免重复初始化。
2. **网格与时间步**。FIT 六面体按[网格与频率](../cst-mesh-frequency/SKILL.md#选择或修改设置)估算高频端电尺寸，检查最小单元、细缝和局部加密。运行慢时结合实际单元数、时间步和总步数判断原因。调整稳定因子或每步输出前查[瞬态时间控制](../cst-simulation/references/solver-settings.md#频域与瞬态时间控制)。
3. **终止条件**。核对 Accuracy 和全频段 All S-Parameters。有远场监视器时同时核对 All Radiated Powers。对长时间振铃检查能量衰减、实际终止原因和频带内 S 参数稳定性。
4. **端口激励**。需要利用镜像减少激励时，按[物理端口映射与原生列表复核](../cst-simulation/references/sparameter-mirror.md)检查模式、极性和相位。获准运行后从日志核对实际激励和终止记录。
