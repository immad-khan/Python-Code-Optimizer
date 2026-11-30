# VeriFlow UML & Architecture Diagrams (`draw.io`)

This folder contains publication-ready **draw.io (`.drawio` XML)** diagrams for the **VeriFlow Python Code Optimizer**, formatted in crisp academic UML style (monochrome black-and-white strokes, standard UML 2.5 compartments, combined fragments, and layered architecture containers) for direct inclusion in reports, theses, and documentation.

---

## Included Diagram Files

| File | Diagram Type | Tabs / Scope |
| :--- | :--- | :--- |
| **`architecture_diagram.drawio`** | **Software Architecture Diagram** (`Figure 3.1`) | Layered 4-tier architecture (`Presentation Layer`, `Runtime & Bridge Layer`, `Optimization & Verification Layer`, and `Model Weights & Empirical Dataset Layer`) with external `Developer` and `ML Researcher` actors and offline artifact store. |
| **`sequence_diagram.drawio`** | **Sequence Diagram (SD) & System Sequence Diagram (SSD)** (`Figure 2.7`) | **Tab 1 — `SD: Full Optimization Sequence`**: 7-lifeline internal interaction across `Developer`, `:App / useOptimizer`, `:pyodide.worker`, `engine_05: run_pipeline()`, `:StaticAnalyzer`, `engine_04: optimize() & COST_MODEL`, and `engine_02: differential_test & ab_guard` with `loop` and `alt` frames.<br>**Tab 2 — `SSD: Developer Optimizes Code`**: Black-box System Sequence Diagram between `:Developer` and `:System` with `Main Flow`, `Alt-1` (no speedup / revert), and `E1` (`SyntaxError` / timeout). |
| **`class_diagram.drawio`** | **UML Class Diagram** (`Figure 3.2`) | Real repository classes, attributes (`+` / `-`), methods, stereotypes, and relationships (`1 owns 2`, `1 contains 0..*`, `1 computes 1..*`, `«use»`, `«serializes»`, `«exports float32 weights»`). |
| **`working_flow_diagram.drawio`** | **Working Flow / Activity Diagram** (`Figure 3.3`) | Side-by-side UML Activity flows for **Online Code Optimization (`run_pipeline`)** and **Offline Neural Cost Model Training (`ml/`)**, linked by embedded weight export. |

---

## Source-to-Diagram Class Traceability (`class_diagram.drawio`)

Every class, module, attribute, and method in `class_diagram.drawio` corresponds directly to the repository source code:

- **`src/components/Results.tsx`**: `ResultsBoundary` (`state`, `props`, `getDerivedStateFromError`, `componentDidUpdate`, `render`)
- **`src/engine/types.ts`**: `PipelineResult`, `Variant`, `PerFunction`, `NeuralModelSummary`, `ChangeStatus`
- **`src/engine/engine_05_pipeline.py`**: `engine_05_pipeline` (`run_pipeline`, `consistency_check`, `contest_template`, `bench_changed`, `_callable_defs_by_name`, `_cx_from_rank`)
- **`src/engine/engine_04_optimize.py`**: `engine_04_optimize` (`COST_MODEL`, `_BEAM_WIDTH_NN`, `optimize`, `extract_rewrite_features`, `_verify_candidate`, `_auto_verify_zero_arg_stdin`, `_ab_guard_stdin`, `_resolve_callable_owner`) and `_NeuralCostEvaluator` (`mean`, `std`, `W1_T`, `b1`, `W2_T`, `b2`, `Ws_T`, `W3_T`, `b3`, `predict_features`, `score_trees`, `_gelu`)
- **`src/engine/engine_03_rules.py`**: `_Phases` (`marks`, `rows`, `done`) and `_NameSubst(ast.NodeTransformer)` (`mapping`, `_shadow`, `visit_Name`, `visit_Lambda`, `visit_ListComp`, `_is_shadowed`)
- **`src/engine/engine_02_runtime.py`**: `Change` (`title`, `detail`, `fn`, `before`, `after`, `kind`, `status`, `message`, `rule`, `verification`, `ab`, `neural`, `portable`, `to_json`)
- **`src/engine/engine_01_foundation.py`**: `StaticAnalyzer` (`tree`, `functions`, `fn_cost`, `fn_space`, `fn_notes`, `set_like`, `analyze`, `function_cost`, `stmts_cost`, `expr_cost`, `iter_count`, `recursion_info`, `is_memoized`, `_is_amortized_inner_while`), `Cx` (`p`, `l`, `e`, `fact`, `key`, `rank`, `is_const`, `__mul__`, `__or__`, `__str__`), and `ExecResult` (`ok`, `error`, `stdout`, `times`, `namespace`)
- **`ml/train_cost_model.py`**: `NeuralCostMLP` (`params`, `m`, `v`, `step_t`, `forward`, `loss_and_grads`, `step_adamw`)

---

## How to Open & Export High-Resolution PNG / PDF / SVG

1. **Web ([app.diagrams.net](https://app.diagrams.net))**:
   - Go to **File → Open from → Device...** and select any `.drawio` file in `diagrams/`.
   - Export via **File → Export as → PNG / SVG / PDF** (set **Zoom: 300%** or **300 DPI** and check **Selection / Crop** for Word / LaTeX reports).
2. **VS Code / Cursor**:
   - Install the `hediet.vscode-drawio` (**Draw.io Integration**) extension and click any `.drawio` file directly in the explorer.
