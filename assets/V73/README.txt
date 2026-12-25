V73 Iris 解剖头部实验候选，基于 V68。
包含独立眼睑环、光头颅形、头颈过渡、眉毛与嘴部调整及 22 个表情。
使用 apply_eye_patch_blend.py、apply_eye_patch_glb.py 或 apply_eye_patch_pmx.py。默认只检查，添加 --execute 写入新文件。PMX 需要 MMD Tools 解析器。
参考来源和许可见 source/makehuman-reference.json。生成器为 tools/build_anatomical_head.py。
表面审计检查各表情端点的面法线翻转。实际渲染采用 Blender 光照。原生 MMD 回放、完整动作与极端表情组合仍需验证。
