# Local-First macOS AI Computer Agent

A high-performance, local-first multimodal computer agent built specifically for macOS. It combines offline speech recognition (Whisper), native text-to-speech, dynamic universal application discovery, real-time webcam eye-gaze tracking, 13-point Ridge regression screen calibration, One-Euro temporal smoothing, system settings deep-navigation, accessibility UI element clicking, persistent local reminders, hierarchical multi-agent orchestration, and multimodal voice-gaze fusion for hands-free computer control.

---

## 🌟 Key Capabilities

### 1. 🎙️ Offline Speech & Voice Interaction Pipeline
- **Smart Microphone Capture**: Automatically prioritizes the MacBook built-in microphone over remote Continuity devices and captures 16 kHz audio streams.
- **Voice Activity Detection (VAD) & Pre-Roll Buffer**: Keeps a rolling circular pre-roll buffer (~0.5s) to preserve speech onset syllables (e.g. *"Open"*, *"Launch"*).
- **Local Whisper STT**: Signed 16-bit PCM WAV encoding with cached local Whisper transcription.
- **Native macOS TTS with Acoustic Echo Suppression**: Synthesizes speech responses via macOS `say` with post-TTS drain delay to prevent audio feedback loops.

### 2. ⚡ Dynamic & Universal macOS Application Discovery
- **Universal Recursive Indexing**: Recursively indexes `.app` bundles across `/Applications`, `/System/Applications`, `/System/Applications/Utilities`, `~/Applications`, and `/System/Library/CoreServices`.
- **Instant Built-In App Resolution**: Pre-cached aliases for core macOS applications (**Photos**, **Calculator**, **System Settings**, **Terminal**, **Activity Monitor**, **Preview**, **Notes**, **Music**, **Messages**, **Reminders**, **Calendar**, **Shortcuts**).
- **Spotlight Metadata Search**: Utilizes macOS Spotlight (`mdfind`) with `kMDItemContentType == 'com.apple.application-bundle'` to discover and resolve any installed application on demand.
- **Foreground Window Activation**: Launches apps via `open -a` and foregrounds existing windows via AppleScript activation.

### 3. 🤖 Hierarchical Multi-Agent Orchestration Architecture
- **Planning Supervisor (`MultiAgentSupervisor`)**: MasterAgent acts as a planning supervisor that decomposes compound, multi-step user prompts into an executable sequential `TaskGraph`.
- **Dynamic Context Hand-Off (`ExecutionContext`)**: Passes blackboard context, discovered paths, variables (`${path}`, `${last_file_path}`), and output payloads forward across agent boundaries.
- **Specialized Worker Agents**:
  - 📄 **DocumentAgent**: Opens documents in native viewers, extracts text from TXT, MD, CSV, RTF (via `textutil`), and PDF, jumps to specific page numbers, performs inline edits, and saves changes offline.
  - 🖱️ **UIInteractionAgent**: Performs accessibility text clicking (`click_element_by_text`), menu bar navigation (*File*, *Edit*, *Window*), organic typing cadence via `NaturalPacer`, and native keyboard shortcuts.
  - 🗂️ **FileAgent**: Fast file discovery via Spotlight `mdfind` and bounded directory search, file creation, and directory listing.
  - 🚀 **ApplicationAgent**: Universal application launching and graceful AppleScript quitting.
  - 🌐 **BrowserAgent** & 📬 **EmailAgent**: Local web and email automation workers.

### 4. 🧭 System Settings Deep-Navigation (`SettingsNavigator`)
- **Direct Preference Pane Jump**: Leverages canonical macOS `x-apple.systempreferences:` URL schemes to navigate straight to sub-preference panels without clicking through navigation menus.
- **Supported Panes**: Battery, Displays, Wi-Fi, Bluetooth, Network, Sound, Accessibility, Privacy & Security, Appearance, General, Storage, Trackpad, Mouse, Keyboard, Wallpaper, Lock Screen, Touch ID, Notifications, etc.
- **Voice Commands**: *"open settings"*, *"open battery settings"*, *"navigate to wifi"*, *"go to display preferences"*, *"open general"*.

