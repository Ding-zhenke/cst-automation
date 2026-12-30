# -*- coding: utf-8 -*-
"""
CST 求解器 Mixin 模块
=====================
封装 Solver(HF/LF)、FDSolver、EigenmodeSolver 等求解器配置

@author: PC
"""

from cst_solver._guards import get_guard_state


class SolverMixin:
    """
    CST 求解器 Mixin
    提供时域/频域/本征模/积分方程等求解器的配置与执行
    """

    def T_solver(self):
        """
        时域求解器配置接口
        保留原函数名以兼容旧代码

        默认精度 −30 dB，启用所有 S 参数检查，有远场监视器时加查辐射功率。
        ``Solver`` 对象的属性经真实 CST 2026 会话逐项实测
        （见下表），历史实现里的 ``.Accuracy`` / ``.CalculateAllModes`` /
        ``.DetermineFreq`` / ``.DetermineFreqFromN`` **都不是真实属性**，
        一律报 ``(10091) ActiveX Automation: no such property or method``。

        ``Solver`` 实测可用的属性（本项目常用的部分）：

        ==============================  ==================================
        属性                             用途
        ==============================  ==================================
        ``Method``                      ``"Hexahedral"`` / ``"Hexahedral TLM"``
        ``SteadyStateLimit``            稳态限制（dB），收敛判据
        ``UseParallelization``          并行开关
        ``MaximumNumberOfThreads``      并行线程数
        ``HardwareAcceleration``        GPU 加速开关
        ``MaximumNumberOfGPUs``         GPU 数量
        ``MeshAdaption``                网格自适应
        ``FrequencySamples``            频点数
        ``FrequencySampleRuleLin``      ``"Samples"`` / ``"Steps"`` / ``"Auto"``
        ``CalculateModesOnly``          仅计算模式
        ``SParaSymmetry``               S 参数对称
        ``FullDeembedding``             全去嵌
        ``StimulationPort``             ``"All"`` / 端口号
        ``PBAFillLimit``                PBA 填充限制
        ==============================  ==================================

        精度/稳态限制请用 :meth:`set_steady_state_limit`，
        并行与 GPU 请用 :meth:`set_parallel_threads` / :meth:`set_gpu_acceleration`。
        """
        from .td_controls import time_solver_defaults
        self.cst_file.model3d.add_to_history("T-Solver Config", time_solver_defaults())

    def set_steady_state_limit(self, db='-30'):
        """
        设置时域求解器的稳态限制（收敛判据，dB）。

        :param db: float/str, 稳态限制，如 -30 或 -60；越负越严格，默认 '-30'
        """
        f1 = f"""With Solver
     .SteadyStateLimit "{db}"
End With"""
        self.cst_file.model3d.add_to_history(f"Steady State Limit: {db}", f1)

    def set_parallel_threads(self, threads=8, enable=True):
        """
        设置并行计算线程数。

        :param threads: int/str, 最大线程数
        :param enable: bool, 是否启用并行，默认 True
        """
        f1 = f"""With Solver
     .UseParallelization "{enable}"
     .MaximumNumberOfThreads "{threads}"
End With"""
        self.cst_file.model3d.add_to_history(f"Parallel Threads: {threads}", f1)

    def set_mesh_adaption(self, enable=False):
        """
        开关网格自适应（``Solver.MeshAdaption``）。

        关闭自适应可显著缩短求解时间（省去多轮网格细化），
        适用于**对比验证**场景 —— 只要两个模型用同样的设置，比较仍然公平。

        :param enable: bool, 是否启用网格自适应，默认 False（关闭，求快）
        """
        f1 = f"""With Solver
     .MeshAdaption "{enable}"
End With"""
        self.cst_file.model3d.add_to_history(
            f"Mesh Adaption: {enable}", f1)

    def set_gpu_acceleration(self, gpus=1, enable=True):
        """
        设置 GPU 硬件加速。

        :param gpus: int/str, 最大 GPU 数。**必须 ≥ 1** —— CST 对
            ``MaximumNumberOfGPUs 0`` 会报
            ``Invalid number of hardware devices``，关闭 GPU 要用 ``enable=False``
        :param enable: bool, 是否启用 GPU 加速，默认 True
        """
        if enable:
            f1 = f"""With Solver
     .HardwareAcceleration "True"
     .MaximumNumberOfGPUs "{gpus}"
End With"""
        else:
            f1 = """With Solver
     .HardwareAcceleration "False"
End With"""
        self.cst_file.model3d.add_to_history(f"GPU Acceleration: {enable}", f1)

    def configure_time_solver(self):
        """
        时域求解器配置（蛇形命名）
        等同于 T_solver()
        """
        self.T_solver()

    def configure_em_time_settings(self, settings):
        """Configure current-project EM stability factor/output sampling without solving.

        Settings are a sparse mapping of stability_factor (0 < f <= 1) and
        output_sampling ('every_step' or 'automatic'). Native readback and
        actual integration clocks remain unverified. Does not reset Solver.
        """
        from .em_time import configure_em_time_settings
        return configure_em_time_settings(self, settings)

    def clear_em_results(self, *, confirm_delete=False):
        """Delete current native results only after caller archives required data."""
        if confirm_delete is not True:
            raise ValueError('Archive data and explicitly confirm deletion first')
        from cst_solver.native import execute_vba
        execute_vba(self.cst_file, 'Sub Main\nDeleteResults\nEnd Sub', target='model3d')
        return {'delete_requested':True, 'archiving_verified':False}

    def configure_td_controls(self, settings):
        """Set explicit excitation/convergence; no reset, save or solve."""
        from .td_controls import commands
        from cst_automation.settings_history import history_caption
        code = commands(settings)
        self.cst_file.model3d.add_to_history(history_caption('TD controls', code), code)
        return {'requested':dict(settings), 'submitted':True, 'native_commands':code,
                'readback_verified':False, 'solver_verified':False}

    def configure_fd_excitation(self, port=1, mode=1):
        """Select one frequency-domain source without resetting the solver."""
        from .td_controls import fd_excitation
        from cst_automation.settings_history import history_caption
        code = fd_excitation(port, mode)
        self.cst_file.model3d.add_to_history(history_caption('FD excitation', code), code)
        return {'port':port, 'mode':mode, 'submitted':True, 'readback_verified':False}

    def run(self):
        """
        执行当前 CST 工程的求解器计算，提交仿真任务

        ⚠️ 提交前会过一遍守卫层（``cst_solver._guards`` 的 T2）：
        参数改过但工程历史没重建时，仿真算的是**旧几何**，结果看着正常却是错的。
        ``mode='strict'`` 下直接抛 ``CstGuardError``；``mode='warn'`` 下只警告。
        修复方式：先 ``app.update()`` 或把 ``para(..., log_flag=1)``。
        """
        get_guard_state(self).check_before_run()
        self.cst_file.model3d.run_solver()

    def run_parameter_sweep(self):
        """Run configured native EM sequences once, outside geometry history.

        Does not rebuild, save or configure axes. CST 2026 VBA_3D
        ParameterSweep.StartActiveSolver / Start are the command basis.
        """
        get_guard_state(self).check_before_run()
        from cst_solver.native import execute_vba
        return execute_vba(self.cst_file,
            'Sub Main\nWith ParameterSweep\n .StartActiveSolver True\n .Start\nEnd With\nEnd Sub',
            target='model3d')

    def run_parameter_sweep_checked(self, project_path=None, *, sink=None,
                                    note='', probe=None, read_messages=True):
        """Apply the existing run contract to the explicit native sweep executor."""
        from cst_solver.run_contract import JsonlSink, RunContract, project_path_of, run_log_path
        path = project_path or project_path_of(self)
        if sink is None and path:
            sink = JsonlSink(run_log_path(path))
        contract = RunContract(path, probe=probe, sink=sink,
                               tag='setup.run_parameter_sweep_checked')
        reader = self.get_messages if read_messages else None
        return contract.run_and_record(self.run_parameter_sweep,
            read_messages=reader, note=note, read_prior_messages=reader,
            message_source='sdk_pending_queue')

    def run_checked(self, project_path=None, *, sink=None, note='', probe=None,
                    read_messages=True) -> dict:
        """
        契约化求解入口：提交求解，并返回**结构化运行结论**。

        与 :meth:`run` 的区别（见 ``cst_solver.run_contract``）：

        - :meth:`run` 只把 VBA 交下去、返回 ``None`` —— 「返回了」不代表「算完了」；
        - 本方法在提交**前后各取一次结果指纹**，并要求
          「提交未抛异常 + CST 消息完整读取且无非 INFO + 结果存在 + 结果指纹发生变化」
          **同时成立**才算 API 观察 ``status='succeeded'``，并非原生/数值验收，否则如实给出
          ``failed`` / ``unverified``。

        ⚠️ ``run()`` 的行为**一字未改**（仍返回 ``None``），本方法是 opt-in 的
        契约入口；``results_changed`` 是必要条件而非充分条件，真机验收方案见 docs/REAL_CST_ACCEPTANCE.md。

        :param project_path: str 可选, ``.cst`` 工程路径；默认从 ``cst_file`` 推断
            （取不到时结论落到 ``unverified``，不会假装成功）
        :param sink: 对象 可选, 有 ``write(record) -> path`` 的落盘器；
            默认写工程目录下的 ``run_contract.jsonl``
            （CST 消息读取即清空，不落盘就事后无据可查）
        :param note: str, 本次运行备注，写进记录
        :param probe: 可调用 可选, 自定义结果指纹探测函数
        :param read_messages: bool, 是否在提交前记录旧队列、提交后记录当前队列（默认 True）；False 时
            messages_state=not_read、messages_clean=None，不满足成功契约的消息条件
        :return: dict, 见 :meth:`cst_solver.run_contract.RunContract.after_submit`
        """
        from cst_solver.run_contract import (
            JsonlSink, RunContract, project_path_of, run_log_path,
        )

        path = project_path or project_path_of(self)
        if sink is None and path:
            sink = JsonlSink(run_log_path(path))
        contract = RunContract(path, probe=probe, sink=sink, tag='setup.run_checked')
        reader = self.get_messages if read_messages else None
        return contract.run_and_record(self.run, read_messages=reader, note=note,
                                       read_prior_messages=reader,
                                       message_source='sdk_pending_queue')

    def update(self):
        """Refresh affected history and retain surviving parametric results."""
        updated = self.cst_file.model3d.RebuildOnParametricChange(False, False)
        if not updated:
            raise RuntimeError('CST parameter-only history update failed')
        get_guard_state(self).mark_rebuilt()

    def configure_fem_solver(self, accuracy='1e-6', mesh_adaption=True, sweep_method='General purpose'):
        """Configure CST general purpose tetrahedral F solver; never run it."""
        from cst_solver.expressions import check_vba_text
        if not check_vba_text(str(accuracy)).ok or type(mesh_adaption) is not bool:
            raise ValueError('Explicit accuracy and boolean mesh_adaption required')
        if sweep_method not in ('General purpose', 'Discrete samples only'):
            raise ValueError('Unsupported FEM sweep method')
        flag = 'True' if mesh_adaption else 'False'
        code = ('ChangeSolverType "HF Frequency Domain"\nWith FDSolver\n'
                f' .SetMethod "Tetrahedral", "{sweep_method}"\n'
                f' .AccuracyTet "{accuracy}"\n .Stimulation "All", "All"\n'
                f' .MeshAdaptionTet "{flag}"\n .SweepConsiderAll "True"\nEnd With')
        self.cst_file.model3d.add_to_history('General purpose FEM solver', code)

    def configure_fd_linear_solver(self, settings):
        """Sparse linear controls; no Reset/rebuild/solve or promised fallback."""
        from cst_automation.fd_linear import linear_solver_code
        from cst_automation.settings_history import history_caption
        code = linear_solver_code(settings)
        caption = history_caption('FDSolver linear controls', code)
        self.cst_file.model3d.add_to_history(caption, code)
        return {'requested': dict(settings), 'native_commands': code, 'submitted': True,
                'history_caption': caption,
                'readback_verified': False, 'result_preservation_verified': False,
                'direct_fallback_verified': False}

    def configure_fd_parallelization(self, settings):
        """Set sparse FDSolver CPU controls; no reset, GPU change, save or solve.

        enabled is boolean; threads and cpu_devices are positive integers.
        CPU devices mean sockets, not threads. Omitted settings are preserved.
        The configuration receipt does not establish actual execution parallelism.
        """
        from .frequency import configure_fd_parallelization
        return configure_fd_parallelization(self, settings)

    def configure_fd_frequency(self, settings):
        """Append typed F-solver sample/adaptation intervals and sparse sweep controls.

        Separate solve samples, mesh-adaptation points and interpolated outputs.
        Set start or stop to None or "" on non-Single intervals to inherit
        the corresponding model frequency limit. Keep both keys explicit.
        No solver reset/selection, rebuild, save or solve; readback is unverified.
        Only explicit replace_intervals=True replaces existing interval rows.
        """
        from .frequency import configure_fd_frequency
        return configure_fd_frequency(self, settings)

    def configure_fd_solver(self, accuracy='-60'):
        """
        配置频域求解器

        :param accuracy: str, 求解精度（dB），默认 '-60'
        """
        f1 = f"""With FDSolver
     .Reset
     .Accuracy "{accuracy}"
     .CalculateAllModes "True"
     .DetermineFreq "False"
End With"""
        self.cst_file.model3d.add_to_history("FDSolver Config", f1)

    def configure_eigenmode_solver(self, n_modes=3, frequency='1.0'):
        """
        配置本征模求解器

        :param n_modes: int, 求解模式数
        :param frequency: str/float, 搜索频率中心
        """
        f1 = f"""With EigenmodeSolver
     .Reset
     .NumberModes "{n_modes}"
     .Frequency "{frequency}"
End With"""
        self.cst_file.model3d.add_to_history("EigenmodeSolver Config", f1)

    def exclude_simulation(self, name, component='component1'):
        """
        将指定实体排除出仿真计算
        保留原函数名以兼容旧代码

        :param name: str, 需排除的实体名称
        :param component: str, 归属组件
        """
        f1 = f"""Group.AddItem "solid${component}:{name}", "Excluded from Simulation\""""
        self.cst_file.model3d.add_to_history(
            'Excluded from Simulation ' + name, f1)

    def exclude_from_simulation(self, name, component='component1'):
        """
        排除实体（蛇形命名）
        等同于 exclude_simulation()
        """
        self.exclude_simulation(name, component)

    # ================================================================
    # 补充求解器: IESolver, AsymptoticSolver, ParameterSweep, Optimizer
    # ================================================================

    def configure_ie_solver(self, accuracy='-30',
                            use_fast_frequency_sweep=True):
        """
        配置积分方程求解器 (IESolver)

        :param accuracy: str, 求解精度（dB），默认 '-30'
        :param use_fast_frequency_sweep: bool, 是否使用快速频率扫描
        """
        sweep = "True" if use_fast_frequency_sweep else "False"
        f1 = f"""With IESolver
     .Reset
     .Accuracy "{accuracy}"
     .UseFastFrequencySweep "{sweep}"
End With"""
        self.cst_file.model3d.add_to_history("IESolver Config", f1)

    def configure_asymptotic_solver(self, accuracy='-30'):
        """
        配置渐近求解器 (AsymptoticSolver)
        适用于电大尺寸问题的高频近似求解

        :param accuracy: str, 求解精度（dB），默认 '-30'
        """
        f1 = f"""With AsymptoticSolver
     .Reset
     .Accuracy "{accuracy}"
End With"""
        self.cst_file.model3d.add_to_history("AsymptoticSolver Config", f1)

    def configure_parameter_sweep(self, sequence='', start=True):
        """
        配置参数扫描（简单版）

        :param sequence: str, 要启用的已有扫描序列名；空字符串保留原选择
        :param start: bool, 是否立即启动扫描
        """
        if sequence != '':
            from .sweep import validate_sequence_name
            validate_sequence_name(sequence)
            f1 = f'''With ParameterSweep
     .EnableSequence "{sequence}", "True"
End With'''
            self.cst_file.model3d.add_to_history("ParameterSweep", f1)
        if start:
            self.start_parameter_sweep()

    # ================================================================
    # ParameterSweep 增强版（参考 py4cst-ccly）
    # ================================================================

    def add_parameter_sweep_sequence(self, sequence_name='sweep1'):
        """
        添加参数扫描序列

        :param sequence_name: str, 序列名称
        """
        from .sweep import validate_sequence_name
        validate_sequence_name(sequence_name)
        f1 = f"""With ParameterSweep
     .AddSequence "{sequence_name}"
End With"""
        self.cst_file.model3d.add_to_history(f"ParamSweep Seq: {sequence_name}", f1)

    def add_sweep_parameter_samples(self, seq_name, param_name,
                                     lower_bound, upper_bound, num_steps,
                                     logarithmic=False):
        """Add native linear/logarithmic endpoint-inclusive samples; never solve.

        num_steps is the number of samples (at least two), not intervals.
        Logarithmic bounds must be positive. Legacy calls remain linear and
        accept finite decimal/scientific numeric-string bounds.
        """
        from .sweep import samples_command
        code = ('With ParameterSweep\n'
                + samples_command(seq_name, param_name, lower_bound, upper_bound,
                                  num_steps, logarithmic,
                                  allow_numeric_strings=True) + '\nEnd With')
        self.cst_file.model3d.add_to_history(f'ParamSweep sampled: {param_name}', code)

    def configure_sweep(self, sequence_name, parameters, replace_all=False):
        """Configure mixed linear/logarithmic/discrete axes atomically; no solve."""
        from .sweep import sweep_code
        code=sweep_code(sequence_name, parameters, replace_all)
        from cst_automation.settings_history import history_caption
        self.cst_file.model3d.add_to_history(history_caption('Parameter sweep configuration', code), code)

    def add_sweep_parameter_arbitrary_points(self, seq_name, param_name, points):
        """Configure finite discrete scan points; never starts the solver."""
        from .sweep import points_command
        code = 'With ParameterSweep\n' + points_command(seq_name, param_name, points) + '\nEnd With'
        self.cst_file.model3d.add_to_history(f'ParamSweep discrete: {param_name}', code)

    def configure_discrete_sweep(self, sequence_name, parameters, replace_all=False):
        """Validate all axes, then configure one sweep; never starts it."""
        from .sweep import discrete_sweep_code
        code = discrete_sweep_code(sequence_name, parameters, replace_all)
        from cst_automation.settings_history import history_caption
        self.cst_file.model3d.add_to_history(history_caption('Discrete parameter sweep', code), code)

    def start_parameter_sweep(self):
        """原生启动扫描；不放入 History 事务，避免嵌套宏上下文错误。"""
        self.cst_file.model3d.ParameterSweep.Start()

    def configure_optimizer(self, *, parameters, goals, max_evaluations, domain_accuracy=0.01):
        """Replace native 3D Optimizer settings without changing geometry or starting."""
        from cst_solver.native import execute_vba
        from .optimizer import optimizer_code
        code = optimizer_code(parameters=parameters, goals=goals, max_evaluations=max_evaluations,
                              domain_accuracy=domain_accuracy)
        execute_vba(self.cst_file, code, target='model3d')
        return {'configured': True, 'optimizer': 'Trust_Region', 'started': False,
                'parameter_readback_verified': True, 'goal_readback_verified': False}

    def add_optimizer_goal(self, name, goal_type, operator, target, weight=1.0):
        """Retired legacy signature lacks the required native goal result and band."""
        raise ValueError('Use configure_optimizer with the full 1DC goals and frequency bands')

    def add_optimizer_parameter(self, param_name, min_val, max_val):
        """Retired legacy signature lacks the required explicit initial value."""
        raise ValueError('Use configure_optimizer with explicit min, max and initial values')

    def start_optimizer(self, *, parameters=None):
        """Start previously configured Optimizer on the explicit 3D handle."""
        get_guard_state(self).check_before_run()
        from cst_solver.native import execute_vba
        from .optimizer import start_code
        return execute_vba(self.cst_file, start_code(parameters), target='model3d')

    def configure_eigenmode_solver_ext(self, n_modes=3, frequency='1.0',
                                        method='AKS', mesh_type='Tetrahedral'):
        """
        配置本征模求解器（扩展版，支持更多参数）

        :param n_modes: int, 求解模式数
        :param frequency: str/float, 搜索频率中心
        :param method: str, 求解方法 'AKS'/'JDM'/'Subspace'
        :param mesh_type: str, 网格类型 'Tetrahedral'/'Hexahedral'
        """
        f1 = f"""With EigenmodeSolver
     .Reset
     .NumberModes "{n_modes}"
     .Frequency "{frequency}"
     .MethodType "{method}"
     .MeshType "{mesh_type}"
End With"""
        self.cst_file.model3d.add_to_history("EigenmodeSolver Config", f1)

    # ================================================================
    # IESolver 增强（参考 py4cst-ccly）
    # ================================================================

    def configure_ie_solver_ext(self, accuracy='-30',
                                 use_fast_frequency_sweep=True,
                                 mesh_type='Tetrahedral',
                                 max_frequency_samples=100):
        """
        配置积分方程求解器（增强版）

        :param accuracy: str, 精度 (dB)
        :param use_fast_frequency_sweep: bool, 快速频率扫描
        :param mesh_type: str, 网格类型
        :param max_frequency_samples: int, 最大频率采样数
        """
        sweep = 'True' if use_fast_frequency_sweep else 'False'
        f1 = f"""With IESolver
     .Reset
     .Accuracy "{accuracy}"
     .UseFastFrequencySweep "{sweep}"
     .MeshType "{mesh_type}"
     .MaxFreqSamples "{max_frequency_samples}"
End With"""
        self.cst_file.model3d.add_to_history("IESolver Config (ext)", f1)

    # ================================================================
    # SolverParameter — 求解器通用参数微调
    # ================================================================

    def set_solver_parameter(self, **kwargs):
        """
        设置求解器通用参数（通过 SolverParameter 对象）
        支持任意键值对参数:

        常用参数:
            - MaxNumberOfIterations: int
            - RelativeResidual: float
            - FrequencySamples: int
            - AccuracyHex: float (六面体精度)
            - AccuracyTet: float (四面体精度)

        示例:
            >>> app.set_solver_parameter(MaxNumberOfIterations=50,
            ...                          RelativeResidual=1e-6)
        """
        params = ""
        for key, value in kwargs.items():
            params += f'     .{key} "{value}"\n'
        f1 = f"""With SolverParameter
     .Reset
{params}End With"""
        self.cst_file.model3d.add_to_history("SolverParameter Config", f1)

    def set_max_iterations(self, max_iter):
        """
        设置求解器最大迭代次数

        :param max_iter: int, 最大迭代次数
        """
        self.set_solver_parameter(MaxNumberOfIterations=max_iter)

    def set_residual(self, residual):
        """
        设置求解器相对残差

        :param residual: float, 相对残差
        """
        self.set_solver_parameter(RelativeResidual=residual)
