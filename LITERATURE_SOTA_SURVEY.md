# Literature and SOTA Survey

## Data Detective

### 1. Data Interpreter: An LLM Agent for Data Science

**Authors:** Hong et al.  
**Year:** 2024  
**Paper:** https://arxiv.org/abs/2402.18679

Data Interpreter is an end-to-end LLM agent for data-science tasks. It uses hierarchical graph modeling to break complex problems into smaller dependent subproblems and programmable nodes to generate, refine, and verify code. This work is relevant to Data Detective because our system will also decompose data-analysis questions into executable steps.

### 2. InfiAgent-DABench: Evaluating Agents on Data Analysis Tasks

**Authors:** Hu et al.  
**Year:** 2024  
**Paper:** https://arxiv.org/html/2401.05507v1

InfiAgent-DABench is a benchmark for evaluating LLM agents on data-analysis tasks that require code generation and execution. It emphasizes measuring actual analytical results instead of evaluating only the quality of generated explanations. This motivates Data Detective’s use of labeled test cases and executable evaluation metrics.

### 3. Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL Workflows

**Authors:** Lei et al.  
**Year:** 2024/2025  
**Paper:** https://arxiv.org/abs/2411.07763

Spider 2.0 evaluates language models on realistic enterprise text-to-SQL workflows involving complex schemas, metadata, multiple SQL queries, and database environments. The work shows that real-world data analysis requires more than simple text-to-SQL generation. It motivates Data Detective’s use of schema inspection, query execution, and multi-step reasoning.

### 4. SQL-CRAFT: Text-to-SQL through Interactive Refinement and Enhanced Reasoning

**Authors:** Xia et al.  
**Year:** 2024  
**Paper:** https://arxiv.org/abs/2402.14851

SQL-CRAFT introduces an interactive correction loop in which an LLM interacts with a database, receives execution feedback, and refines generated SQL. It also uses Python-enhanced reasoning. Data Detective applies a similar approach by executing generated analysis and checking or correcting errors before producing the final answer.

### 5. DataSciBench: An LLM Agent Benchmark for Data Science

**Authors:** Zhang et al.  
**Year:** 2025  
**Paper:** https://arxiv.org/html/2502.13897

DataSciBench evaluates LLM capabilities across data-science tasks using a Task–Function–Code framework. Its programmatic evaluation checks code-execution outcomes and supports rigorous ground-truth generation. This informs Data Detective’s use of labeled evaluation cases and executable checks for analysis results.

### 6. DABstep: Data Agent Benchmark for Multi-Step Reasoning

**Year:** 2025  
**Paper:** https://arxiv.org/html/2506.23719v1

DABstep evaluates data agents on multi-step reasoning tasks that require dependent actions and intermediate results. It supports evaluating complete agent workflows rather than isolated answers. Data Detective similarly evaluates planning, tool use, analysis, and final explanation together.

### 7. BAPPA: Benchmarking Agents, Plans, and Pipelines for Automated Text-to-SQL Generation

**Year:** 2025  
**Paper:** https://arxiv.org/abs/2511.04153

BAPPA studies how agent design, planning, and end-to-end pipelines affect automated text-to-SQL generation. It motivates comparing different agent architectures in addition to comparing different LLMs. Data Detective will compare direct prompting, single-agent tool use, and the Planner–Executor–Critic architecture.

### 8. Qwen2.5-Coder Technical Report

**Authors:** Hui et al.  
**Year:** 2024  
**Paper:** https://arxiv.org/abs/2409.12186

Qwen2.5-Coder is an open-source code-focused model family evaluated on code generation, reasoning, completion, and repair. It is relevant as a candidate open-source model for generating SQL and Python analysis code. Data Detective can compare its performance with hosted LLMs using the same datasets and evaluation cases.