### 5. 🖱️ Menu & Text-Based UI Element Clicking (`AccessibilityBridgeClient`)
- **Visible Text Clicking (`click_element_by_text`)**: Finds and clicks buttons, checkboxes, tabs, or pop-up menus by visible title text via native macOS `System Events` Accessibility scripting.
- **Menu Bar Item Selection (`open_menu_item`)**: Clicks top menu bar headers (*File*, *Edit*, *View*, *Window*, *Help*) or nested sub-menu items.
- **Voice Commands**: *"click Save"*, *"click button OK"*, *"open File menu"*, *"click Edit menu"*.

### 6. 🛑 Application Closing & Graceful Quit
- **AppleScript Graceful Quit (`close_app`)**: Quits running applications cleanly via `osascript -e 'tell application "<app>" to quit'` with automatic process settlement verification.
- **Unresponsive Process Fallback**: Safely falls back to `killall` / `pkill` if the application hangs or is unresponsive.
- **Voice Commands**: *"close Safari"*, *"quit Blender"*, *"close Photos"*, *"exit Terminal"*.

### 7. ⏰ Local Offline Reminders & Background Daemon
- **SQLite Persistence (`reminders`)**: Stores reminders with titles, notes, due timestamps, and statuses (`pending`, `triggered`, `cancelled`).
- **Background Daemon (`ReminderDaemon`)**: Thread-safe monitoring loop checking due items every 1-2 seconds.
- **Native macOS Offline Notifications**: Fires native banners using `osascript -e 'display notification "<notes>" with title "Reminder: <title>" sound name "Hero"'`.
- **Voice Commands**: *"remind me in 10 minutes to submit report"*, *"set a reminder"*, *"list reminders"*.

### 8. 📸 Human-Like Screenshots & Image Management
- **Native macOS Capture (`capture_screenshot`)**: Utilizes `screencapture` with region targeting (`-R`), window mode (`-w`), silent shutter (`-x`), and automatic timestamped desktop saves.
- **Local Image Utilities (`ImageHandler`)**:
  - `open_image`: Opens images in native **Preview** or **Photos**.
  - `reveal_image`: Reveals and highlights images in **Finder**.
  - `inspect_image`: Extracts dimensions, format, file size, and color space via native `sips` without network calls.

### 9. 🧘 Natural Execution Pacing & Organic Typing Cadence
- **Human-Like Micro-Delays (`NaturalPacer`)**: Injects randomized organic pauses (150–400ms) between distinct action invocations to avoid robotic burst patterns.
- **Typing Cadence Simulation**: Models realistic variable inter-keystroke intervals (35–85ms) with deliberate pauses on punctuation, commas, and newlines.

### 10. 📦 Offline Application Installation & Safety Gate
- **Strictly Offline Deployment (`install_application`)**:
  - **Local DMG Mount**: Mounts `.dmg` files via `hdiutil attach -nobrowse -readonly`, extracts `.app` to `/Applications`, and unmounts cleanly with `hdiutil detach`.
  - **Local PKG**: Deploys `.pkg` packages via native macOS installer.
  - **Local Homebrew**: Installs cached formula/casks via `brew install --offline`.
- **PermissionManager Risk Gating**: Rated as `"critical"` risk, requiring explicit user authorization before execution.

### 11. 👁️ Hybrid 3D Head-Pose & Eye-Vector Gaze Tracking
- **100% Local & Offline**: Computer vision tracking powered by OpenCV; requires zero external cloud APIs or subscriptions.
- **Head Pose & Eye-in-Socket Decomposition (`HeadPoseEstimator`)**: Uses OpenCV `solvePnP` with a 3D anthropometric facial model to compute the 3D head rotation matrix and Euler angles $(\text{yaw}, \text{pitch}, \text{roll})$, rotating iris/pupil offsets into a frontal reference frame to achieve head-invariant tracking.
- **3D Gaze Ray & Screen Plane Intersection (`GazeRayIntersection`)**: Combines 3D head orientation and local eye optical vectors into a world gaze ray, computing geometric screen surface intersections.
- **13-Point Ridge Regression Calibration (`GazeCalibration`)**:
  - Fullscreen 13-point calibration sequence covering inset corners, edge midpoints, quarter points, and screen center.
  - Per-user 2nd-order polynomial Ridge regression ($L_2$ regularized) mapping geometric estimates to ground-truth pixels with calibration RMSE reporting.
