<!-- 00: System Initialization -->

![Ajaykumar · Artificial Intelligence, Systems Engineering and Optimization](assets/profile/hero-banner.svg)

# Ajaykumar Mallameeda

**Artificial Intelligence · Systems Engineering · Optimization**

GitHub display name **Ajaykumar** · **@Ajaykumar-Mallameeda**

## 01 — Engineer Profile

<p align="center"><img src="assets/profile/ascii-portrait.gif" width="360" alt="Animated ASCII portrait of Ajaykumar Mallameeda"></p>

[View the static ASCII portrait](assets/profile/ascii-portrait.png)

![IIT Palakkad · Computer Science & Engineering](assets/profile/identity-card.svg)

I’m a Computer Science & Engineering student at IIT Palakkad. I build intelligent computational systems that combine learning, optimization and software engineering. I care about clean architecture and being able to explain the decisions behind it.

![](assets/profile/section-divider.svg)

## 02 — Flagship System

### Distributed Maritime Route Optimization Platform

**Functional prototype · Team project · Public WorldSmall scope**

![WorldSmall maritime network design with a conceptual route trace](assets/projects/maritime/worldsmall.svg)

Liner shipping network design involves choosing which services to operate, how often to sail them and how to route cargo through the resulting network. In **Liner-Worldsmall**, an orchestrator partitions the problem across regional agents. A hierarchical genetic algorithm searches service and frequency choices. Network reconciliation applies a PuLP/CBC mixed-integer model, and the coordinator reviews the regional results alongside the reconciled network ledger.

![The orchestrator dispatches regional agents, reconciles the network and sends updates through FastAPI WebSockets to React](assets/projects/maritime/architecture.svg)

*Original WorldSmall architecture illustration.* FastAPI streams orchestrator events over WebSockets to the React/Vite visualization. The public exhibit covers the WorldSmall implementation and its recorded artifacts.

**Stack** — Python, hierarchical GA, MILP, PuLP/CBC, FastAPI, WebSocket, React and Vite.

