# robosuite 兼容 MuJoCo 4.x 开发计划

- 分支：`feat/mujoco-4-compat`（已从 `master` 创建）
- 当前状态：计划评审中，尚未开始功能改造
- 目标版本：以 robosuite 1.6.0 为候选（最终以维护者发布计划为准），保留 1.5.x 的 MuJoCo 3.x 行为

## 1. 背景

当前仓库依赖 `mujoco>=3.3.0,<3.10`，而 MuJoCo 已发布 4.0.0（2026-11-06）与 4.0.1。4.0 不是单纯的版本号升级，包含以下与 robosuite 直接相关的破坏性变化：

1. 移除 Python 3.10 支持，4.x 需要 Python >= 3.11。
2. Python 包拆分为 `mujoco-core`、`mujoco-studio` 和元包 `mujoco`；经典 OpenGL 渲染依赖（`glfw`、`pyopengl`）由元包安装。
3. 惯性矩阵接口变化：`mj_fullM` 自 3.10 起签名改为 `mj_fullM(m, d, dst)`；3.11 起移除旧字段 `mjData.qM`（4.0 API 文档仍提及该字段，需要在 4.0.1 运行时确认，但不应继续依赖）。
4. 编译器与序列化更严格：3.16 起 `mj_saveLastXML` 在模型包含 spec 无法表达的值时直接失败；4.0 移除 `<composite>`、`cable` 插件等旧特性。
5. 物理与渲染细节变化：平面-网格碰撞器重写、接触 `solref` 组合规则、执行器饱和时的隐式导数、`mjr_readPixels` 的深度/分割行为、默认 `headlight.active="auto"` 等，可能改变轨迹与图像。

本计划的策略是 **同一套代码同时兼容 MuJoCo 3.3–3.6 与 4.0.x**，通过运行时版本适配层隔离差异，而不是复制两份代码。

## 2. 目标与非目标

### 目标

- 在 Python 3.11/3.12/3.13 + MuJoCo 4.0.x 下，`pip install -e .`、全部环境创建、控制、渲染、数据采集主流程可用。
- 在 Python 3.10 + MuJoCo 3.6 下保持现有功能与测试结果不回归。
- 依赖声明、CI、安装文档与 changelog 同步更新。
- 对无法在 4.x 支持的边缘功能（主要是 USD 导出、颜色随机化）给出明确降级或错误提示，而不是静默崩溃。

### 非目标

- 不追求 MuJoCo 3.x 与 4.x 之间浮点级轨迹一致；只要求各版本内确定性测试通过，并记录已知行为差异。
- 不在本阶段引入 `mujoco.batch`、Filament 渲染、MuJoCo Studio 等新能力。
- 不重构控制器、渲染器或 MJCF 生成器的整体架构。

## 3. 兼容矩阵

| Python | MuJoCo 3.3–3.6 | MuJoCo 4.0.x | 说明 |
| --- | --- | --- | --- |
| 3.10 | 支持（现状） | 不支持 | 4.0 已移除 3.10，CI 保留 3.10 仅测 3.x |
| 3.11 | 支持 | 支持（主目标） | 新增 4.x 主测试 job |
| 3.12 / 3.13 | 尽力支持 | 支持 | 至少跑冒烟与渲染测试 |

渲染后端覆盖：

| 后端 | 场景 | 4.x 验证方式 |
| --- | --- | --- |
| OSMesa | 无显示 CI | 必跑，`MUJOCO_GL=osmesa` |
| EGL | 服务器 GPU 无头渲染 | 手工/有条件 CI |
| GLFW | 有显示器的交互查看 | 本地手测 + 现有 skip 逻辑 |
| `mujoco.viewer` | `mjviewer` 渲染器 | 本地手测，macOS 使用 `mjpython` |

## 4. 影响面盘点

### 4.1 依赖与打包