- **Two-Stage Temporal Smoothing & Fixation**:
  - *Stage 1 (Weighted Moving Average)*: 8-frame buffer with triangular temporal weighting to suppress high-frequency camera noise.
  - *Stage 2 (Adaptive One-Euro Filter)*: Tuned velocity-based cutoff frequencies (`min_cutoff=0.20`, `beta=0.002`) providing jitter-free resting fixation and natural glide during saccades.
- **Deadzone Fixation Filter (`DeadzoneFixationFilter`)**: Anchors gaze coordinates against microscopic eye tremors within a 30px radius when fixated on a target, gliding smoothly on intentional saccades.

### 12. 🔀 Multimodal Voice + Gaze Fusion & Accessibility Element Snapping
- **Accessibility Element Snapping (`ElementSnapper`)**:
  - Automatically snaps raw gaze coordinates to the nearest interactive UI element bounding boxes (Dock icons, buttons, window tabs, files).
  - Employs gravitational pull within a snapping radius so glancing near a target allows effortless, forgiving voice command targeting.
- **Deictic Command Disambiguation**:
  - **`"Open this"`** $\rightarrow$ Snaps to gaze target and executes double-click to open.
  - **`"Click that"`** $\rightarrow$ Snaps to gaze target and executes CoreGraphics left-click.
  - **`"Summarize this"`** $\rightarrow$ Reads and summarizes the document under gaze.
  - **`"Close this"`** $\rightarrow$ Sends Command+W to close the window under gaze.

### 13. 🛡️ Modal Gaze Control & Safety Mechanisms
- **Decoupled from Continuous Mouse Hijacking**: By default, tracking runs passively in the background without stealing your cursor.
- **Non-Intrusive Overlay Mode (`GazeOverlay`)**: Renders a translucent visual dot on top of the screen while leaving your physical trackpad/mouse 100% free for manual clicking.
- **Instant Hotkey Toggle (`F12`)**: Instantly pause or resume gaze cursor control at any time.
- **Physical Mouse Override**: Touching your trackpad or mouse automatically pauses gaze warping for 1.5s, giving you absolute hardware priority.
- **Hold-to-Gaze Mode**: Move the cursor only while holding down the **`Option` / `Alt`** key.

### 14. ✍️ Continuous Voice Dictation & Universal Hands-Free Keystroke Streaming
- **Free-Form Dictation Fallback**: Any spoken continuous voice transcript that does not match a structured tool command (app launching/closing, settings deep-navigation, reminders, email, screenshots) or multi-agent compound plans is automatically treated as free-form dictation.
- **Active Focus Streaming (`UIInteractionAgent`)**: Streams dictated words directly into whatever text field, document, notes app, browser address/search bar, or editor currently has keyboard focus on macOS.
- **Natural Human Cadence (`NaturalPacer`)**: Variable human typing cadence (35–85ms inter-keystroke intervals) with natural micro-pauses at punctuation, commas, and sentence boundaries.
- **Adaptive VAD Boundary Splitting**: Automatically extends silence thresholds (~1.6s) and maximum utterance length (~28.8s) so natural mid-sentence pauses, breathing, and thinking breaks do not cut off your thoughts prematurely.
- **Microphone Feedback Suppression**: Keeps TTS audio output silent during dictation typing so spoken words do not play back through computer speakers or loop into the microphone.

### 15. 🖥️ Native macOS Status Bar Menu App (`🟢 / 🟡 / ⚪`)
- **System Menu Bar Integration (`StatusBarApp`)**: Sits persistently in the macOS menu bar via native `AppKit.NSStatusBar` without cluttering the Dock or requiring an open terminal window.
- **Visual State Indicators**:
  - `🟢 Listening`: Continuous background voice listening active.
  - `🟡 Processing`: Transcribing speech or executing automated sub-agent tasks.
  - `⚪ Idle`: Standby or paused.
- **One-Click Daemon Toggling**: Easily start or pause continuous background listening directly from the menu bar dropdown.
- **Quick Actions**: Trigger offline healthcheck, open System Settings, or cleanly terminate the background daemon.

### 16. 💤 Screen Sleep/Wake & Lid Opening CoreAudio Stream Resilience
- **Workspace Event Observer (`SleepWakeObserver`)**: Subscribes to `NSWorkspaceDidWakeNotification` and `NSWorkspaceScreensDidWakeNotification` via macOS NotificationCenter.
- **Automatic Stream Recovery**: Automatically tears down stale CoreAudio input streams (`teardown_stream()`), re-queries available hardware input devices, resets Voice Activity Detection buffers, and cleanly re-initializes the Whisper STT cache upon waking or lid opening.

