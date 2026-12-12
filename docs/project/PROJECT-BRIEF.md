# GK65 — Project Restart and Engineering Brief

**Project:** GK65 Linux Configuration Application  
**Repository:** `https://github.com/irunatbullets/sloppy-gk65.git` (renamed from `sloppy65` on 2026-12-12; GitHub redirects the old URL)  
**Target platform:** Linux  
**Application language:** Python  
**GUI framework:** GTK4  
**Distribution format:** AppImage

---

# 1. Project Objective

Develop a Linux application for the RY Micro Geeky GK65 gaming keyboard.

The application should replicate the functionality of the original keyboard configuration software as closely as possible while providing a clean, modern GTK4 interface.

The application must:

- Communicate with the actual physical GK65 keyboard.
- Support keyboard configuration and management.
- Reproduce the original application's functionality wherever technically possible.
- Use Python for application logic and hardware communication.
- Use GTK4 for the graphical interface.
- Run directly from its Python source tree.
- Be distributable as a standalone Linux AppImage.
- Be maintainable, testable and properly documented.
- Be developed through small, independently verifiable milestones.
- Be maintained in Git with frequent commits and pushes.

The ultimate objective is a fully functional Linux alternative to the original GK65 configuration application.

Do not prioritise building an impressive interface over establishing genuine hardware functionality.

# 2. Known Physical Hardware Identity

The following information was previously observed with the actual physical keyboard connected to Linux.

|Property|Observed value|
|---|---|
|Product name|RY Micro Geeky GK65 gaming Keyboard|
|USB Vendor ID|`0x0DCC`|
|USB Vendor ID (decimal)|`3532`|
|USB Product ID|`0xC0C2`|
|Device type|USB HID keyboard|
|Operating system|Linux|

## Previously observed HID interfaces

Two HID interfaces were identified during previous hardware enumeration.

|Device|Previous classification|
|---|---|
|`/dev/hidraw3`|Other / standard input|
|`/dev/hidraw4`|Configuration / vendor interface|

Previous enumeration reported:

- `/dev/hidraw3`: `report04=False`, `vendor_page=False`
- `/dev/hidraw4`: `report04=True`, `vendor_page=True`

These are historical observations, not guaranteed device paths or confirmed protocol definitions.

Re-enumerate the physical keyboard independently.

Do not assume the previous classification or interface numbering is correct without verification.

## Important distinction

The physical keyboard was successfully detected and vendor-specific communication was demonstrated previously.

However, the complete communication protocol was not established.

The actual keymap/configuration was not successfully retrieved.

Do not treat previous partial findings as a completed hardware implementation.

# 3. Immediate First Task — Toolchain Assessment

**This is the first task to perform when work begins.**

Before investigating the original application, reverse-engineering the communication protocol or implementing GTK4, conduct a complete toolchain assessment.

Do not begin implementation yet.

Inspect the existing development environment and identify the tools required to complete this project.

## 3.1 Original application investigation

Identify tools for:

- Binary identification and inspection.
- ELF and shared-library inspection, where applicable.
- Resource and asset extraction.
- UI framework identification.
- String and symbol inspection.
- Decompilation and disassembly.
- Runtime and dependency inspection.
- Analysis of application communication mechanisms.

## 3.2 USB/HID investigation

Identify tools for:

- USB device enumeration.
- HID descriptor inspection.
- Raw HID communication.
- USB traffic capture.
- HID report analysis.
- Python HID library support.
- Inspection of USB interfaces and endpoints.

## 3.3 Python and GTK4 development

Identify tools and dependencies for:

- Python development.
- GTK4.
- PyGObject.
- GTK Builder.
- GTK debugging and inspection.
- Python dependency management.
- Application logging.
- Automated testing.

## 3.4 Build and distribution

Identify tools for:

- AppImage creation.
- Linux packaging.
- Dependency bundling.
- Python application packaging.
- Build automation.
- Release verification.

## 3.5 Toolchain assessment report

Present a report containing:

1. Tools already installed and available.
2. Tools missing from the environment.
3. Tools requiring additional permissions.
4. Tools usable without administrator privileges.
5. Essential versus optional tools.
6. Purpose of each tool.
7. Recommended alternatives where tools cannot be installed.
8. Any compatibility concerns.
9. Recommended minimum viable toolchain.

