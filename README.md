# Iris · 通用角色与 MMD 资产

Iris 角色资产公开供查看。V68 提供光头身体候选，V69 和 V70 提供局部修正，V71 与 V73 提供头部与眼部实验候选，V74 改进头颈连接，V75 提供腕部连接候选。Core 和 MMD 共用短颈比例、四影响蒙皮与 22 个表情。代码和原始资产采用 [All Rights Reserved](LICENSE) 声明，第三方材料适用各自条款。

## V75 腕部连接实验候选

[Core 正视](assets/V75/core-front.png) · [Core 扭转](assets/V75/core-twist.png) · [MMD 斜视](assets/V75/pmx-quarter.png) · [基线](assets/V75/baseline-pmx-quarter.png)

[腕部补丁](assets/V75/wrist-patch.npz) · [几何审计](assets/V75/fit.json) · [动作审计](assets/V75/pmx-standard-motion.json) · [格式验证](assets/V75/validation.json) · [SHA-256](assets/V75/SHA256SUMS)

腕部近端拟合前臂，接触区混合蒙皮并局部匹配肤色。PMX 腕部细分两级，Core 保留手指的双四元数蒙皮。映射骨骼线性测试中，组合动作的腕部相对位移差 95 分位由约 6.5 mm 降至约 2.1 mm。GLB 验证为 0 错误、0 警告，标准和物理 PMX 均通过内存回读。局部仍有细小暗缝和褶皱，原生 MMD 回放尚未验证。

补丁与 V74 头部补丁配合，应用于 V68。以下命令默认检查，添加 `--execute` 写入新文件。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/apply_eye_patch_blend.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --patch assets/V74/head-patch.npz --wrist-patch assets/V75/wrist-patch.npz --output Iris-V75.blend
python tools/apply_eye_patch_glb.py --source assets/V68/Core/Iris-Bare-Head-V68.glb --patch assets/V74/head-patch.npz --wrist-patch assets/V75/wrist-patch.npz --output Iris-V75.glb
python tools/apply_eye_patch_pmx.py --source assets/V68/MMD/standard/Iris-V68.pmx --parser $env:PMX_PARSER --patch assets/V74/head-patch.npz --wrist-patch assets/V75/wrist-patch.npz --expressions source/core-expressions.json --output Iris-V75.pmx
```

物理版使用 `assets/V68/MMD/physics/Iris-V68.pmx`。PMX 输出仍引用所需贴图，腕部肤色贴图写入输出目录。预览使用 Blender 光照。

## V74 头颈连接实验候选

[Core 斜视](assets/V74/core-neck-quarter.png) · [Core 侧视](assets/V74/core-neck-side.png) · [Core 后视](assets/V74/core-neck-rear.png) · [MMD 斜视](assets/V74/pmx-neck-quarter.png) · [全身](assets/V74/core-body-quarter.png)

[V73 Core 对照](assets/V74/baseline-core-quarter.png) · [V73 MMD 对照](assets/V74/baseline-pmx-quarter.png) · [连接与 UV](assets/V74/neck-boundary.json) · [动作审计](assets/V74/neck-motion.json) · [格式验证](assets/V74/validation.json) · [SHA-256](assets/V74/SHA256SUMS)

V74 将头部边缘拟合到身体表面，匹配接触区蒙皮与肤色。Core 隐藏旧颈部模块，MMD 使用同一独立身体。补丁包含 V73 的头部重建，直接应用于 V68。生成过程还拆分了头后方的圆柱 UV 接缝。

Blender 骨骼测试中，接触区相对位移差的 95 分位在转头、颈弯、抬肩和组合动作下分别由 2.893、4.644、1.373、3.670 mm 降至 0.610、0.537、0.032、0.648 mm。颈部边缘 2,108 个采样均位于身体内。头皮 26,164 个三角面无跨 UV 接缝或退化 UV。表面法线审计仍有 42 个三角面与平均顶点法线方向相反，局部光照需要继续检查。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/fit_neck_interface.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --patch assets/V73/head-patch.npz --output Iris-neck-V74.npz --match-weights --smooth-contact --match-contact --seal-rim --split-uv --compact-vertices
```