### 17. 🔍 Offline Visual OCR Fallback (Apple Vision Framework)
- **Native Vision Framework Integration (`VisionOCR.swift` & `VisionOCRBridge`)**: Local, on-device text recognition powered by Apple's native `VNRecognizeTextRequest` (.accurate level) without external cloud dependencies.
- **Custom / Electron UI Fallback**: When standard Accessibility trees (`System Events`) fail to locate non-standard or custom UI elements (common in Electron apps like VS Code, Slack, Discord, or Spotify), `UIInteractionAgent` automatically captures a display snapshot, detects text bounding boxes, converts normalized Vision coordinates to screen pixels, and dispatches the click.

### 18. 🔄 Self-Healing Multi-Agent Retry Loops & Dynamic Waiting States
- **Adaptive Resilience in `MultiAgentSupervisor`**: Automatically detects transient application launch delays, window focus lags, or UI rendering latency.
- **Exponential Backoff & Retries**: Tasks automatically retry up to 3 times with exponential backoff before failing, recording `self_healed: True` in execution telemetry.

---

## 🗣️ Voice Commands Cheatsheet

| Category | Example Spoken Phrases | Action Executed |
| :--- | :--- | :--- |
| **Launch Apps** | *"Open Photos"*, *"Launch Calculator"*, *"Start Visual Studio Code"*, *"Open Downloads"* | Launches app or reveals folder in Finder |
| **Close Apps** | *"Close Safari"*, *"Quit Blender"*, *"Close Photos"*, *"Exit Terminal"* | AppleScript graceful quit / killall fallback |
| **Settings Deep-Nav** | *"Open settings"*, *"Open battery settings"*, *"Navigate to wifi"*, *"Go to display preferences"* | Jumps directly to macOS System Settings pane |
| **UI Element Click** | *"Click Save"*, *"Click button OK"*, *"Click Continue"*, *"Press Submit"* | Accessibility System Events UI click by text |
| **Menu Bar Open** | *"Open File menu"*, *"Click Edit menu"*, *"Open Window menu"* | Clicks top menu bar item in active application |
| **Reminders** | *"Remind me in 5 minutes to submit report"*, *"Set a reminder"*, *"List reminders"* | SQLite storage & native macOS notification banner |
| **Screenshots** | *"Take a screenshot"*, *"Taking screenshot"*, *"Capture screen"* | Timestamped capture saved to `~/Desktop` |
| **Multi-Agent Tasks** | *"Find report.pdf and open it on page 4"*, *"Create draft.txt with hello and open it"* | MultiAgentSupervisor sequential TaskGraph hand-off |
| **Voice + Gaze** | *"Open this"*, *"Click that"*, *"Summarize this"*, *"Close this"* | Gaze ray + Accessibility element snapping + action |
| **Continuous Dictation** | Speak any natural sentence or thought (e.g. *"The quarterly review is scheduled for tomorrow at two o'clock"*) | Streams spoken words into active macOS focus with human typing cadence |

---

## 🏗️ System Architecture

```text
                                  ┌───────────────────────────┐
                                  │   FaceTime HD Camera      │
                                  └─────────────┬─────────────┘
                                                │ (30 FPS Frames)
                                                ▼
┌───────────────────────────┐     ┌───────────────────────────┐
│   MacBook Microphone      │     │  solvePnP 3D Head Pose    │
└─────────────┬─────────────┘     │  + Eye-Vector Gaze Ray    │
              │ (16 kHz Audio)    └─────────────┬─────────────┘
              ▼                                 │
┌───────────────────────────┐                   ▼
│   VoicePipeline (VAD+STT) │     ┌───────────────────────────┐
│  - Circular Pre-Roll Buff │     │ 13-Pt Ridge Calib + WMA   │
│  - Energy VAD             │     │ + One-Euro Filter         │
│  - Offline Whisper STT    │     │ + Deadzone Fixation       │
└─────────────┬─────────────┘     └─────────────┬─────────────┘
              │                                 │
              └───────────────┬─────────────────┘
                              │
                              ▼
                ┌───────────────────────────┐
                │   ElementSnapper (AX Tree)│
                │  + GazeFusion Intent      │
                └─────────────┬─────────────┘
                              │
                              ▼
                ┌───────────────────────────┐
                │   MasterAgent Supervisor  │
                │  - TaskGraph Planner      │
                │  - ExecutionContext State │
                └─────────────┬─────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│  FileAgent   │      │ DocumentAgent│      │ UIInteraction│
│(Spotlight/FS)│─────▶│(Edit/PDF/Nav)│─────▶│    Agent     │
└──────────────┘      └──────────────┘      └──────────────┘
        │                     │                     │
        └─────────────────────┼─────────────────────┘
                              │
                              ▼
                ┌───────────────────────────┐
                │ ActionExecutor / OSAdapter│
                │  - Spotlight App Search   │
                │  - SettingsNavigator      │
                │  - ReminderDaemon         │
                │  - NaturalPacer (Delays)  │
                │  - CoreGraphics / Clicks  │
                └───────────────────────────┘
```

