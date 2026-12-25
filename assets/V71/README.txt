V71 Iris 头部与眼部实验候选，基于 V68。
补丁已包含 V69 头皮修正。请勿再次叠加 V69 或 V70。
包含缩短颅顶、延长下脸、唇部体积、眼眶轮廓调整、耳廓、眼白与睫毛曲面、径向虹膜和面部贴图。保留 22 个表情名称。
使用 tools/apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 apply_eye_patch_pmx.py，传入原始 V68 文件及 head-patch.npz。默认只检查，--execute 写入新文件。PMX 需要 MMD Tools 的 PMX 解析器，并在输出目录写入两张贴图；原有贴图仍引用 V68 目录。
生成方法见 tools/prototype_lid_grid.py。参考来源见 source/makehuman-reference.json，原始 OBJ 必须匹配记录的 SHA-256。
这是实验候选。眼眶和头侧仍有局部起伏，耳廓接缝及头颈连接需要继续修整。预览为 Blender 光照，原生 MMD 回放尚未验证。