以上命令仅检查。添加 `--execute` 才写入新补丁。应用到 Core 和 MMD 的命令如下，添加 `--execute` 写入新文件。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/apply_eye_patch_blend.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --patch assets/V74/head-patch.npz --output Iris-V74.blend
python tools/apply_eye_patch_glb.py --source assets/V68/Core/Iris-Bare-Head-V68.glb --patch assets/V74/head-patch.npz --output Iris-V74.glb
python tools/apply_eye_patch_pmx.py --source assets/V68/MMD/standard/Iris-V68.pmx --parser $env:PMX_PARSER --patch assets/V74/head-patch.npz --expressions source/core-expressions.json --output Iris-V74.pmx
```

物理版使用 `assets/V68/MMD/physics/Iris-V68.pmx`。预览使用 Blender 光照，MMD 图由实际 PMX 转换结果渲染。原生 MMD 回放、极端动作和完整物理模拟仍需验证。头部与身体保持独立网格，接触区仍可能出现细微接缝。

## V73 解剖头部实验候选

[全身](assets/V73/body-quarter.png) · [斜视](assets/V73/quarter-open.png) · [侧视](assets/V73/side-open.png) · [半闭眼](assets/V73/front-half.png) · [闭眼](assets/V73/quarter-closed.png) · [单眼闭合与视线](assets/V73/quarter-wink-gaze.png)

[补丁](assets/V73/head-patch.npz) · [表面审计](assets/V73/surface-audit.json) · [格式验证](assets/V73/validation.json) · [SHA-256](assets/V73/SHA256SUMS)

V73 使用固定版本的 [MakeHuman CC0 参考](source/makehuman-reference.json) 重建光头，调整后脑深度、颅顶宽度、头颈过渡、眉毛与嘴部。眼眶切口连接独立眼睑环，眨眼时眼球保持固定。补丁包含 V71 的基础修正，直接应用于 V68。

以下命令默认仅检查。添加 `--execute` 写入新文件。PMX 需要 MMD Tools 的解析器，原有贴图继续引用 V68 目录。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/apply_eye_patch_blend.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --patch assets/V73/head-patch.npz --output Iris-V73.blend
python tools/apply_eye_patch_glb.py --source assets/V68/Core/Iris-Bare-Head-V68.glb --patch assets/V73/head-patch.npz --output Iris-V73.glb
python tools/apply_eye_patch_pmx.py --source assets/V68/MMD/standard/Iris-V68.pmx --parser $env:PMX_PARSER --patch assets/V73/head-patch.npz --expressions source/core-expressions.json --output Iris-V73.pmx
```

物理版使用 `assets/V68/MMD/physics/Iris-V68.pmx`。生成器为 `tools/build_anatomical_head.py`。表面审计覆盖表情端点，组合表情和极端动作仍需复核。预览来自 Blender 光照，头颈接缝与眼睑外观仍有改进空间。原生 MMD 回放尚未验证。

## V71 头部与眼部实验候选

[斜视](assets/V71/quarter-open.png) · [侧视](assets/V71/side-open.png) · [半闭眼](assets/V71/front-half.png) · [闭眼](assets/V71/quarter-closed.png) · [单眼闭合与视线](assets/V71/quarter-wink-gaze.png)

[补丁](assets/V71/head-patch.npz) · [表面审计](assets/V71/surface-audit.json) · [格式验证](assets/V71/validation.json) · [SHA-256](assets/V71/SHA256SUMS)

候选缩短颅顶、延长下脸，调整眼眶与耳廓，重建眼白、睫毛边缘和虹膜，并加入面部贴图与唇部细节。补丁基于原始 V68，已包含 V69 头皮修正。请勿叠加 V69 或 V70。