---

## 🚀 Quick Start

### 1. Environment Setup

```bash
cd "/Users/abhaysriwastav/Desktop/Startup/Phase 1/Phase 1(Development)"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

### 2. System Health Check

```bash
python -m computer_agent healthcheck
```

---

## 📖 CLI Usage

### 🎯 Step 1: Calibrate Gaze Tracking (Run Once)
Run the full-screen 13-point Ridge regression calibration sequence:
```bash
python -m computer_agent gaze --calibrate
```
*Calibration coefficients and RMSE accuracy are automatically saved to `~/.computer_agent/gaze_calibration.json` and loaded on every run.*

---

### 🎙️👁️ Step 2: Run Voice and Gaze Simultaneously

#### Mode A: Voice + Visual Gaze Overlay (Recommended)
Runs voice listening with a glowing translucent visual dot showing where you look, leaving your physical trackpad 100% free:
```bash
python -m computer_agent listen --gaze --overlay
```

#### Mode B: Voice + Live Mouse Cursor Control
Moves the macOS mouse pointer to follow your gaze while listening for voice commands:
```bash
python -m computer_agent listen --gaze --show-pointer
```
- **Instant Toggle**: Press **`F12`** to pause/resume cursor warping.
- **Physical Override**: Touch your trackpad to take manual control instantly.
- **Hold-to-Gaze**: Only move cursor while holding down **`Option` / `Alt`**:
  ```bash
  python -m computer_agent listen --gaze --show-pointer --hold-key
  ```

---

### 🎙️ Continuous Voice Dictation & Hands-Free Mode

Run the agent in continuous listening mode with adaptive Voice Activity Detection (VAD) boundary splitting:
```bash
python -m computer_agent listen --continuous
# or shorthand:
python -m computer_agent listen -c
```
- **Free-Form Dictation Fallback**: Any spoken thoughts or sentences that do not match structured tool commands (app controls, settings navigation, reminders, email, screenshots) or multi-agent compound plans are automatically treated as continuous free-form dictation.
- **Active Focus Keystroke Streaming**: Dictated words are typed directly into whichever text field, code editor, document, notes app, or browser search bar currently has keyboard focus on macOS.
- **Natural Human Cadence (`NaturalPacer`)**: Keystrokes are paced with organic variable pauses and micro-delays between words and punctuation boundaries.
- **Microphone Echo Suppression**: TTS voice feedback is kept silent during dictation typing so spoken words do not loop back into the live microphone.
- **Adaptive VAD Splitting**: Automatically extends silence thresholds to allow natural mid-sentence breathing and thinking pauses (~1.6s) without prematurely terminating your utterance.

To process a single utterance or transcript and exit immediately:
```bash
python -m computer_agent listen --once --transcript "The quarterly review is scheduled for tomorrow at two o'clock"
```

---

### 🖥️ Native macOS Status Bar Menu App

Run the computer agent directly from the top macOS status bar:
```bash
python -m computer_agent statusbar
```
- Sits unobtrusively in your status bar with live color-coded indicators:
  - **🟢 Listening**: Microphone active, streaming spoken thoughts.
  - **🟡 Processing**: Decomposing tasks and executing actions.
  - **⚪ Idle**: Daemon standby / paused.
- Click the icon to toggle continuous listening, run system healthchecks, or open preferences.

---

## 🗣️ Complete Voice Command Reference

All voice commands work entirely **offline** on macOS using local Whisper STT and native AppleScript / Accessibility APIs.

### 1. 🌐 Web, Typing & Searching
| Voice Command | Action Performed |
| :--- | :--- |
| `"type google.com and search"` / `"type [query] and search"` | Types the query into the active search/address bar and presses **Enter** |
| `"type [query] and press enter"` / `"type [query] and press return"` | Types text and hits Return |
| `"type [text]"` / `"write [text]"` | Types text into the active field with organic human keystroke pacing |
| `"search for [query]"` / `"search [query]"` / `"google [query]"` | Enters search query and submits Return |

### 2. ✏️ Text Editing & Deletion
| Voice Command | Action Performed |
| :--- | :--- |
| `"delete write text"` / `"delete text"` / `"clear text"` / `"erase text"` | Clears all text in the active input field (`Cmd + A` + `Backspace`) |
| `"delete word"` / `"delete last word"` | Deletes the preceding word (`Option + Backspace`) |
| `"delete line"` / `"clear line"` | Deletes the active line (`Cmd + Backspace`) |
| `"backspace"` / `"delete"` | Deletes a single character (`Backspace`) |
| `"undo"` / `"undo typing"` | Undoes the last typing or edit action (`Cmd + Z`) |

### 3. 🚀 Application & Window Management
| Voice Command | Action Performed |
| :--- | :--- |
| `"open Safari"` / `"launch Safari"` | Launches Safari and brings it to the front |
| `"open Photos"` / `"open Calculator"` / `"open TextEdit"` | Universal path resolution across `/Applications`, `/System/Applications` |
| `"open Downloads"` / `"show Downloads"` | Opens `~/Downloads` in Finder |
| `"open Finder"` / `"launch Finder"` | Opens Finder file manager |
| `"close Safari"` / `"quit Safari"` / `"close Photos"` | Gracefully quits application (AppleScript `quit` with fallback) |

### 4. 🖱️ UI Clicking & Menu Bar Navigation
| Voice Command | Action Performed |
| :--- | :--- |
| `"click [Button Name]"` (e.g. `"click Save"`, `"click Cancel"`) | Finds and clicks the UI element by visible text via Accessibility API |
| `"open [Menu] menu"` (e.g. `"open File menu"`, `"open Edit menu"`) | Clicks top menu bar dropdown item |

### 5. ⚙️ System Settings Deep-Navigation
| Voice Command | Action Performed |
| :--- | :--- |
| `"open settings"` / `"open system settings"` | Launches System Settings on the General pane |
| `"open battery settings"` / `"navigate to battery"` | Deep-links directly to the **Battery** pane (`x-apple.systempreferences:...`) |
| `"open wifi settings"` / `"open bluetooth settings"` | Deep-links directly to **Wi-Fi** or **Bluetooth** pane |
| `"open displays settings"` / `"open sound settings"` | Deep-links directly to **Displays** or **Sound** pane |
| `"open appearance settings"` / `"open accessibility settings"` | Deep-links directly to **Appearance** or **Accessibility** pane |

### 6. 👁️ Gaze-Coupled Deictic Commands
*(Requires `--gaze` mode enabled)*
| Voice Command | Action Performed |
| :--- | :--- |
| `"click this"` / `"click that"` / `"click here"` | Intersects live eye-gaze vector with screen pixel coordinates and clicks the looked-at element |
| `"focus this"` / `"look here"` | Targets the gaze fixation point for context-aware automation |

### 7. ⏰ Reminders & Task Persistence
| Voice Command | Action Performed |
| :--- | :--- |
| `"remind me in 5 minutes to submit report"` | Stores reminder in local SQLite database and schedules background alert |
| `"set a reminder to buy groceries in 1 hour"` | Creates reminder scheduled for 1 hour from now |
| `"list reminders"` / `"show reminders"` | Displays all pending reminders via voice TTS |

### 8. 📸 Screen Capture & Utilities
| Voice Command | Action Performed |
| :--- | :--- |
| `"take a screenshot"` / `"capture screen"` | Silently captures display and saves PNG timestamped to `~/Desktop` |

### 9. 📄 Multi-Agent Compound Tasks
| Voice Command / Task Request | Action Performed |
| :--- | :--- |
| `"find quarterly_report.pdf and open it on page 4"` | MultiAgentSupervisor coordinates FileAgent $\to$ DocumentAgent |
| `"create notes.txt with hello world and open it"` | Creates file and opens in default editor |
| `"replace apple with orange in fruit.txt"` | Performs inline local file text replacement |
| `"find invoice.pdf and email it to cfo@company.com with subject Financials"` | Locates file and enqueues outbound email with attachment |
| `"check outbox"` / `"sync outbox"` | Inspects offline queue status and forces sync cycle |

---

## 📁 Project Structure

```text
.
├── config/
│   ├── default.yaml
│   ├── logging.yaml
│   └── permissions.yaml
├── macos/
│   ├── AccessibilityBridge/
│   ├── ScreenCaptureBridge/
│   ├── InputBridge/
│   ├── SystemBridge/
│   └── VisionBridge/           # Native Apple Vision framework OCR CLI (VisionOCR.swift)
├── python/
│   └── computer_agent/
│       ├── agents/             # Master planning supervisor, MultiAgentSupervisor, File, Document, UI, App, Email agents
│       │   ├── supervisor.py   # MultiAgentSupervisor (self-healing retry loops & dynamic waiting states)
│       │   ├── email.py        # EmailAgent (offline outbox queue, SMTP delivery, IMAP reading)
│       │   ├── document.py     # DocumentAgent (PDF/text extraction, page jumping, inline editing, saving)
│       │   ├── ui_interaction.py # UIInteractionAgent (accessibility clicks + Vision OCR fallback)
│       │   ├── file.py         # FileAgent (Spotlight search, directory listing, file creation)
│       │   ├── application.py  # ApplicationAgent (universal app launching & closing)
│       │   ├── master.py       # MasterAgent planning supervisor
│       │   └── intent_router.py
│       ├── ui/                 # Native macOS status bar menu app
│       │   └── status_bar.py   # StatusBarApp (🟢 / 🟡 / ⚪ visual indicators)
│       ├── gaze/               # Eye tracking, calibration, temporal smoothing, safety
│       │   ├── tracker.py      # OpenCV face/pupil estimation & solvePnP
│       │   ├── calibration.py  # 13-point polynomial Ridge calibration & persistence
│       │   ├── smoothing.py    # One-Euro filter, 8-frame WMA, deadzone fixation
│       │   ├── safety.py       # Hotkeys, physical mouse override, hold-key gate
│       │   ├── overlay.py      # Translucent floating dot overlay (click-through)
│       │   ├── pointer.py      # CoreGraphics macOS cursor control
│       │   └── fusion.py       # Deictic voice + gaze multimodal fusion
│       ├── macos/              # Accessibility bridge, SettingsNavigator, Vision OCR
│       │   ├── accessibility.py       # AX tree, click_element_by_text, open_menu_item
│       │   ├── settings_navigator.py  # x-apple.systempreferences deep-links
│       │   └── vision_ocr.py          # VisionOCRBridge (Apple Vision OCR bounding box clicks)
│       ├── persistence/        # SQLite task store, EmailOutboxRepository, OutboxDaemon, ReminderDaemon
│       │   ├── database.py     # SQLite schema (tasks, events, memories, reminders, email_outbox)
│       │   ├── repositories.py # TaskRepository, ReminderRepository, EmailOutboxRepository
│       │   ├── outbox_daemon.py# EmailOutboxDaemon (background worker with offline detection & auto-sync)
│       │   └── reminders.py    # ReminderDaemon
│       ├── speech/             # Audio capture, VAD, Whisper STT, System TTS
│       ├── tools/              # OSAdapter, ActionExecutor, NaturalPacer, ImageHandler, email_tools
│       │   └── email_tools.py  # SMTP alerts & IMAP message fetching
│       ├── safety/             # Permission manager, action verification, Keychain credentials
│       │   └── credentials.py  # Secure macOS Keychain storage via python-keyring
│       ├── voice/              # End-to-end VoicePipeline & SleepWakeObserver
│       │   ├── pipeline.py     # VoicePipeline with adaptive VAD segmentation
│       │   └── sleep_wake.py   # SleepWakeObserver (NSWorkspaceDidWakeNotification CoreAudio resilience)
│       ├── llm/                # OpenRouter provider for complex reasoning
│       ├── cli.py              # CLI entry point (listen, gaze, statusbar, healthcheck)
│       └── __main__.py
├── tests/                      # Pytest unit and integration test suite (136 tests)
├── pyproject.toml
└── README.md
```

---

## 🧪 Running Tests

Run the full automated test suite (**136 tests passing**):
```bash
pytest
```

