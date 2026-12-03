# 握弓页面的 3D 手和琴弓

`violin-bow-hold.html` 里的手和琴弓都来自这个目录：

| 文件 | 是什么 |
|---|---|
| `hand-bow.glb` | 网页加载的模型（约 0.85MB）：右手 + 一截前臂、琴弓、袖口，带三种姿势 |
| `blender/bow-hold.blend` | Blender 工程（Blender 5.3 打开），贴图已打包在文件里，以后调姿势就改它 |
| `blender/*.py` `*.mjs` | 从头生成场景、摆姿势、出对照图、导出网页模型用的脚本 |
| `textures/` | 琴弓用的小贴图（蛇皮皮套、金色缠丝、马尾库花饰、马尾） |
| `vendor/` | 网页用的 three.js（0.187.0，MIT 授权）打包文件 |

## 手模型的来源和授权

手部模型是 Sketchfab 上的「Hands model rigged」by SomeOne34321，
授权 CC BY 4.0：https://sketchfab.com/3d-models/hands-model-rigged-cbefd9fe847541dd8192e3281adf1bce

CC BY 4.0 允许免费用在公开网页上，条件是署名并说明改动。页面「要点」那一页的最下面写了署名和改动说明
（在 `violin-bow-hold.html` 里搜 `CREDITS`），这段文字不要删。我们做的改动：只保留右手和一截前臂、按老师的示范照片重新摆了三种姿势、
把肤色调得更接近照片、手指截面收细了 10%、整体缩到原来的 0.93。

琴弓是自己建的模型，尺寸按照片里的比例推算（弓杆直径 8.6mm、螺丝长 18mm 作标尺）。

## 三种姿势

| 动作名 | 页面按钮 | 依据 |
|---|---|---|
| `std` | 标准握弓 | 4 张老师示范照片：小指尖立在弓杆顶面、距螺丝约 2cm；无名指、中指指肚贴马尾库侧面；食指中节搭在皮套与缠丝交界；拇指尖顶在弓杆靠自己一侧、与马尾库喉口相接，拇指末节向外弯 |
| `tip` | 弓尖滑浅 | 页面原有说明：整手往弓尾滑约 14mm，小指伸直平躺到螺丝附近，拇指末节发直、圆环变扁，中指无名指搭得更浅 |
| `wrist` | G 弦折腕 | 页面原有说明：手指和标准握法完全一样，只是前臂陡抬、手腕向下折 |

## 以后自己调姿势（在 Blender 里）

1. 用 Blender 5.3 打开 `blender/bow-hold.blend`。
2. 在大纲视图里点 `HandRig`（手的骨架），按 `Ctrl+Tab` 进入「姿态模式」。
3. 换要调的姿势：把一个编辑区切成「动画摄影表 → 动作编辑器」，在顶部的动作下拉框里选 `std`、`tip` 或 `wrist`。
4. 点要调的指节骨头，名字是「手指_节」：`thumb` 拇指、`index` 食指、`middle` 中指、`ring` 无名指、`pinky` 小指；
   `_01` 是靠手掌的第一节，`_02` 中间一节，`_03` 指尖一节。手掌是 `hand`，前臂是 `forearm_01`、`forearm_02`。
5. 转骨头：按 `R`，再按两下 `Z`（绕骨头自己的 Z 轴），拖动鼠标就是「往掌心弯 / 伸直」；
   按 `R` 再按两下 `X` 是往左右偏。
6. 调好后保持选中，按 `I` 插入关键帧，把改动记进当前动作（不记的话切换动作会丢）。
7. 想看和照片一样的角度：场景里有 4 个相机 `Cam_1_正面`、`Cam_2_弓尾正对`、`Cam_3_仰视拇指侧`、`Cam_4_演奏者视角`，
   选中其中一个，按 `Ctrl` + 小键盘 `0` 就切到那张照片的机位。
8. 调完保存，再按下面「更新网页模型」导出。

小提醒：手指要贴在弓上、不要穿进去。拿不准时可以用脚本检查（见下面的 `check_contacts.py`）。

## 更新网页模型

需要装好 Blender 5.3、Node.js。在仓库根目录：

```sh
# 1. 从工程导出 glb（只导出手、骨架、琴弓、袖口和三段姿势）
/Applications/Blender.app/Contents/MacOS/Blender -b --python bow-hold/blender/export_web.py -- bow-hold/blender/bow-hold.blend /tmp/hand-bow-raw.glb
# 2. 压缩（第一次需要先装依赖：npm i @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer sharp）
node bow-hold/blender/optimize_glb.mjs /tmp/hand-bow-raw.glb bow-hold/hand-bow.glb
```

## 从头重新生成（一般用不到）

需要原始下载包（Sketchfab 上的 `Hands.fbx` 和四张皮肤贴图，下载要登录 Sketchfab）：

```sh
python3 bow-hold/blender/make_bow_textures.py bow-hold/textures          # 琴弓贴图
python3 bow-hold/blender/solve_cameras.py bow-hold/blender/cameras.json   # 由照片里琴弓的位置反推 4 个相机
Blender -b --python bow-hold/blender/build_scene.py -- <Hands.fbx 所在目录> <输出 .blend>   # 搭场景、自动摆三种姿势
Blender -b --python bow-hold/blender/check_contacts.py -- <场景 .blend> std   # 查每根手指离弓多远、有没有穿模
Blender -b --python bow-hold/blender/render_compare.py -- <场景 .blend> std <照片目录> <输出目录>   # 和照片并排的对照图
Blender -b --python bow-hold/blender/pack_project.py -- <场景 .blend> <打包后的 .blend> <临时目录>   # 贴图转 JPEG 打包进单个 .blend
python3 bow-hold/blender/scrub_blend.py <打包后的 .blend> bow-hold/blender/bow-hold.blend   # 清掉文件里记下的本机路径，再压缩
```

姿势是由 `poses.py` 里写的目标自动求出来的：先按照片量出的指根位置摆手掌，
再逐根手指优化弯曲角度，让指尖/指肚到达照片里的位置、该贴弓的部位刚好贴住（皮肤轻压 0.35mm）、
不穿进弓、不压进旁边的手指。改目标点或角度范围后重跑 `build_scene.py` 即可。
照片本身不在仓库里（照片里有人）。
