<p align="center">
  <img src=".github/logo/logo.png" width="100%" alt="Rockrobot 3 logo">
</p>

<h1 align="center">Rockrobot 3 洛克三号</h1>

<p align="center">
  <a href="https://atomgit.com/rockrobot3/rock3"><img src="https://atomgit.com/rockrobot3/rock3/star/badge.svg" alt="AtomGit"></a>
  <a href="https://github.com/rockrobot3/rockrobot3"><img src="https://img.shields.io/github/stars/rockrobot3/rockrobot3?style=flat&logo=github&label=stars" alt="GitHub stars"></a>
  <a href="https://github.com/rockrobot3/rockrobot3/releases/latest"><img src="https://img.shields.io/github/v/release/rockrobot3/rockrobot3?label=version&color=5a6b7e" alt="version"></a>
  <img src="https://img.shields.io/badge/Rust-1.100.0-DEA584?logo=rust&logoColor=white" alt="Rust 1.100.0">
  <a href="https://atomgit.com/openairymax"><img src="https://img.shields.io/badge/OpenAirymax-DA203E" alt="OpenAirymax"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-4a90d9?logo=apache&logoColor=white" alt="license Apache-2.0"></a>
</p>

## Introduction

Rockrobot 3 is a robot system base.

Swapping the chip on the same robot body enables cross-chip-platform deployment in as little as **3 days**, with no code changes.

## Architecture

Rockrobot 3 also includes the robot body built on this base. The base provides process management, inter-process communication, hardware abstraction, and a module framework, written in Rust; on top of it, the body implements voice sensing, motion execution, expressive interaction, power management, network connectivity, and dialog orchestration, with dialogs driven by cloud-based speech recognition, large language models, and text-to-speech services. The same codebase supports two categories of target platforms in architecture: Linux single-board computers (Raspberry Pi, RK3566, etc.) and ESP32 microcontrollers. Switching platforms requires no software rewrite.

- **Cross-platform**: The program is divided into two layers according to whether it depends on the operating system. Message formats and control logic are OS-independent; threads, networking, and drivers are platform-specific. When moving to a new platform, the former remains unchanged, while the latter is re-implemented behind a uniform interface, along with a configuration profile for that model.
- **Modular**: Functions are divided into six modules plus a shared SDK facade (`rr3-sdk`). Modules never call each other directly; all communication goes through a message bus. Which messages each module may publish and subscribe to is defined by the contract files (`rock3-contracts/`); contracts only accept additions and never modify existing definitions, keeping old and new versions compatible.
- **Configuration separate from code**: Chip model, pin assignment, enabled modules, and other hardware details live in configuration files (`rock3-profiles/`, `rock3-hardware/`). Changing hardware or model is done by editing configuration, with no changes to program code.
- **Validation before startup**: At startup, the system checks contracts, model configuration, and wiring item by item; if any item is not satisfied, startup is rejected (fail-closed) — the system never runs on incomplete configuration.

## Functional Modules

The body consists of the following six modules:

| Module | Responsibility |
|---|---|
| rr3-sense | Voice capture and voice activity detection (VAD) |
| rr3-act | Servo, lighting, and relay control; the real-time control loop runs locally, without going through the message bus |
| rr3-interact | Expression rendering, audio playback, local panel |
| rr3-power | Battery, charging, and power management; low-battery handling executes locally |
| rr3-connect | Wi-Fi and network connectivity |
| rr3-brain | Dialog flow orchestration, chaining speech recognition, large language models, and text-to-speech (cloud services) |

`rr3-sdk` is a shared library leaf, not a deployable module: it runs no process of its own and only re-exports the base capability surface (`rr3mod` and `rr-hal-api`).

## Repository Layout

This repository is the umbrella. It tracks only the repository manifest (`rock3.toml`), the submodule registration (`.gitmodules`), CI, and repository-level files. Each component lives in its own repository, mounted as a git submodule at a fixed path:

```
rockrobot3/                   # umbrella: manifest, submodules, CI
├── rock3-contracts/                # leaf: message formats, topic registry, capability definitions; append-only
├── rock3-base/
│   ├── runtime/              # leaf: message bus, core state machine, daemons, SDK
│   ├── os/                   #       system image build (deb packages and Buildroot images)
│   └── ota/                  #       over-the-air updates
├── rock3-hardware/                 # leaf: hardware facts in six domains (soc, boards, components, ...)
├── rock3-profiles/                 # leaf: model configuration: chip, peripherals, pins, enabled modules
├── rock3-tools/                    # leaf: CLI, CI steps, simulation, deploy, probes, firmware
├── rock3-modules/                  # manager repo: six functional leaves plus rr3-sdk
│   ├── rr3-sense/ ... rr3-brain/
│   └── rr3-sdk/              # shared library facade: re-exports rr3mod and rr-hal-api
└── rock3-docs/                     # manager repo: docs-rock (public) and docs-closed (closed)
```

Mounted trees are not tracked here; their revisions are pinned by the gitlinks (submodule pointers) in the parent index. How the two layers map to directories: the base lives in `rock3-base/`, body features in `rock3-modules/`, shared contracts in `rock3-contracts/`, and model and hardware information in `rock3-profiles/` and `rock3-hardware/`. Bringing up a new model touches only `rock3-profiles/`, `rock3-hardware/`, and the platform interface adaptation.

## Getting Started

```bash
git clone --recurse-submodules git@atomgit.com:rockrobot3/rock3.git
cd rock3
git submodule update --init --recursive   # skip if already cloned recursively
bash rock3-tools/ci/check.sh
```

`git clone --recurse-submodules` checks out the three layers of child repositories from the URLs declared in `.gitmodules` (AtomGit over SSH). After pulling new gitlinks into an existing work tree, run `git submodule update --init --recursive`; add `--remote` to let leaves follow their branches. `check.sh` runs the repository's full checks, matching what CI runs; a Bash environment is required.

- Generate a new module skeleton: `rock3-tools/cli/rr3-mkmod`
- Hardware-free simulation: `rock3-tools/sim/rr3-sim`
- Runtime interface reference (startup arguments, RPC, registration rules): [rock3-docs/reference/](rock3-docs/docs-rock/reference/)

## Contributing

Discussions and contributions are welcome via Issues.

Chinese edition: [README_zh.md](README_zh.md).

## License

This project is licensed under the [Apache License 2.0](LICENSE).