Do not assume a tool is unavailable simply because it is not installed in one environment. Check available system-level and user-level alternatives.

## 3.6 Approval required

Once the assessment is complete:

- Present the complete report.
- Explain the recommended toolchain.
- Identify installation and permission requirements.
- Explain any blockers.
- Wait for approval before proceeding.

Do not perform privileged installation or system configuration changes without approval.

**The first session's deliverable is the toolchain assessment, not an application implementation.**

# 4. Git Workflow — Mandatory

Git is the central project workflow.

Repository:

`irunatbullets/sloppy-gk65` (renamed from `sloppy65` on 2026-12-12)

The following rules are mandatory:

- Commit frequently.
- Push frequently.
- Never accumulate large amounts of uncommitted work.
- Make commits at logical milestones.
- Commit working documentation and investigation results.
- Commit tests alongside relevant implementations.
- Never discard working code without approval.
- Never rewrite shared Git history without approval.
- Check `git status` regularly.
- Verify that pushes actually succeed.

## 4.1 Initial repository setup

Before substantial work:

1. Inspect the existing repository.
2. Check the current branch.
3. Inspect the working tree.
4. Review existing commits and documentation.
5. Identify existing functionality worth preserving.
6. Establish a clean baseline.
7. Push the baseline to GitHub.

Do not blindly overwrite existing repository contents.

If the repository already contains useful work, preserve it and document its status.

## 4.2 Commit strategy

Use small, descriptive commits.

Suggested commit categories:

- `docs:` Documentation and investigation findings.
- `feat:` New application functionality.
- `fix:` Bug fixes.
- `test:` Tests and test infrastructure.
- `refactor:` Internal restructuring.
- `build:` Packaging and build changes.
- `chore:` Development environment and maintenance.

Example:

```bash
git add docs/
git commit -m "docs: document initial hardware identification"
git push
```

Suggested milestones:

1. Project baseline and documentation.
2. Toolchain inventory.
3. Original application investigation.
4. USB/HID investigation.
5. Hardware communication proof of concept.
6. Protocol implementation.
7. Python application foundation.
8. GTK4 interface.
9. Hardware integration.
10. Testing and packaging.
11. AppImage release.

Every significant investigation should be documented and committed.

If GitHub pushing fails, report the failure explicitly. Never claim a push succeeded when it did not.

# 5. Documentation and Investigation History — Mandatory

Documentation is a continuous engineering responsibility, not a final-stage activity.

Document findings as work progresses.

The repository must provide a clear historical record of the investigation and development process.

## 5.1 Documentation principles

- Record discoveries immediately.
- Include timestamps for investigation sessions and significant findings.
- Distinguish confirmed facts, hypotheses, failed experiments and unresolved questions.
- Record commands and tools used where useful.
- Preserve important raw outputs, USB captures and diagnostic results.
- Never silently replace earlier findings with newer conclusions.
- Correct previous findings explicitly when new evidence disproves them.
- Keep documentation understandable to someone who has never participated in the project.

Use local timestamps in ISO 8601 format, including timezone information.

Example:

`2026-12-08T09:30:00+01:00`

## 5.2 Repository documentation structure

Maintain a clean and predictable documentation layout.

Suggested structure:

```text
docs/
├── README.md
├── project/
│   ├── objectives.md
│   ├── architecture.md
│   ├── roadmap.md
│   ├── task-tracker.md
│   └── NEXT-SESSION.md
├── development/
│   ├── environment.md
│   ├── toolchain.md
│   ├── build-and-run.md
│   └── git-workflow.md
├── reverse-engineering/
│   ├── README.md
│   ├── hardware-identification.md
│   ├── hid-investigation.md
│   ├── protocol-findings.md
│   ├── original-application.md
│   └── captures/
├── implementation/
│   ├── architecture.md
│   ├── gtk4-interface.md
│   └── hardware-integration.md
├── testing/
│   ├── test-strategy.md
│   └── hardware-tests.md
└── journal/
    └── YYYY-MM-DD.md
```

This is a proposed structure, not a requirement to create empty documents immediately.

Create documents when they become relevant.

Avoid creating unnecessary documentation or duplicating the same information in multiple places.

## 5.3 Daily engineering journal

