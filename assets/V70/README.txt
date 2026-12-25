V70 可选眼眶上方皮肤修正，基于 V68。
使用 tools/apply_scalp_blend.py、apply_scalp_glb.py 或 apply_scalp_pmx.py，传入此目录的 orbit-patch.npz。各工具默认只检查，使用 --execute 写入新文件。
PMX 需要 MMD Tools 的 PMX 解析器，并保留原贴图目录。
本补丁与 V69 独立，不能直接叠加到已修改的文件。
修正限于眼眶上方局部皮肤，最大位移 3 mm。预览使用简化光照。原始眼部组件和闭眼表情仍有缺陷，尚未修复。