| 位置 | 现状 | 4.x 影响 | 处理方向 | 优先级 |
| --- | --- | --- | --- | --- |
| [setup.py](../setup.py#L21) | `mujoco>=3.3.0,<3.10` | 阻止安装 4.x；注释中的 3.10 变更已确认 | 改为覆盖 3.3–4.x 的区间；修正注释 | P0 |
| [setup.py](../setup.py#L37) | `python_requires=">=3"` | MuJoCo 4 需要 Python >= 3.11 | 明确最低 Python 版本与各版本支持策略 | P0 |
| [.github/workflows/run-tests.yaml](../.github/workflows/run-tests.yaml) | 固定 Python 3.10 | 无法安装 MuJoCo 4 | 增加 3.11/3.12 + mujoco 4.0.x job | P0 |
| [setup.py](../setup.py#L31-L34) | `mink==0.0.5` extra | mink 0.0.5 声明 `mujoco>=3.1.6` 但 `numpy<2`，与 4.x 组合未经测试 | 验证 mink + mujoco 4；必要时升级 mink 或加版本标记 | P1 |
| [requirements-extra.txt](../requirements-extra.txt) | 含 `robosuite-models==1.0.0` | 外部 MJCF 资产需在 4.0 编译器下复验 | 增加资产编译冒烟测试 | P1 |

### 4.2 核心仿真与控制器

| 位置 | 现状 | 4.x 影响 | 处理方向 | 优先级 |
| --- | --- | --- | --- | --- |
| [controller.py](../robosuite/controllers/parts/controller.py#L226-L229) | `mj_fullM(model, dst, data.qM)` | 3.10 起签名变为 `(m, d, dst)`；3.11 起 `qM` 被移除 | 增加 `full_mass_matrix(model, data)` 兼容函数，按版本分派 | P0 |
| [binding_utils.py](../robosuite/utils/binding_utils.py#L504-L509) | `mj_saveLastXML` 用于 `get_xml()` | 3.16 起对“模型修改但 spec 无法表达”的情况直接报错；4.0 资产路径解析规则变化 | 包装返回值并给出明确异常；验证 `reset_from_xml_string` 往返 | P1 |
| [binding_utils.py](../robosuite/utils/binding_utils.py#L27) | Windows 下按 `mujoco.__file__` 找 `mujoco.dll` | 4.0 元包拆分后 DLL 可能不在元包目录 | 改为由 MuJoCo 自身加载，或按 `mujoco-core` 定位；Windows 专项验证 | P1 |
| [binding_utils.py](../robosuite/utils/binding_utils.py#L1078-L1080) | `MjModel.from_xml_string` | 4.0 编译更严格，非法配置直接失败 | 作为资产编译测试的入口统一验证 | P0 |
| [binding_utils.py](../robosuite/utils/binding_utils.py#L1089-L1107) | `mj_resetData` / `mj_forward` / `mj_step` / `mj_step1` / `mj_step2` | 核心 API 保持；物理语义有变化 | 全环境冒烟 + 控制器回归 | P0 |

物理行为需要重点观察的 4.0 变化：

- 执行器被关节/肌腱力上限饱和时，不再贡献隐式阻尼；轻连杆模型可能需要 `armature` 或更小步长。仓库中 `xarm7`、`spot`、`bd_gripper` 使用 `implicitfast`，需重点跑。
- 平面-网格碰撞器重写、box-box 碰撞修复、接触 `solref` 组合规则变化，可能改变抓取与堆叠行为。
- `mj_setConst` 不再覆盖 `cam_xpos`/`cam_xmat`/`light_xpos`/`light_xdir`，影响静态相机/灯光的初始化。
- 位置/速度伺服在 3.11 起对球关节/旋转传动的设定点按圆周解释；仓库有 75 个 `<position>` 执行器（夹爪为主），需做夹爪开合回归。
- 4.0 默认 `headlight.active="auto"`、PBR 金属度回退为白色，会改变渲染外观，但不影响几何/物理。

### 4.3 渲染

| 位置 | 现状 | 4.x 影响 | 处理方向 | 优先级 |
| --- | --- | --- | --- | --- |
| [binding_utils.py](../robosuite/utils/binding_utils.py#L97-L198) | `MjvScene` / `MjrContext` / `mjr_render` / `mjr_readPixels` | 经典渲染 API 保留；4.0 修正分割颜色与深度读取逻辑 | 增加 RGB/深度/分割回归测试 | P0 |
| [egl_context.py](../robosuite/renderers/context/egl_context.py#L32) | `from mujoco.egl import egl_ext` | 4.0.1 仍提供 `mujoco.egl`，但元包拆分后依赖来源变化 | 验证安装元包后可用；必要时调整导入 | P1 |
| [osmesa_context.py](../robosuite/renderers/context/osmesa_context.py#L17) | `from mujoco.osmesa import GLContext` | 4.0.1 仍提供 | 作为 CI 主渲染路径验证 | P0 |
| [glfw_context.py](../robosuite/renderers/context/glfw_context.py#L16) | `from mujoco.glfw import GLContext` | 元包依赖 `glfw`，core-only 安装不可用 | 文档说明完整安装；可选延迟导入 | P1 |
| [mjviewer_renderer.py](../robosuite/renderers/viewer/mjviewer_renderer.py#L1-L33) | `from mujoco import viewer` | `mujoco.viewer` 仍保留，但 core-only 安装无 GLFW | 延迟导入并给出安装提示；手测 `launch_passive` | P1 |
| [ik_utils.py](../robosuite/utils/ik_utils.py#L4) | 顶层 `import mujoco.viewer`（未见实际使用） | core-only 安装会直接导入失败 | 删除无用导入或改为函数内延迟导入 | P1 |
| [mjmod.py](../robosuite/utils/mjmod.py) | TextureModder 直接读写纹理位图 | 4.0 纹理按引用加载/内存布局变化 | 颜色随机化保持 3.1.1 门控，或单独适配并测试 | P2 |

### 4.4 MJCF 资产

已扫描 `robosuite/models/assets`：

- 未发现 `<composite>`、`<plugin>`、`<hfield>`、`sidesite`、`settotalmass`、`dampratio` 等 4.0 移除/弃用项。
- 纹理为 PNG，不受 3.12 移除自定义二进制纹理格式影响。
- 执行器以 `<motor>`（136）与 `<position>`（75）为主，另有少量 `<velocity>`、`<general>`、`<muscle>`、`<adhesion>`。
- `xarm7`、`spot`、`spot_arm`、`bd_gripper` 的 XML 显式使用 `integrator="implicitfast"`。

因此资产层的主要风险不是“语法被移除”，而是 **编译严格化 + 物理语义变化 + 外部 `robosuite-models` 资产**。计划增加“全资产编译”测试，覆盖仓库内 XML 与外部模型包。

### 4.5 可选功能

| 位置 | 现状 | 4.x 影响 | 处理方向 | 优先级 |
| --- | --- | --- | --- | --- |
| [usd/exporter.py](../robosuite/utils/usd/exporter.py#L31-L48) | 从 `mujoco` 导入私有 `_enums`/`_functions`/`_structs`；仅当版本以 `3` 开头且次版本 >= 2 时退出 | 4.x 会绕过退出逻辑，继续使用私有 API，存在直接崩溃风险；`__version__[2]` 解析也不可靠 | 用 `packaging.version` 修正门控；4.x 下禁用或委托 MuJoCo 自带 USD exporter | P1 |
| [demo_usd_export.py](../robosuite/demos/demo_usd_export.py#L26) | `mujoco.__version__ == "3.1.1"` | 字符串精确比较在 4.x 恒为假 | 改用版本比较 | P2 |
| [domain_randomization_wrapper.py](../robosuite/wrappers/domain_randomization_wrapper.py#L160) | TextureModder 要求 `== "3.1.1"` | 4.x 下颜色随机化不可用（当前已被拦截） | 保持显式报错，或单独立项适配 | P2 |
| [mink_controller.py](../robosuite/examples/third_party_controller/mink_controller.py) | `mink==0.0.5` | 第三方库对 4.x 的兼容性未知，且 `numpy<2` | 建立独立冒烟测试，必要时升级 mink | P1 |

## 5. 分阶段开发计划

### Phase 0：基线与护栏（P0）

- [x] 已从 `master` 创建 `feat/mujoco-4-compat` 分支。
- [ ] 新增 `robosuite/utils/mujoco_compat.py`：
  - `mujoco_version()`：基于 `packaging.version.Version` 解析，不使用字符串下标。
  - `is_mujoco_at_least(major, minor)`。
  - `full_mass_matrix(model, data)`：3.10 以下走 `mj_fullM(model, dst, data.qM)`，3.10+ 走 `mj_fullM(model, data, dst)`。
  - `require_full_mujoco(feature)`：对 core-only 安装给出可操作的错误信息（可选）。
  - 若使用 `packaging.version`，在 `setup.py` 中显式声明 `packaging` 依赖，不依赖 setuptools 的传递依赖。
- [ ] 新增 `tests/test_mujoco_compat.py`：
  - 版本解析边界（`3.3.0`、`3.10.0`、`4.0.0`、`4.0.1`）。
  - 质量矩阵与 `mj_mulM` / 对称性一致性校验。
- [ ] 新增 CI workflow `.github/workflows/mujoco4-compat.yaml`，先以 `continue-on-error` 方式跑 4.x smoke，待稳定后转为 required。
- [ ] 统一冒烟脚本：创建 `Lift`、`Stack`、`TwoArmLift`、`GR1` 环境，各 step 100 次，检查无 NaN/异常。

验收：3.x 与 4.x 环境都能 `import robosuite` 并完成冒烟；兼容层单测通过。

### Phase 1：依赖、打包与版本策略（P0）

- [ ] 调整 `setup.py`：
  - 将 `mujoco` 约束改为 `>=3.3.0,<5.0`（在 Phase 2 通过后再放宽；Phase 1 可先在分支内放宽，master 不动）。
  - 修正注释：`mj_fullM` 实际在 3.10.0 变更，`qM` 在 3.11 移除；`3.16` 起 `mj_saveLastXML` 更严格。
  - 明确 `python_requires`：若继续支持 Python 3.9/3.10，则保留 `>=3.9`，并用环境标记/文档说明 4.x 需要 >=3.11。
  - 评估是否新增 `mujoco-core` 的轻量 extra；默认仍安装 `mujoco` 元包，保证 viewer/GL 可用。
- [ ] 处理 `mink`：在 4.x job 中单独安装 `mink==0.0.5`，验证导入与 `WholeBodyMinkIK`；若失败，升级 mink 或把 mink 测试降级为可选。
- [ ] 更新 `docs/installation.md`：
  - Python 3.11+ / MuJoCo 4 的安装示例。
  - 从旧版 `mujoco` 升级时先 `pip uninstall -y mujoco`，避免包拆分残留（MuJoCo 官方迁移说明）。
  - core-only 与元包的区别：viewer、GL 渲染需要完整元包。
- [ ] 检查 `robosuite-models==1.0.0` 在 4.x 下可加载。

验收：Python 3.10 + mujoco 3.6、Python 3.11 + mujoco 4.0.1 两套干净环境均可安装并通过 `pip check`。

### Phase 2：核心仿真与控制器适配（P0）

- [ ] 用 `full_mass_matrix()` 替换 `controller.py` 中的 `mj_fullM(..., data.qM)` 调用，删除对 `qM` 的直接引用。
- [ ] 搜索并清理所有 `mujoco.__version__` 字符串精确比较：
  - `robosuite/utils/usd/exporter.py`
  - `robosuite/wrappers/domain_randomization_wrapper.py`
  - `robosuite/demos/demo_usd_export.py`
- [ ] 审计 `MjSim`/`MjModel` 包装层：
  - `get_xml()` 检查 `mj_saveLastXML` 返回值，失败时抛出带上下文的异常。
  - `get_joint_qpos_addr` / `get_joint_qvel_addr` 的关节类型分支在 4.x 下保持有效。
  - Windows DLL 加载逻辑改为由 MuJoCo 自身处理，或按实际安装包定位。
- [ ] 回归控制器：
  - `tests/test_controllers/test_composite_controllers.py`
  - `tests/test_controllers/test_variable_impedance.py`
  - `tests/test_controllers/test_linear_interpolator.py`
  - 重点覆盖 OSC、IK、JointPosition、WholeBody 及夹爪。
- [ ] 对比 3.6 与 4.0 在固定 `qpos/qvel` 下的质量矩阵、雅可比、`qfrc_bias`，记录容差；若差异来自 4.0 物理修复，记录为已知行为变化。

验收：控制器测试两版本均通过；质量矩阵数值与解析结果一致；无 `qM` 引用。

### Phase 3：渲染与 viewer（P0/P1）

- [ ] 验证 4.0.1 下 `mujoco.egl`、`mujoco.osmesa`、`mujoco.glfw` 的导入与上下文创建（已确认 4.0.1 源码仍提供这些模块）。
- [ ] 在 `MjRenderContext` 上增加回归测试：
  - RGB 图像形状与 dtype。
  - 深度图非全零、单调性合理。
  - 分割图 `seg_ids` 映射正确，覆盖 `segid=0` 的 geom（4.0 修正了 `mjr_readPixels` 的 `segid+1` 行为）。
- [ ] `MjviewerRenderer` 改为延迟导入 `mujoco.viewer`，core-only 安装时给出“请安装完整 mujoco 元包”的提示。
- [ ] 删除 `robosuite/utils/ik_utils.py` 中未使用的 `import mujoco.viewer`，避免无显示器/无 GLFW 环境导入失败。
- [ ] CI 使用 OSMesa：`PYOPENGL_PLATFORM=osmesa`、`MUJOCO_GL=osmesa`；EGL 作为有条件 job。
- [ ] 手测：`python -m robosuite.demos.demo_renderers`、`mjviewer` 渲染器、`browse_mjcf_model.py`。

验收：headless 渲染测试通过；有显示器环境 viewer 正常同步；core-only 安装给出明确错误而非 ImportError 栈。

### Phase 4：MJCF 资产与物理回归（P1）

- [ ] 新增全资产编译测试：遍历 `robosuite/models/assets/**/*.xml`，逐个 `mujoco.MjModel.from_xml_path`，收集错误/警告；对已知需要组合的片段（robot/gripper 子模型）使用现有 `MjSim` 构建路径。
- [ ] 对 `robosuite-models==1.0.0` 做同样的资产编译与实例化冒烟。
- [ ] 运行全环境测试：
  - `tests/test_environments/test_all_environments.py`
  - `tests/test_environments/test_env_determinism.py`
  - `tests/test_environments/test_action_playback.py`
  - `tests/test_environments/test_camera_transforms.py`
- [ ] 记录并评审跨版本物理差异：
  - 平面-网格与 box-box 碰撞修复。
  - 接触 `solref` 组合规则。
  - 执行器饱和的隐式导数变化。
  - `mj_setConst` 对相机/灯光的影响。
- [ ] 若发现某资产在 4.x 下不稳定，优先通过 MJCF 显式参数（`armature`、`solref`、`timestep`）修复，不用版本分支硬编码。

验收：仓库内全部资产与外部模型包可编译；全环境冒烟无 NaN；确定性测试在各自版本内通过。

### Phase 5：USD、颜色随机化与第三方扩展（P1/P2）

- [ ] USD exporter：
  - 用 `packaging.version` 修正版本门控，4.x 下默认走“明确不支持 + 指向 `mujoco.usd.exporter`”的路径。
  - 若要继续维护私有 API 路径，必须先在 4.0.1 下验证 `_structs.MjvScene`、`MjvCamera`、`MjvGLCamera`、`mjv_updateScene`、`mjv_averageCamera` 的可用性；否则直接弃用 robosuite 自带 exporter。
  - 同步更新 `robosuite/utils/usd/demo.py` 与 `demo_usd_export.py`。
- [ ] `TextureModder`：
  - 保持 `mujoco==3.1.1` 门控，4.x 下抛出清晰错误；或将纹理随机化拆为独立可选项并适配 4.x 纹理布局。
  - 检查 `LightingModder` 对 `light_active`、`headlight.active`（4.0 支持 `"auto"`）的假设。
- [ ] mink：
  - 在 4.x 环境验证 `mink==0.0.5` 的 `Configuration`、`solve_ik`、`FrameTask`。
  - 若 `numpy<2` 与 MuJoCo 4 冲突，评估升级 mink 或把 mink 相关测试从主矩阵中拆分。

验收：可选功能在 4.x 下要么可用，要么以明确、可操作的错误降级；不会因顶层 import 导致 robosuite 整体不可用。

### Phase 6：测试矩阵与 CI（P0）

- [ ] CI job A（legacy）：Python 3.10 + `mujoco==3.6.0`，全量 `pytest`。
- [ ] CI job B（main）：Python 3.11 + `mujoco==4.0.*`，全量 `pytest`，OSMesa。
- [ ] CI job C（smoke）：Python 3.12/3.13 + `mujoco==4.0.*`，运行环境/控制器/渲染冒烟。
- [ ] 安装步骤显式固定 MuJoCo 版本，避免解析到未来 4.x 小版本导致漂移；升级时单独 PR。
- [ ] 增加测试：
  - `tests/test_mujoco_compat.py`（版本与质量矩阵）。
  - 资产编译测试（可放在 `tests/test_models/` 或 `tests/test_binding_utils.py`）。
  - XML 往返测试：`get_xml()` → `reset_from_xml_string()`，覆盖 Lift 与 GR1。
  - 渲染分割/深度测试。
- [ ] 保留现有 `NUMBA_DISABLE_JIT=1` 与 flake8 步骤。
- [ ] 将 4.x job 从 `continue-on-error` 转为 required check。

验收：两套矩阵均绿；新增测试在 3.x 与 4.x 都通过；无未说明的 skip。

### Phase 7：文档、发布与回滚（P1）

- [ ] 更新 `docs/installation.md`、`README.md`、`docs/changelog.md`：
  - 支持的 Python/MuJoCo 组合。
  - 4.x 安装、升级（先卸载旧 `mujoco`）、headless 渲染环境变量。
  - 已知行为差异与不支持的功能（USD、颜色随机化等）。
- [ ] 版本号：建议兼容分支合入后发布 robosuite 1.6.0（最终版本号由维护者确定）；`master` 在合入前继续使用 1.5.x 依赖。
- [ ] 发布说明中列出：
  - 新增 MuJoCo 4.x 支持。
  - `mj_fullM` / `qM`、Python 3.10、包拆分、渲染/物理行为变化。
- [ ] 回滚策略：若 4.x 合并后出现阻塞问题，保持 `mujoco<4` 的上界回退到 1.5.x 依赖；兼容层与测试可保留，不影响 3.x。

## 6. 任务优先级汇总

| 编号 | 任务 | 优先级 | 关键文件 |
| --- | --- | --- | --- |
| C1 | 版本适配层与质量矩阵兼容 | P0 | `robosuite/utils/mujoco_compat.py`、`controllers/parts/controller.py` |
| C2 | 依赖与 Python 版本策略 | P0 | `setup.py`、CI、`docs/installation.md` |
| C3 | 全环境/控制器回归 | P0 | `tests/test_environments/`、`tests/test_controllers/` |
| C4 | OSMesa 渲染回归 | P0 | `utils/binding_utils.py`、`tests/test_renderers/` |
| C5 | 资产编译与外部模型包 | P1 | `models/assets/`、`requirements-extra.txt` |
| C6 | `mj_saveLastXML` / XML 往返 | P1 | `utils/binding_utils.py`、`environments/base.py` |
| C7 | viewer 与 core-only 降级 | P1 | `renderers/viewer/mjviewer_renderer.py`、`utils/ik_utils.py` |
| C8 | USD exporter 门控 | P1 | `utils/usd/exporter.py` |
| C9 | Windows DLL 定位 | P1 | `utils/binding_utils.py` |
| C10 | mink 兼容 | P1 | `setup.py`、`examples/third_party_controller/mink_controller.py` |
| C11 | TextureModder / 颜色随机化 | P2 | `utils/mjmod.py`、`wrappers/domain_randomization_wrapper.py` |
| C12 | 文档与发布 | P1 | `docs/`、`README.md` |

## 7. 验收标准（Definition of Done）

1. 干净环境下：
   - Python 3.10 + `mujoco==3.6.0` 安装成功，全量测试通过。
   - Python 3.11 + `mujoco==4.0.*` 安装成功，全量测试通过。
2. `robosuite` 公共 API 不变；兼容逻辑集中在少量工具函数/版本门控中。
3. 环境、控制器、渲染、数据采集、回放主流程在 4.x 下可用。
4. 所有仓库内 MJCF 资产与 `robosuite-models` 在 4.x 下可编译。
5. 渲染：OSMesa 下 RGB、深度、分割输出正确；EGL/GLFW/viewer 有手工验证记录。
6. 可选功能：USD、颜色随机化、mink 要么可用，要么给出明确错误/降级说明。
7. CI 中 4.x job 为 required；文档与 changelog 更新完成。
8. 已知跨版本行为差异有记录，未被误判为回归。

## 8. 风险与缓解

| 风险 | 影响 | 缓解 |
| --- | --- | --- |
| 当前环境的 pip 镜像最高只有 `mujoco==3.6.0`，无法安装 4.0.x | 本地无法验证 4.x，阻塞实现 | 配置 PyPI 访问或同步镜像；CI 使用官方 PyPI 固定 4.0.*；必要时使用 wheel 离线安装 |
| MuJoCo 4 要求 Python >= 3.11 | 现有 Python 3.10 CI 无法覆盖 4.x | 保留 3.10 legacy job，新增 3.11+ job |
| `mjData.qM` 在 3.11 已移除，4.0 文档仍提及 | 误用字段导致运行时错误 | 统一走 `mj_fullM(model, data, dst)`；禁止新增 `qM` 引用 |
| `mj_saveLastXML` 在 3.16+ 更严格 | 硬重置/数据采集在修改模型后失败 | 增加 XML 往返测试；失败时抛出明确异常；必要时改为保存原始 XML |
| USD exporter 依赖 MuJoCo 私有模块 | 4.0 结构变化导致崩溃 | 4.x 下默认禁用并指向官方 exporter；不承诺私有 API 兼容 |
| mink 0.0.5 的 `numpy<2` 约束 | 与 4.x 测试环境冲突 | 独立环境验证；升级 mink 或拆分可选测试 |
| 物理/渲染行为变化 | 轨迹/图像与 3.x 不同，可能误报回归 | 版本内确定性测试；跨版本容差比较；记录已知变化 |
| 包拆分导致升级残留 | `pip install mujoco` 后文件缺失/重复 | 文档要求先 `pip uninstall -y mujoco`；CI 使用干净环境 |
| Windows DLL 路径变化 | Windows 用户导入失败 | 依赖 MuJoCo 自身加载；Windows CI/手测覆盖 |

## 9. 参考

- MuJoCo 4.0.0 Changelog: https://mujoco.readthedocs.io/en/4.0.0/changelog.html
- MuJoCo 3.10.0 Changelog（`mj_fullM` 签名变更）: https://mujoco.readthedocs.io/en/3.10.0/changelog.html
- MuJoCo 3.11.0 Changelog（移除 `mjData.qM`）: https://mujoco.readthedocs.io/en/3.11.0/changelog.html
- MuJoCo 4.0 Python 绑定与包拆分: https://mujoco.readthedocs.io/en/4.0.0/python.html
- `mj_fullM` API: https://mujoco.readthedocs.io/en/4.0.0/APIreference/APIfunctions.html#mj-fullm
