# Iris · 通用角色与 MMD 资产

私有工作库。当前基线为 V6，两条产品线共用 A 姿势、缩短后的颈部和 17 个表情。未经确认请勿对外分发。

![V6 通用版](assets/V6/Universal-A.png)

## Git 对象格式

此仓库采用 **Git SHA-256**。提交、树、标签、文件对象使用 SHA-256 标识。Git LFS 内容和发布包的 SHA-256 分别核验。使用 Git 2.30+；新建同格式仓库时显式声明算法。

```sh
git rev-parse --show-object-format
gh api repos/xinvxueyuan/iris-3d/hash-algorithm --jq .hash_algorithm
```

两个命令均应输出 `sha256`。创建新仓库使用 `git init --object-format=sha256` 和 `gh repo create OWNER/NAME --private --hash-algorithm sha256`。详见 [GitHub 仓库对象格式说明](https://docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories#about-sha-256-repositories)。

## 下载与完整性

在 [v6.0.0](https://github.com/xinvxueyuan/iris-3d/releases/tag/v6.0.0) 中下载独立 ZIP。保留 MMD 包里的 tex 目录。历史存档 V1 到 V5 各自内含文件校验表。

| V6 下载包 | SHA-256 |
|---|---|
| Iris-Universal-V6.zip | `46571dad9282da79d5aa4849966a5586dcf2a3a753768cea5afa7157f3542a24` |
| Iris-MMD-V6.zip | `18abe0541ac9339d52766f80db7b0c6e7be97f80aaa7eba10b0ef4ce892d4e9a` |

- [SHA256SUMS](SHA256SUMS) 记录 assets 和 source 下每个文件的完整字节摘要。Git LFS 对象的 SHA-256 与对应文件的摘要相同。
- [RELEASE-SHA256SUMS](RELEASE-SHA256SUMS) 记录七个发布包的摘要，内容与发行附件 SHA256SUMS 一致。GitHub 自动生成的源码压缩包不在清单中。
- 可用 `Get-FileHash -Algorithm SHA256 文件名` 逐个核验，或下载全部附件后在下载目录运行 `sha256sum -c SHA256SUMS`。校验时以签名标签中的清单为准。

## 工作区

```sh
git lfs install
git clone git@github.com:xinvxueyuan/iris-3d.git
cd iris-3d
git lfs pull
python tools/checksums.py
```

| 路径 | 内容 |
|---|---|
| [Universal](assets/V6/Universal/README.txt) | 76 骨 FK，GLB、FBX、原生 Blender 工程 |
| [MMD](assets/V6/MMD/README.txt) | 86 骨，PMX 基础版及物理版、VMD、贴图、动作工程 |
| source | V4 骨架工程输入，初代 Sculta 脚本及硬件配件 |
| pipeline | 几何处理、PMX 与 VMD 写出、通用转换、回读检查和打包 |
| tools | 隔离构建与完整性检查 |

## 构建与验证

使用 Python 3.11+、Git 和 Blender 5.3.1。运行 `python tools/build.py`，也可用 `--blender` 指定 Blender 可执行文件，`--mmd` 指向含指定提交的本地 MMD Tools 仓库。构建从 source/Iris-V4.blend 开始，写入独立的 build/v6-* 目录，不会覆盖基线。V5/V6 对比图与使用说明复用现有文件。只加载可信输入，管线中间文件使用 pickle。

首次在线构建会获取 [MMD Tools](https://github.com/MMD-Blender/blender_mmd_tools/tree/b0ba6ae12fcf4e827f679f2a858875f0a0a4905a) 的固定提交并核验 OpenCC wheel。依赖仅在构建目录中使用。原生 MMD、PMXEditor 和其他引擎的表现需另行验证。

资产变更后运行 `python tools/checksums.py --write` 再审查差异。CI 检查普通文件内容和 LFS 指针，不下载大文件。本地完整校验会拒绝未展开的指针。Blender 文件与 ZIP 可能携带路径、时间和版本信息；新构建的字节摘要可能不同，应为新的发布重新计算，保留历史清单。