Maintain one journal entry per working day.

Each entry should contain:

1. Date and timezone.
2. Starting project state.
3. Objectives for the session.
4. Tasks completed.
5. Investigations performed.
6. Confirmed findings.
7. Failed experiments and their results.
8. Problems and blockers.
9. Files created or modified.
10. Tests performed and results.
11. Git commits and push status.
12. Remaining work.
13. Recommended next steps.

Use timestamps for significant events within the journal.

The journal must allow a future agent or developer to understand exactly where the previous session ended without reconstructing the entire conversation.

## 5.4 Documentation maintenance

- Keep `docs/README.md` updated.
- Link related investigation documents.
- Avoid duplicate or contradictory documentation.
- Keep filenames descriptive and consistent.
- Preserve obsolete material when it has historical value.
- Update relevant documentation whenever implementation behaviour changes.

Documentation must be committed and pushed alongside the work it describes.

# 6. Task Chunking and Session Management — Mandatory

The project must be developed through small, independently completable engineering tasks.

This is particularly important because the coding agent operates under free-tier usage limits and may have to stop unexpectedly.

The goal is to ensure meaningful progress even when working sessions are short.

## 6.1 Task design

Break large objectives into logical milestones and smaller tasks.

Every task must have:

- A clear objective.
- A defined scope.
- Explicit completion criteria.
- Identified dependencies.
- A verification method.
- Expected files or deliverables.
- A documentation requirement.

Avoid tasks that combine unrelated implementation, investigation and refactoring.

## 6.2 Work in bounded chunks

Each task should be small enough to complete, test, document and commit within one reasonable working session.

Prefer:

- One investigation question at a time.
- One subsystem at a time.
- One meaningful implementation change at a time.
- Small, independently verifiable improvements.

Do not start a substantial new task when the current task is unfinished.

If a task proves larger than expected, divide it into smaller tasks rather than rushing or leaving partially implemented work.

## 6.3 Free-tier limit awareness

Monitor the available session or usage budget where possible.

When approaching a usage limit:

1. Stop starting new work.
2. Finish or safely pause the current task.
3. Save all relevant changes.
4. Run appropriate tests.
5. Update documentation and the daily journal.
6. Commit and push completed work.
7. Record exactly what remains unfinished.
8. Provide a clear handover for the next session.

Never sacrifice correctness or documentation merely to squeeze in another task.

If the usage limit is reached unexpectedly, the last committed and pushed milestone must remain usable.

## 6.4 Task tracker

Maintain:

`docs/project/task-tracker.md`

Use these statuses:

- `TODO`
- `IN PROGRESS`
- `BLOCKED`
- `VERIFICATION REQUIRED`
- `COMPLETE`

Each task should include its acceptance criteria and relevant documentation or implementation references.

Only mark tasks COMPLETE when their acceptance criteria have been met.

## 6.5 Session handover

At the end of every working session, update:

`docs/project/NEXT-SESSION.md`

It must contain:

- Current project state.
- Last completed milestone.
- Current task and its status.
- Outstanding problems.
- Relevant files and documentation.
- Last successful Git commit.
- Whether the latest changes were pushed.
- Tests performed.
- The exact next recommended action.

The next session must begin by reviewing this handover, the task tracker and the latest daily journal.

# 7. Application Architecture

The application must use Python and GTK4.

The architecture should separate responsibilities clearly.

Suggested components:

```text
gk65/
├── __main__.py
├── application.py
├── state/
│   ├── app_state.py
│   └── state_manager.py
├── hardware/
│   ├── discovery.py
│   ├── hid_transport.py
│   ├── protocol.py
│   └── device.py
├── configuration/
│   ├── keymap.py
│   ├── lighting.py
│   └── profiles.py
├── ui/
│   ├── window.py
│   ├── views/
│   └── widgets/
├── services/
│   └── configuration_service.py
└── resources/
```

This is an architectural starting point, not an instruction to create all these files immediately.

Investigate the actual application requirements before finalising the architecture.

## Architectural requirements

Separate:

- USB/HID transport.
- Hardware protocol.
- Device discovery.
- Configuration management.
- Application state.
- GTK4 user interface.
- Persistence and profiles.
- Logging and diagnostics.

The GTK4 interface must not contain low-level HID communication logic.