Core 和 MMD 可分别生成新文件。以下命令默认仅检查，添加 `--execute` 才写入新文件。Blender 命令需在 `--` 后添加该参数。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/apply_eye_patch_blend.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --patch assets/V71/head-patch.npz --output Iris-V71.blend
python tools/apply_eye_patch_glb.py --source assets/V68/Core/Iris-Bare-Head-V68.glb --patch assets/V71/head-patch.npz --output Iris-V71.glb
python tools/apply_eye_patch_pmx.py --source assets/V68/MMD/standard/Iris-V68.pmx --parser $env:PMX_PARSER --patch assets/V71/head-patch.npz --expressions source/core-expressions.json --output Iris-V71.pmx
```

`PMX_PARSER` 指向 MMD Tools 的 `core/pmx/__init__.py`。物理版使用 `assets/V68/MMD/physics/Iris-V68.pmx` 作为输入。PMX 写入两张新贴图，原贴图继续引用 V68 目录。

重建补丁可使用 [MakeHuman 参考记录](source/makehuman-reference.json) 中固定版本的 OBJ。生成器会核验其 SHA-256。

```powershell
blender -b --factory-startup --python-exit-code 1 --python tools/prototype_lid_grid.py -- --source assets/V68/Core/Iris-Bare-Head-V68.blend --reference makehuman-base.obj --scalp-patch assets/V69/scalp-patch.npz --compact-vault --lower-face --lips --ears --patch-output Iris-head-rebuilt.npz --execute
```

GLB 验证为 0 错误、0 警告。两种 PMX 完成内存读写回环，表情偏移保持一致。表面审计未发现新增翻转。眼眶局部起伏、侧视眼球和头颈接缝仍需修整，原生 MMD 回放尚未验证。预览来自 Blender。

## V70 眼眶局部修正

[补丁与说明](assets/V70/README.txt) · [修正前](assets/V70/before-quarter.png) · [修正后](assets/V70/after-quarter.png) · [报告](assets/V70/report.json) · [SHA-256](assets/V70/SHA256SUMS)

补丁基于 V68，独立于 V69。局部最大位移 3 mm，22 个表情的受影响三角形均未发生翻转。Core GLB 和 MMD 标准版、物理版均通过补丁位置匹配检查。原始眼部组件与闭眼表情仍有缺陷，修正幅度有限。

## V69 光头局部修正

[补丁与说明](assets/V69/README.txt) · [补丁](assets/V69/scalp-patch.npz) · [SHA-256](assets/V69/SHA256SUMS)

补丁针对 V68 的头皮过渡区域，最大位移为 2 mm。固定拓扑审计中，超过 30° 的折边从 50 条降至 5 条，未发现三角形翻转。最大残留折角约 139°，仍需检查眼角附近。补丁保留表情位移和 UV。V68 原文件保持不变。

## V68 光头候选

- [全身斜视](assets/V68/Core/preview/quarter.png) · [正面](assets/V68/Core/preview/front.png) · [侧面](assets/V68/Core/preview/side.png)
- [Blender 工程](assets/V68/Core/Iris-Bare-Head-V68.blend) · [通用 GLB](assets/V68/Core/Iris-Bare-Head-V68.glb)
- [Check](assets/V68/Core/motion/Iris-Check.glb) · [Reach](assets/V68/Core/motion/Iris-Reach.glb)
- [MMD 标准版](assets/V68/MMD/standard/Iris-V68.pmx) · [MMD 物理版](assets/V68/MMD/physics/Iris-V68.pmx) · [SHA-256](assets/V68/SHA256SUMS)

移除了头发、碎发、花饰和发带。头顶重新建面，降低颅顶高度并调整顶部曲率。眉毛重新贴合额头，保留 22 个表情。身体采用重新适配的 MakeHuman 基础网格，来源与许可见 [CC0 来源记录](assets/V68/Core/makehuman-reference.json)。

静态与两份动作 GLB 的验证器均为 0 错误、0 警告。MMD Tools 完成两段各 133 帧的有限值检查。眼睑、眉毛和面颊仍需在实际渲染器中复核，衣物穿透和原生 MMD 回放尚未完全验证。预览图使用简化光照。

## V40 独立身体候选

- [Core Blender 工程](assets/V40/Core/Iris-Body-Candidate-V40.blend) · [Core GLB](assets/V40/Core/Iris-Body-Candidate-V40.glb)
- [Check 动作](assets/V40/Core/motion/Iris-Check.glb) · [Reach 动作](assets/V40/Core/motion/Iris-Reach.glb)
- [MMD 完整标准版](assets/V40/MMD/standard/Iris-V40.pmx) · [MMD 完整物理版](assets/V40/MMD/physics/Iris-V40.pmx)
- MMD 分体标准版包括[人物主体](assets/V40/MMD/modules/body/Iris-body-V40.pmx)、[衣物](assets/V40/MMD/modules/outfit/Iris-outfit-V40.pmx)和[配饰与头发](assets/V40/MMD/modules/accessories/Iris-accessories-V40.pmx)。各模块保留同一骨架，可分别加载相同 VMD。
- [身体预览](assets/V40/Core/preview/body-quarter.png) · [穿衣预览](assets/V40/Core/preview/dressed-quarter.png) · [屈膝预览](assets/V40/Core/preview/crouch.png) · [V40 SHA-256](assets/V40/SHA256SUMS)

Core 的 `Module_Body_Anatomy` 独立于衣物和配饰模块。新增身体含 33,426 顶点、33,424 个四边面、两套 UV 和最多四个骨骼影响。MMD 完整版与分体版使用同一身体几何和权重，面部沿用 V39 展开。分体版无刚体模拟，发丝和裙摆物理请使用完整物理版。

身体形态根据现有骨架与服装推定。UV 各向异性 p95 约 1.24，静态及两份动作 GLB 均为 0 错误、0 警告。较宽的权重过渡改善了中等幅度动作的局部拉伸，极端屈膝时压缩区域仍较大。衣物表面交叉仍存在，颈部和手腕与原皮肤模块采用重叠连接。请结合[贴合报告](assets/V40/Core/rest-fit-report.json)和[动作审计](assets/V40/Core/joint-strain-stress.json)评估搭配与动作。原生 MMD 回放尚未验证。

## V39 资产

- [Core Blender 工程](assets/V38/Core/Iris-Production-V38.blend) · [Core GLB](assets/V38/Core/Iris-Production-V38.glb) · [Core 版本与哈希](assets/V39/Core/reference.json)
- [MMD 标准版](assets/V39/MMD/standard/Iris-V39.pmx) · [MMD 物理版](assets/V39/MMD/physics/Iris-V39.pmx)
- [头部四视角对照](assets/V39/MMD/preview/candidate-quarter.png) · [展开报告](assets/V39/MMD/head-unwrap-report.json) · [烘焙报告](assets/V39/MMD/head-atlas-report.json) · [V39 SHA-256](assets/V39/SHA256SUMS)

V39 为 MMD 头部建立后脑接缝并重新展开 6,720 个三角形，使用原贴图重烘焙 2048² 色彩图。UV 各向异性 p95 从 37.53 降至 1.16，2048² 纹理中心采样未发现重叠。新增 59 个接缝顶点，几何、蒙皮、表情及物理参数已核对。Core 沿用 V38，原头部 UV 的各向异性 p90 约 1.37。

四视角简化 Blender 渲染的亮度 SSIM 均高于 0.9998。MMD Tools 的 Check 和 Reach 各模拟 133 帧，裙腿采样交叉为 0。原生 MMD 回放尚未验证。重烘焙误差和 UV 指标详见报告。

## V38 资产

- [Blender 工程](assets/V38/Core/Iris-Production-V38.blend) · [通用 GLB](assets/V38/Core/Iris-Production-V38.glb)
- [Check 动作](assets/V38/Core/motion/Iris-Check.glb) · [Reach 动作](assets/V38/Core/motion/Iris-Reach.glb)
- [MMD 标准版](assets/V38/MMD/standard/Iris-V38.pmx) · [MMD 物理版](assets/V38/MMD/physics/Iris-V38.pmx)
- [Core 手部对照](assets/V38/Core/preview/candidate-hand.png) · [MMD 手部对照](assets/V38/MMD/preview/candidate-hand.png) · [V38 SHA-256](assets/V38/SHA256SUMS)

V38 为皮肤增加独立微表面 UV、1024² 法线和粗糙度贴图，并局部修正手掌色彩。微表面参数为艺术估计，尚未经真实皮肤扫描校准。Core 原有几何、蒙皮和表情保持一致。三个 GLB 均为 0 错误、0 警告。

MMD 的颈部和手部 UV 从 Core 重新投射，修复目标区域的退化 UV。面部保留原映射，头皮和后颈仍有拉伸。PMX 含 66,154 顶点，使用 4 字节顶点索引。MMD Tools 的物理重复运行存在波动，裙腿采样交叉为 0。原生 MMD 回放尚未验证。预览使用 Blender 简化光照。

## V37 资产

- [Blender 工程](assets/V37/Core/Iris-Production-V37.blend) · [通用 GLB](assets/V37/Core/Iris-Production-V37.glb)
- [Check 动作](assets/V37/Core/motion/Iris-Check.glb) · [Reach 动作](assets/V37/Core/motion/Iris-Reach.glb)
- [MMD 标准版](assets/V37/MMD/standard/Iris-V37.pmx) · [MMD 物理版](assets/V37/MMD/physics/Iris-V37.pmx)
- [Core 上衣近景](assets/V37/Core/preview/candidate-blouse.png) · [Core 裙摆近景](assets/V37/Core/preview/candidate-skirt.png) · [MMD 裙摆对照](assets/V37/MMD/preview/candidate-skirt.png)
- [Core 材质审计](assets/V37/Core/pbr-audit.json) · [MMD UV 核对](assets/V37/MMD/physics-uv-parity.json) · [V37 SHA-256](assets/V37/SHA256SUMS)

V37 为上衣、袖片、裙片和衬里增加织物法线与空间粗糙度贴图，使用独立的 `UV_Cloth_Weave`。原有几何、UV、蒙皮及表情保留。织纹和粗糙度为程序生成的艺术估计。三份 GLB 均为 0 错误、0 警告。

MMD 衣物 UV 从 Core 表面投射并在接缝处拆分顶点。原来 17,368 个单点 UV 三角形中，17,344 个现有有效 UV，剩余 24 个对应原始接近零面积的袖片三角形。其余衣物 UV 也重新对应 Core 纹理。MMD 使用带轻微织纹的漫反射贴图，预览采用 Blender 简化光照。顶点位置、权重、表情及刚体关节均已核对。

MMD Tools 的 Check / Reach 各 133 帧模拟结果与 V36 逐帧一致。原生 MMD 回放仍未验证。图像对照指标见 [Core](reports/cloth-render-core-v37.json) 和 [MMD](reports/cloth-render-mmd-v37.json)，这些指标描述变化幅度。

## V36 资产

- [Blender 工程](assets/V36/Core/Iris-Production-V36.blend) · [通用 GLB](assets/V36/Core/Iris-Production-V36.glb)
- [Check 动作 GLB](assets/V36/Core/motion/Iris-Check.glb) · [Reach 动作 GLB](assets/V36/Core/motion/Iris-Reach.glb)
- [MMD 标准版](assets/V36/MMD/standard/Iris-V36.pmx) · [MMD 物理版](assets/V36/MMD/physics/Iris-V36.pmx)
- [Core 斜后预览](assets/V36/Core/preview/V36-wide.png) · [Core 近景](assets/V36/Core/preview/V36-close.png) · [MMD 材质对照](assets/V36/MMD/preview/candidate.png)
- [发丝法线](assets/V36/Core/textures/hair-fiber-normal.png) · [UV 密度审计](assets/V36/Core/source-uv-density.json) · [材质审计](assets/V36/Core/pbr-audit.json) · [V36 SHA-256](assets/V36/SHA256SUMS)

V36 为主体长发增加独立的发丝 UV 和方向性法线，原有 UV、几何、权重与表情保留。Blender 中原有法线图改为 Non-Color 读取。新法线贴图的倾角中位数约 2.03°，95 分位约 6.10°。该纹理由程序生成，属于艺术估计。

MMD 的 Hair_4 使用从原漫反射贴图重采样并加入轻微纵向细节的贴图。原图为 512×1024，新图为 2048×4096。MMD 标准版与物理版的几何、骨骼、表情、权重和物理参数已与 V34 核对一致。MMD 预览采用 Blender 简化光照，原生 MMD 回放仍未验证。

三个 V36 GLB 的验证结果均为 0 错误、0 警告。Check 和 Reach 的 MMD Tools 模拟分别保留 444 和 351 对新增表面交叉，逐帧结果与 V34 一致。检查范围与局限见 [物理报告](assets/V36/MMD/hair-motion-summary.json)。

## V35 资产

- [通用 GLB](assets/V35/Core/Iris-Production-V35.glb) · [Blender 源工程](assets/V35/Core/Iris-Production-V34.blend)
- [Check 动作 GLB](assets/V35/Core/motion/Iris-Check.glb) · [Reach 动作 GLB](assets/V35/Core/motion/Iris-Reach.glb)
- [MMD 标准版](assets/V35/MMD/standard/Iris-V34.pmx) · [MMD 物理版](assets/V35/MMD/physics/Iris-V34.pmx)
- [GLB 表面一致性检查](assets/V35/Core/glb-surface-parity.json) · [验证报告](assets/V35/Core/gltf-validation.json) · [V35 SHA-256](assets/V35/SHA256SUMS)

V35 为 GLB 兼容性修订。导出显式切线，将 17 个蒙皮网格移到场景根节点，并为 90 个非单位切线生成垂直于法线的备用方向。静态及两份动作 GLB 均为 0 错误、0 警告，仍有 36 个信息项。与 V34 对照的 34,596,630 个三角形角点中，位置、法线、UV、蒙皮及表情属性的最大分量差均为 0。

显式切线使静态 GLB 从约 555 MB 增至约 655 MB。Blender 源工程、MMD 文件和动作来源沿用 V34，文件名保留 V34。原生 MMD 回放仍未验证。

[V35 材质审计](reports/pbr-audit-v35.json) 记录了 14 张嵌入贴图的分辨率、21 个材质的 PBR 参数和法线倾角统计。当前材质使用常量粗糙度，未配置独立的金属度粗糙度贴图。法线贴图大部分像素的 XY 接近中性值，后续需要结合参考和渲染验证微表面细节。

## V34 资产

- [Blender 工程](assets/V34/Core/Iris-Production-V34.blend) · [通用 GLB](assets/V34/Core/Iris-Production-V34.glb)
- [MMD 标准版](assets/V34/MMD/standard/Iris-V34.pmx) · [MMD 物理版](assets/V34/MMD/physics/Iris-V34.pmx)
- [Check 动作 GLB](assets/V34/Core/motion/Iris-Check.glb) · [Reach 动作 GLB](assets/V34/Core/motion/Iris-Reach.glb)
- [头发运动比较](assets/V34/MMD/hair-motion-comparison.json) · [通用版静止交叉检测](assets/V34/Core/hair-rest-audit.json) · [表面与权重校验](assets/V34/Core/surface-parity.json)
- [斜后预览](assets/V34/Core/preview/quarter.png) · [侧面预览](assets/V34/Core/preview/side.png) · [V34 SHA-256](assets/V34/SHA256SUMS)

V34 调整后发与衣物的间距。Core 高精度模型在指定背发区域的静止表面交叉由 V33 的 11,394 对降至 0 对。MMD 物理版采用掩码兼容映射后，133 帧 Check 和 Reach 的新增交集面配对去重数分别为 444 和 351，已归档的 V33 报告分别为 675 和 1,498。检测无法识别完全包裹或测定最小间隙。原生 MMD 回放尚未验证。

Core 工程默认使用 FK，原有 15 个约束保留并静音，配置记录在 Iris 骨架的自定义属性中。可按需重新启用并调整控制器。UV、拓扑、权重和骨架静止矩阵已与 V33 逐项核对。三个 GLB 的验证器均报告 0 错误、29 警告和 27 信息项，主要涉及运行时生成切线等情况。动作 GLB 包含 133 帧、30 FPS 的骨骼与表情动画。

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

V34 使用 `tools/shape_hair_clearance.py` 和 `tools/shape_hair_clearance_core.py` 生成初始候选，再使用 `tools/refine_core_hair_clearance.py` 按 Core 衣物表面进行局部修整。使用 `tools/prepare_core_fk.py` 准备可编辑的 FK 默认姿态。表面、表情及动作审计结果随资产提供。

[头发碰撞实验](reports/hair-collision-study.json) 按发束骨骼汇总了剩余交叉，并比较袖子碰撞体、末端半径和关节角度限制。候选未同时改善两段动作，公开资产继续使用 V34。可用 `tools/audit_hair_motion.py --segment-report` 复核分组统计。

此交付分支包含 V32 至 V36 资产和复建工具。更早的实验资产保留在本地开发历史中。
