# AI-Native Software Development Lifecycle (ASDLC)

This matrix outlines agent-first development cycle in Cursor, pairing the optimal reasoning model and editor environment into a single, unified `algorithm(mode)` execution pathway.

---

## The ASDLC Matrix

| Activity | Algorithm | Very Brief Activity Description |
| :--- | :--- | :--- |
| **1. Concepts** | `claude-fable-5-thinking-high(Ask Mode)` | Brainstorming high-level domain tasks, application objectives, and logic boundaries safely with a read-only context. |
| **2. Architecture & Discovery** | `claude-fable-5-thinking-high(Plan Mode)` | Examining domain applicability, mapping service boundaries, and drafting the communication topology. |
| **3. Document Existing Codebase** | `claude-sonnet-5-thinking-high(Plan Mode)` | Analyzing legacy prototypes to construct highly structured `.cursor/rules/*.mdc` and schemas to serve as strict agent guardrails. |
| **4. Coding** | plan with `cursor-grok-4.5-high(Plan Mode)`, execute with `composer-2.5-fast(Agent Mode)` | Formulating the exact logic steps into a static blueprint file, then executing file-writes against it. |
| **5. Verification & Testing** | `composer-2.5-fast(Agent Mode)` | Instructing the agent to run compilers, linters, and tests in the terminal to verify and self-correct its output before handoff. |
| **6. Debugging** | `cursor-grok-4.5-high(Debug Mode)` | Targeted debugging of runtime tracebacks by automatically injecting diagnostic telemetry, running tests, and surgical patching. |

---

## Phase Deep-Dive

### 1. Concepts
* **The Goal:** Define the "what" and the "why" of the application. 
* **Execution:** Using `claude-fable-5-thinking-high` in **Ask Mode** keeps the session read-only. It taps into Fable's industry-leading logical depth for abstract brainstorming. Because there is no file-writing overhead, this is a highly fast, cost-effective way to lock down application requirements before touching the filesystem.
* **Why this algorithm:** `claude-fable-5-thinking-high` features Anthropic's deepest logical and conceptual reasoning engine. It excels at parsing abstract human instructions and synthesizing unstructured ideas without defaulting to rigid code boilerplate.
* **Why this mode:** **Ask Mode** runs purely read-only and ignores local environment state. This saves your context tokens, ensures maximum speed, and prevents the LLM from accidentally generating or modifying files when you only want to brainstorm.

### 2. Architecture & Discovery
* **The Goal:** Translate the concept into concrete technical blueprints (services, communication protocols, network boundaries).
* **Execution:** Fable 5 evaluates your domain and maps out the services in **Plan Mode**. The output of this phase is a high-level architectural document detailing the microservices structure and API communication.
* **Why this algorithm:** `claude-fable-5-thinking-high` has superior system-level structural synthesis, allowing it to translate loose requirements into strict multi-service topologies, communication protocols, and network boundaries with mathematical-grade logic.
* **Why this mode:** **Plan Mode** forces the model to draft a structured Markdown layout of the services and file paths. It presents this draft for your review and critique before committing to any file generation.

### 3. Document Existing Codebase
* **The Goal:** Reverse-engineer any legacy prototypes, previous releases, or draft code into structured rules specifically optimized for AI agents to follow.
* **Execution:** `claude-sonnet-5-thinking-high` is uniquely suited here due to its massive 1-million-token context window and highly aggressive prompt caching. It digests the legacy code and outputs strict, conditional `.cursor/rules/*.mdc` files and JSON schemas. This builds the "jigs and molds" that prevent downstream coding models from hallucinating.
* **Why this algorithm:** `claude-sonnet-5-thinking-high` holds a massive 1-million-token context window paired with highly cost-effective prompt caching (90% cost reduction on cached reads). It is the only frontier-class model that can digest an entire prototype repository on every turn without destroying your API budget.
* **Why this mode:** **Plan Mode** is designed for structured drafting. It allows the model to map out complex file relationships first and output precise, conditional `.cursor/rules/*.mdc` structures in a reviewable draft format.

### 4. Coding (The Grok 4.5 & Composer 2.5 Handoff)
* **The Goal:** Implement new features based on the documentation from Phase 3 and a direct prompt.
* **Execution:** This is a two-step process contained within a single phase:
  * **The Plan (Grok):** You launch **Plan Mode** using `cursor-grok-4.5-high`. Because of Grok's deep first-principles logical reasoning, it reads your Phase 3 rules and plans out the exact, step-by-step changes, writing them into a root `implementation_plan.md` file.
  * **The Execution (Composer):** You switch the tool to `composer-2.5-fast` in **Agent Mode**. Composer reads `implementation_plan.md` and uses its high-speed localized pattern-matching to rapidly write the actual files, importing components and mimicking existing styles with extreme accuracy.
* **Why this algorithm:** We use a split-brain layout. `cursor-grok-4.5-high` (trained on developer-to-IDE trace data) handles the complex logical mapping and file routing from first principles. `composer-2.5-fast` (highly speed-optimized) takes over for fast, cheap, contextual file-writing and local pattern replication.
* **Why this mode:** **Plan Mode** for Grok locks down the execution step-by-step into a physical file (`implementation_plan.md`) so the design remains static. **Agent Mode** for Composer grants the engine write access to the filesystem and terminals, enabling rapid, autonomous multi-file execution.

### 5. Verification & Testing
* **The Goal:** Put the agent in a deterministic feedback loop to prove the code actually works before you review it.
* **Execution:** Run `composer-2.5-fast` in **Agent Mode** and instruct it to run your local test commands (e.g., `npm test`, `pytest`, or `helm lint`) in the terminal. If any tests fail, the agent captures the console logs, makes corrective edits directly to the code, and runs the command again until the build passes.
* **Why this algorithm:** `composer-2.5-fast` is extremely lightweight and highly integrated with local shell execution. Its speed and low cost make it the perfect engine to run dense, repetitive, and automated feedback loops.
* **Why this mode:** **Agent Mode** is essential because it allows the model to actively run shell commands in your integrated terminal, capture the console errors directly, and edit files autonomously to fix compiler/test errors in a self-correcting loop.

### 6. Debugging
* **The Goal:** Surgically isolate and fix edge-case runtime failures and tracebacks.
* **Execution:** When a bug inevitably slips through to runtime, switch to `cursor-grok-4.5-high` in **Debug Mode**. Instead of blindly guessing patches, the model generates diagnostic hypotheses, injects temporary telemetry code into your files, runs the application to capture the actual state at crash-time, resolves the bug, and cleanly removes the temporary logs before saving.
* **Why this algorithm:** `cursor-grok-4.5-high` possesses advanced diagnostic capabilities trained on actual software debugging flows. It excels at identifying the underlying cause of a trace-back instead of simply patching surface symptoms.
* **Why this mode:** **Debug Mode** automates the scientific debugging method. It allows the model to inject temporary telemetry logs, trigger the test suite via terminal commands, read active variables at crash-time, and automatically strip out its diagnostic telemetry once the fix is applied.