[Explore Liner-Worldsmall](https://github.com/Ajaykumar-Mallameeda/Liner-Worldsmall)

## 03 — Engineered Systems

### HaloIsland

**Functional prototype · Source-only Windows overlay**

![Selected HaloIsland presentation paths across an idle line, compact pill and expanded panel](assets/projects/haloisland/states.svg)

HaloIsland explores how a native Windows overlay can present activity without taking over the desktop. C# state logic governs the idle line, compact pill and expanded panel, with hover dwell, leave grace and explicit pinning. The repository separates those interaction rules from Win32 hosting and Windows composition rendering and includes a harness and measurement infrastructure. The published prototype documentation scopes testing to the primary monitor.

[Explore HaloIsland](https://github.com/Ajaykumar-Mallameeda/HaloIsland)

### Intelligent Traffic Flow Management System

**Team functional prototype with integration requirements**

![Example Python allocator writes three green durations to a shared timing file polled by Unity](assets/projects/traffic/timing-flow.svg)

This Unity/C# simulation studies adaptive signal timing at one intersection. An example Python allocator converts lane counts into green durations. The Unity reader polls a timing file, so the writer and reader need a shared path and a configured scene. I contributed to the simulation architecture and Unity implementation, as documented by the team.

[Explore the traffic simulation and team roles](https://github.com/Ajaykumar-Mallameeda/Intelligent-Traffic-Flow-Management-System)

![](assets/profile/section-divider.svg)

## 04 — Research & Development

### RL Liner Shipping Engine

**Research experiment · Team project**

![Graph-encoded network state informs an LSTM service policy, with flow evaluation feeding the next environment observation](assets/projects/rl-shipping/policy-loop.svg)

This experiment casts shipping-network design as sequential service construction in a Python Gymnasium environment. A PyTorch encoder uses graph attention and an LSTM decoder generates service actions. The environment adds a proposed service, evaluates the resulting network through multi-commodity flow and returns a reward and updated state. Training uses clipped PPO and includes a CUDA-aware PyTorch path.

[Explore RL Liner Shipping](https://github.com/Ajaykumar-Mallameeda/RL_LINER_SHIPPING)

### Diabetic Retinopathy Detection

**Research experiment · Academic image grading**

![Fundus image preprocessing leads to classical features with SVM or KNN and a separate PyTorch classifier path](assets/projects/retinopathy/model-paths.svg)

This study compares approaches to grading diabetic retinopathy severity from fundus images. It includes OpenCV preprocessing, scikit-learn SVM/KNN, and a PyTorch registry with a custom CNN, MobileNetV2 and EfficientNet-B0. FastAPI exposes a prediction path and a Streamlit/Plotly dashboard presents research outputs. The scope is academic evaluation.

[Explore the retinal grading research](https://github.com/Ajaykumar-Mallameeda/Diabetic-Retinopathy-Detection)

## 05 — Engineering Domains

![Engineering domains spanning AI, optimization, systems, full-stack, vision and scientific computing](assets/profile/engineering-domains.svg)

- **Artificial intelligence** — Graph-based policy learning and deep classification.
- **Mathematical optimization** — Genetic search, service frequency selection and mixed-integer network models.
- **Systems engineering** — Agent coordination, native Windows interactions and file-based interprocess communication.
- **Backend and full-stack engineering** — APIs, event delivery and web visualization.
- **Computer vision** — Retinal preprocessing and model evaluation.
- **Scientific computing and graphics** — Flow evaluation, framework-level GPU training experiments and team graphics coursework.

## 06 — Technology Matrix

![Technology groups for AI, vision, optimization, APIs, systems and graphics](assets/profile/technology-matrix.svg)

- **Programming and optimization** — Python, hierarchical GA, PuLP and CBC. [Liner-Worldsmall](https://github.com/Ajaykumar-Mallameeda/Liner-Worldsmall)
- **Learning and vision** — Gymnasium, PyTorch, CUDA-aware framework training, OpenCV and scikit-learn. [Shipping policy](https://github.com/Ajaykumar-Mallameeda/RL_LINER_SHIPPING) · [Retinal grading](https://github.com/Ajaykumar-Mallameeda/Diabetic-Retinopathy-Detection)
- **APIs and visualization** — FastAPI, WebSocket, React, Vite, Streamlit and Plotly. [Maritime visualization](https://github.com/Ajaykumar-Mallameeda/Liner-Worldsmall) · [Research dashboard](https://github.com/Ajaykumar-Mallameeda/Diabetic-Retinopathy-Detection)
- **Systems and simulation** — C#, Win32, Windows.UI.Composition and Unity. [HaloIsland](https://github.com/Ajaykumar-Mallameeda/HaloIsland) · [Traffic simulation](https://github.com/Ajaykumar-Mallameeda/Intelligent-Traffic-Flow-Management-System)
- **Graphics coursework** — C++17, OpenGL, GLFW, GLEW and CMake in a team assignment. [Computer Graphics coursework](https://github.com/Ajaykumar-Mallameeda/Computer-graphics)

## 07 — Achievements

**Academic and project milestones**

- Published WorldSmall implementation and experiment artifacts as part of the maritime team project. [WorldSmall source](https://github.com/Ajaykumar-Mallameeda/Liner-Worldsmall)
- Contributed to the simulation architecture and Unity implementation of the team’s adaptive traffic testbed. [Traffic simulation and team roles](https://github.com/Ajaykumar-Mallameeda/Intelligent-Traffic-Flow-Management-System)

## 08 — System Telemetry

![Dated snapshot of public repository counts and the latest matching public push. Exact values are available in the snapshot data.](assets/telemetry/public-events.svg)

The UTC-dated snapshot counts public repositories I own, including forks and archived repositories, and shows a separate non-fork count. The latest push is drawn from GitHub’s limited public event feed for those repositories.

[Snapshot data and capture time](assets/telemetry/github-events.json) · [Public event source](https://api.github.com/users/Ajaykumar-Mallameeda/events/public?per_page=100) · [GitHub contribution calendar](https://github.com/Ajaykumar-Mallameeda?tab=overview) · [Public repositories](https://github.com/Ajaykumar-Mallameeda?tab=repositories)

## 09 — Engineering Terminal

![Engineering interests in optimization, learning and architecture](assets/profile/engineering-terminal.svg)

**Engineering focus** — Build tractable models for constrained decisions and make system behavior visible through clear interfaces.

**Research interests** — Learning-based policies for network design, distributed coordination and backend architecture.

## 10 — Communication Channels

[Ajaykumar-Mallameeda on GitHub](https://github.com/Ajaykumar-Mallameeda)

![](assets/profile/footer-banner.svg)
