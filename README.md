# Iris · 通用角色与 MMD 资产

Iris 角色资产公开供查看。当前交付为 V33，V32 保留作对照。Core 和 MMD 共用短颈比例、四影响蒙皮与 22 个表情。代码和原始资产采用 [All Rights Reserved](LICENSE) 声明，第三方材料适用各自条款。

## V33 资产

- [Blender 工程](assets/V33/Core/Iris-Production-V33.blend) · [通用 GLB](assets/V33/Core/Iris-Production-V33.glb)
- [MMD 标准版](assets/V33/MMD/standard/Iris-V33.pmx) · [MMD 物理版](assets/V33/MMD/physics/Iris-V33.pmx)
- [Check 动作 GLB](assets/V33/Core/motion/Iris-Check.glb) · [Reach 动作 GLB](assets/V33/Core/motion/Iris-Reach.glb)
- [头发运动比较](assets/V33/MMD/hair-motion-comparison.json) · [物理参数](assets/V33/Core/hair-physics-profile.json)
- [V33 SHA-256](assets/V33/SHA256SUMS) · [V32 SHA-256](assets/V32/SHA256SUMS)

V33 调整头发刚体碰撞组与代理尺寸。使用 MMD Tools 掩码兼容映射后，Check 的新增交集面配对去重数由 9,254 降至 675，Reach 由 6,861 降至 1,513。静止姿态仍有 198 对表面交集。原生 MMD 回放尚未验证。两段 GLB 为 133 帧、30 FPS，包含骨骼和表情动画。GLB 本身不定义运行时刚体，物理参数以 PMX 坐标和单位单独提供。

## Git 与校验

仓库使用 Git SHA-256 对象格式，模型大文件由 Git LFS 管理。克隆后执行 `git lfs pull` 获取完整资产。根目录的 `DELIVERY-SHA256SUMS` 覆盖本分支的 assets 和 source。每个版本另有自己的 SHA-256 清单。

```sh
git rev-parse --show-object-format
gh api repos/xinvxueyuan/iris-3d/hash-algorithm --jq .hash_algorithm
python3 tools/check_delivery_checksums.py
```

前两个命令应输出 `sha256`。最后一个命令可校验完整文件或 Git LFS 指针。CI 使用相同的检查。

## 复建与复核

V33 的 Core 静态资产沿用 V32 几何与 UV。头发运动通过 MMD Tools 解算，使用 `source/core-bone-map.json` 和 `source/core-expressions.json` 转入 Core。工具默认只读，生成文件需显式传入 `--execute`。需要 Blender、MMD Tools 和其依赖。生成运动后用 `tools/bake_core_motion_v33.py` 写入 GLB，再用 `tools/audit_core_motion_glb.py` 回读。

此交付分支包含 V32/V33 资产和复建工具。更早的实验资产保留在本地开发历史中。
