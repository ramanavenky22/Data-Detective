# AI Novelty & Feasibility Audit

## AI Critique Summary

Data Detective addresses a relevant and technically meaningful problem: improving the reliability of LLM-based data analysis through executable tools, structured planning, and iterative verification. However, the general idea of using an LLM agent to analyze datasets is already an active and crowded research area.

Recent systems and benchmarks, including Data Interpreter, InfiAgent-DABench, Spider 2.0, SQL-CRAFT, DataSciBench, and DABstep, have explored related capabilities such as task decomposition, code generation, text-to-SQL, execution feedback, multi-step reasoning, and programmatic evaluation. Therefore, the Planner–Executor–Critic architecture by itself should not be presented as a completely new research contribution.

The project’s strongest potential contribution is its focus on **evaluation-first, evidence-backed data investigation**. Data Detective can become more distinctive by explicitly measuring whether final claims are supported by executed computations, whether data-quality issues are correctly identified, and whether the agent can recover from incorrect or incomplete analyses.

## Novelty Assessment

- **Low novelty** as a general-purpose LLM data-analysis agent.
- **Moderate novelty** as a controlled comparison of multiple agent architectures.
- **Moderate-to-high novelty potential** if the project develops a rigorous evaluation framework for evidence consistency, data-quality detection, and recovery from analytical errors.

The most defensible research question is:

> Does an evaluation-first Planner–Executor–Critic architecture improve the correctness, evidence consistency, and recoverability of LLM-based structured-data investigations compared with direct prompting and single-agent tool use?

This question is narrow, measurable, and feasible for a semester-long project.

## Red Ocean Risks

The main oversaturated areas are:

1. **Generic chatbot data analysis:** Many systems already allow users to upload a CSV and ask questions in natural language.
2. **Basic text-to-SQL generation:** Translating natural-language questions into SQL is a well-studied problem.
3. **LLM code generation:** Generating pandas, NumPy, or visualization code is not sufficient by itself to establish novelty.
4. **Multi-agent terminology:** Calling a system Planner–Executor–Critic does not automatically make the architecture novel because similar patterns are common in agent research.
5. **Automatic visualization:** Producing charts from tabular data should be treated as a supporting feature rather than the primary contribution.

## Recommended Differentiation

The project should emphasize:

- Correctness of final answers against executable ground truth.
- Whether explanations are supported by executed evidence.
- Detection of data-quality problems before downstream analysis.
- Comparisons between direct prompting, single-agent tool use, and Planner–Executor–Critic configurations.
- Recovery from failed or incorrect execution attempts.
- Efficiency metrics such as tool calls, retries, runtime, and token usage.
- Deliberately corrupted datasets for robustness testing.
- An inspectable execution trace containing plans, code, outputs, and corrections.

The project should not claim to have invented LLM-based data analysis or the Planner–Executor–Critic pattern. Its contribution should instead be framed as a systematic, evaluation-driven study of reliability.

## Feasibility Assessment

The project is feasible for a semester if the team limits the system to CSV files and small relational databases. A 50-task evaluation suite is realistic if the tasks are manually designed and validated. Comparing three language models is also feasible if the team uses a consistent task format and limits the number of experimental configurations.

The most important feasibility requirements are:

- A restricted code-execution environment.
- A standardized task format.
- Manually verified ground-truth answers.
- Consistent logging of plans, code, outputs, and errors.
- A limited set of supported data types and operations.
- A fallback strategy for tasks that a model cannot complete.

The team should prioritize a reliable end-to-end prototype over supporting every possible data-analysis operation.

## Recommended Minimum Viable Project

The minimum viable system should include:

1. CSV upload and schema inspection.
2. Natural-language question input.
3. Planner-generated analysis steps.
4. Python or SQL execution.
5. Critic-based error detection and retry.
6. Evidence-backed final responses.
7. At least 50 benchmark tasks.
8. Direct-prompting and single-agent baselines.
9. Accuracy, execution success, evidence consistency, and recovery metrics.

Advanced features such as complex statistical testing, multiple database engines, real-time data sources, and sophisticated visual analytics should only be added after the core evaluation pipeline works reliably.

## Overall AI Assessment

**Overall rating: Feasible and technically meaningful, with moderate novelty.**

The project is not novel merely because it uses an LLM to analyze data. Its research value will depend on the quality of its evaluation methodology and the strength of its evidence-grounding and error-recovery experiments.

A strong final project should demonstrate that the complete Planner–Executor–Critic system:

- Produces more accurate answers than direct prompting.
- Generates fewer unsupported claims.
- Detects more data-quality problems.
- Recovers from failed executions more effectively.
- Provides better evidence traces.
- Does so with acceptable computational cost.

A weak final project would only demonstrate that an LLM can generate SQL, Python code, or charts from a CSV file, since those capabilities are already widely available.

## Final Recommendation

Proceed with the project, but frame it as:

> **An empirical evaluation of reliability mechanisms for LLM-based structured-data investigation.**

This framing is more defensible than presenting Data Detective as a completely new data-analysis agent. It gives the project a clear research question, measurable outcomes, and a feasible semester-long implementation plan.
