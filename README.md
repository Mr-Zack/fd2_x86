# FD2 原生移植 (fd2_x86)

Flame Dragon 2（火焰之纹章外传 / Legend of Golden Castle）的 Linux x86_64 原生 C++17/SDL2 移植，不依赖 DOS 模拟器运行。

- 原版数据：已复制到本目录 `data/`（48 个文件，29 MB，与 `~/workspace/fd2` 逐字节一致），程序默认从 `data/` 加载，不再依赖 `~/workspace/fd2`。`data/` 不进 Git（原版游戏资源，见 `.gitignore`）。
- 目标已完成：F0–F10 全部通过，`accept_f7.py` 48 PASS / 0 FAIL
- 可执行文件：`build-final/fd2x86`（需自行构建，见 `docs/BUILD.md`）

## 构建与运行

```sh
cmake -S . -B build-final -DCMAKE_BUILD_TYPE=Release
cmake --build build-final
DISPLAY=:99 ./build-final/fd2x86            # 标题画面
DISPLAY=:99 ./build-final/fd2x86 --map 3 --sprites --animate   # 野外地图
```

详见 [`docs/BUILD.md`](docs/BUILD.md) 与 [`docs/RUN.md`](docs/RUN.md)。

## 验收

总验收报告：[`verification/FINAL-REPORT.md`](verification/FINAL-REPORT.md)；功能计划与状态：[`docs/PLAN.md`](docs/PLAN.md)。

限定口径：伤害公式为精确单点证实（X5 D=40），未多样本验收；主角行军后高亮集机制仍未证实（残差已记录）。

## 注意

本仓库只含源码、文档与文本验收记录。截图、录音、视频等二进制验证证据（约 1.7 GB）与构建产物未入库，见 `.gitignore`。