Hardware communication must be independently testable without launching the graphical interface.

Avoid unnecessary abstractions and premature complexity.

# 8. Two Supported Execution Methods

The application must support both development execution and distribution execution.

## 8.1 Development execution

The application must run directly from its Python source tree.

For example:

```bash
python -m gk65
```

The exact command may change as the project structure is established.

This execution method is essential for:

- Debugging.
- Hardware investigation.
- Development.
- Testing.
- Rapid iteration.

## 8.2 Distribution execution

The application must be distributable as a Linux AppImage.

Example:

```bash
./GK65.AppImage
```

The AppImage should include the necessary application runtime and dependencies wherever licensing and platform compatibility permit.

## 8.3 Shared implementation

Both execution methods must use the same underlying Python application implementation.

Do not maintain separate application implementations for development and distribution.

Document both execution methods and test them independently.

# 9. Original Application Investigation

After toolchain approval, independently investigate the original GK65 configuration application.

The purpose is to understand what the original software actually does and reproduce its functionality.

Determine:

- Its UI framework.
- Its available functionality.
- Its configuration model.
- Its communication mechanisms.
- Its supported device operations.
- Its assets and resources.
- Its interaction with the physical keyboard.
- Any differences between simulated and actual device behaviour.

Do not assume protocol details based on application appearance.

Do not invent features or configuration options.

Maintain an inventory of original application features and their replication status.

Suggested statuses:

- Not investigated.
- Investigating.
- Understood.
- Implemented.
- Physically verified.
- Blocked.

The objective is functional replication using GTK4, not copying the original application's implementation.

# 10. Physical Hardware Is the Source of Truth

All hardware functionality must eventually be tested against the actual GK65.

Requirements:

- No fabricated hardware responses.
- No simulated success presented as real hardware success.
- Clearly label simulated and physical tests.
- Preserve raw USB captures.
- Document confirmed and unconfirmed protocol behaviour separately.
- Never claim a feature works until it has been physically verified.
- Record hardware test conditions and results.
- Handle device disconnection and communication failures correctly.
- Do not silently swallow HID errors.

Every newly implemented hardware operation must have a reproducible verification procedure.

# 11. Testing Strategy

Testing must be part of development from the beginning.

Use appropriate layers of testing:

### Unit tests

Test protocol parsing, configuration handling, state management and other independent components.

### Integration tests

Test interactions between the transport layer, protocol implementation and application services.

### Hardware tests

Test actual communication with the physical GK65.

Clearly identify which tests require the physical device.

### GUI tests

Verify GTK4 application behaviour and important user interactions.

### Packaging tests

Verify that the AppImage launches and includes the required runtime dependencies.

Never report a test as passing unless it has actually been executed.

Record test commands, results and any relevant limitations.

# 12. Reporting Requirements

Provide regular, concise progress reports containing:

- What was investigated.
- What was discovered.
- What was verified.
- What remains unknown.
- Files changed.
- Tests performed.
- Git commit hash.
- Whether changes were successfully pushed.
- Current task status.
- Next proposed milestone.

Do not silently make major architectural decisions.

Ask for approval when a decision materially changes the project's direction, dependencies or architecture.

# 13. Definition of Done

A task is not complete simply because code has been written.

A task is complete when:

1. Its acceptance criteria are satisfied.
2. Relevant tests have been executed.
3. Results have been recorded.
4. Documentation has been updated.
5. The daily journal has been updated where applicable.
6. Changes have been committed.
7. Changes have been pushed successfully, or a push failure has been explicitly documented.
8. The task tracker reflects the correct status.

A hardware feature additionally requires physical verification before it can be described as working.

An AppImage release additionally requires a successful packaging and launch test.

# 14. Immediate Instructions for the First Working Session

Follow this sequence exactly.

### Step 1 — Inspect the repository

- Check repository state.
- Check the active branch.
- Review existing files and commits.
- Identify existing useful work.
- Do not overwrite or discard anything without approval.

### Step 2 — Establish the Git baseline

- Confirm Git configuration.
- Confirm GitHub access.
- Establish a clean baseline commit if needed.
- Push and verify the baseline.

### Step 3 — Create the initial documentation foundation

Create only the necessary initial project documents:

- `docs/README.md`
- `docs/project/objectives.md`
- `docs/project/roadmap.md`
- `docs/project/task-tracker.md`
- `docs/project/NEXT-SESSION.md`
- `docs/journal/YYYY-MM-DD.md`

Record the initial project state and timestamp.

### Step 4 — Conduct the toolchain assessment

Inspect the available environment and produce the report described in Section 3.

Do not start investigating the original application or implementing GTK4.

### Step 5 — Document and commit

- Record the toolchain findings.
- Record missing tools and permission limitations.
- Update the task tracker.
- Update the daily journal.
- Commit the completed documentation.
- Push to GitHub.
- Verify the push.

### Step 6 — Present findings and wait

Present the toolchain assessment and recommended next steps.

Wait for approval before proceeding to the next milestone.

# 15. Final Engineering Principles

The following principles take priority throughout the project:

1. Correctness over speed.
2. Verified evidence over assumptions.
3. Physical hardware behaviour over simulated results.
4. Small completed tasks over large unfinished implementations.
5. Frequent Git commits and pushes.
6. Continuous timestamped documentation.
7. Clear session handovers.
8. Maintainable Python architecture.
9. GTK4 for the graphical interface.
10. One shared implementation for Python execution and AppImage distribution.

The project must remain recoverable and understandable across multiple working sessions, different agents and unexpected usage-limit interruptions.

**The objective is not to produce code as quickly as possible. It is to build a reliable, properly engineered GTK4 application that genuinely communicates with the GK65 and can be maintained and distributed independently.**

---

**Immediate priority: Inspect the repository, establish the Git baseline, assess the available toolchain, document the findings, commit and push. Then stop and request approval before beginning the actual investigation.**

# Additional Mandatory Requirements

## 16. Project Brief Preservation

This engineering brief is the authoritative project instruction document.

It must be stored in the Git repository at:

`docs/project/PROJECT-BRIEF.md`

Requirements:

- Copy the complete original brief into this file.
- Preserve all sections and requirements.
- Commit and push the document to GitHub.
- Do not replace it with a shortened summary.
- Do not silently remove or weaken any requirements.
- Keep it available throughout the project's development.

### Mandatory review procedure

At the beginning of every new working session, the agent must:

1. Read `docs/project/PROJECT-BRIEF.md` in its entirety.
2. Read `docs/project/NEXT-SESSION.md`.
3. Review `docs/project/task-tracker.md`.
4. Read the latest daily engineering journal.
5. Check the current Git branch and working tree.

The project brief must be treated as persistent engineering instructions, not merely initial conversation context.

If any proposed change conflicts with the brief, identify the conflict and request approval before proceeding.

Changes to the brief itself require explicit approval.

## 17. Privileged Hardware Access and Sudo Authentication

The application may require elevated privileges for certain hardware operations.

**Requesting the user's sudo password when necessary is acceptable.**

The project must not reject an implementation simply because certain hardware operations require administrator privileges.

The Linux application should investigate the appropriate permission model for accessing the GK65.

Consider:

- Direct HID device permissions.
- udev rules.
- User-group access.
- Polkit integration.
- A privileged helper process.
- Sudo authentication where genuinely necessary.

The preferred solution should use the least privileges necessary while remaining reliable.

### Authentication requirements

If elevated privileges are required:

- Explain why they are necessary.
- Clearly identify which operations require them.
- Use an appropriate system authentication mechanism.
- Allow the user to enter their password through a trusted system authentication prompt.
- Do not store, log or otherwise retain the sudo password.
- Do not request the password through an ordinary application text field.
- Do not run the entire graphical application as root unless there is a compelling technical reason.
- Keep privileged operations isolated from the normal application process wherever practical.

The application should ideally request authentication only when a privileged operation is actually required.

### Reference behaviour

The user is comfortable with applications such as Input Remapper requesting administrator authentication when required.

A similar user experience is acceptable for GK65.

The priority is reliable, secure communication with the physical keyboard, not avoiding authentication prompts at all costs.

### Documentation

Document:

- Which hardware operations require elevated permissions.
- Why those permissions are needed.
- How authentication is performed.
- How permissions are configured.
- Any udev rules or privileged helper components.
- How users can troubleshoot permission failures.

Include privileged-access testing in the project's hardware integration and release testing.
