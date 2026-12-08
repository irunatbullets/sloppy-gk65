# Toolchain Assessment

- **Date:** 2026-12-08T07:20:17+01:00
- **Host:** Linux x86_64 (Fedora-style layout, `/lib64`, Python 3.15.2)
- **Purpose:** First deliverable of the project restart. Record what the
  environment can already do, what is missing, and what needs approval before
  installation.

This assessment was produced by direct inspection of the environment, not by
assumption. Nothing was installed during this assessment.

## 0. Physical hardware access (measured)

The GK65 is connected: `lsusb` reports `ID 3532:c0c2 RY Micro Geeky GK65 gaming Keyboard`.

| Node | Interface | Descriptor evidence | Permission |
|---|---|---|---|
| `/dev/hidraw3` | `input0` (keyboard) | 65-byte descriptor, no report ID `0x04`, no vendor page | `crw-rw---- nobody:nobody` |
| `/dev/hidraw4` | `input1` (vendor config) | 226-byte descriptor, report ID `0x04`, vendor usage page `0xFF00` | `crw-rw---- nobody:nobody` |

- The local user `murray` is a member of group `nobody` (gid 65534), which owns
  both nodes with read/write permission.
- **Verified:** both nodes were opened `O_RDONLY` successfully and a 1-second
  non-blocking read returned no data. That is expected for an idle keyboard;
  the vendor interface only answers queries.
- **Not done:** no HID output report, query or write was sent to the keyboard.
  Any active query requires explicit approval (see AGENTS.md hardware safety).
- **Correction to the project brief:** the brief states USB Vendor ID `0x0DCC`
  (decimal 3532). The actual USB descriptor reports vendor ID **`0x3532`**
  (hexadecimal, decimal 13618) and product ID `0xC0C2`. The `HID_ID` sysfs field
  is hexadecimal: `0003:00003532:0000C0C2`. The brief's `0x0DCC` appears to come
  from interpreting the hex string `3532` as decimal. Confirmed by both
  `/sys/bus/usb/devices/3-2/idVendor` and `lsusb`.

## 1. Tools already installed and available

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.15.2 | Application language |
| pip | 26.1.2 | Python package management |
| `venv` | stdlib | Isolated environments |
| PyGObject (`gi`) | 3.58.1 | GTK4 bindings |
| GTK4 | 4.24.2 | GUI framework (runtime **and** dev headers via `pkg-config`) |
| libadwaita | 1.10.0 | GNOME-style widgets (runtime and dev headers) |
| pytest | 9.1.1 | Automated testing |
| `hid` (hidapi) | 0.16.0 | Alternative HID access (not required by current code) |
| git | present | Version control; `user.name`/`user.email` configured |
| gcc | present | Compilation if needed |
| pkg-config | present | Library discovery |
| ninja | present | Build backend |
| broadwayd | present | Headless GTK display backend for GUI smoke tests |
| pkexec | present | Polkit-based privileged helper (future udev/helper work) |
| udevadm | present | Device/permission inspection |
| lsusb | present | USB enumeration |
| usbhid-dump | present | HID descriptor/report dumping |
| tshark | present | USB traffic capture/analysis |
| rizin / rz-bin | present | Static analysis of the original Windows binaries |
| objdump / readelf / strings | present | Binary inspection |
| fusermount3 | present | FUSE3 support |

## 2. Tools missing from the environment

| Tool | Needed for | Essential? |
|---|---|---|
| GitHub CLI (`gh`) | GitHub workflow alternative to SSH | No |
| GitHub SSH key | `git push` (current remote is `git@github.com:...`) | **Yes - blocker** |
| `appimagetool` | AppImage packaging | Yes (release milestone) |
| `linuxdeploy` + GTK plugin | Bundling GTK4/PyGObject into an AppDir | Yes (release milestone) |
| `patchelf` | Fixing bundled ELF rpaths | Yes (release milestone) |
| PyInstaller / python-appimage | Freezing the Python app | Yes (release milestone) |
| Nuitka | Alternative freezing | No |
| meson | Building GTK dependencies from source | No |
| strace | Low-level HID debugging | No |
| `hidrd-convert` | Descriptor decoding (raw descriptor is readable from sysfs) | No |
| Wireshark GUI | Traffic analysis (tshark is present) | No |
| Ghidra / radare2 | Decompilation (rizin is present) | No |
| `file` | Binary identification | No |
| Xvfb | Headless X (broadwayd already covers headless GTK) | No |
| libfuse2 | Running AppImages directly on this host (only libfuse3 is installed) | No - workaround exists |

**Update (2026-12-08):** Ghidra 12.2 has since been installed under
`tools/ghidra`. Headless use requires
`JDK_JAVA_OPTIONS="-Xlog:os+container=off"` because this JDK prints container
cgroup warnings to stdout, which corrupts the path detection in Ghidra's
`launch.sh`. `gh` is still missing.

## 3. Tools requiring additional permissions

| Tool / operation | Why | Permission |
|---|---|---|
| `git push` | SSH key for `github.com` is not available (verified: `Permission denied (publickey)`) | User must provide a key or token |
| udev rule for `/dev/hidraw*` | Current nodes are group `nobody` rw; on other machines a rule is needed | root (not needed on this host today) |
| Installing libfuse2 / system packages | Direct AppImage execution on this host | root (avoidable) |
| Reading `/dev/hidraw3`/`4` | Hardware communication | Already allowed via group `nobody` |

No sudo was used and no system configuration was changed.

## 4. Tools usable without administrator privileges

- `pip install --user` (or a project venv) for PyInstaller, python-appimage,
  appimage-builder, patchelf Python wheels where available.
- Downloading `appimagetool` and `linuxdeploy` as AppImages from GitHub and
  running them with `APPIMAGE_EXTRACT_AND_RUN=1` (no FUSE2 needed).
- rizin, tshark, usbhid-dump, broadwayd, pkexec (prompts when needed).
- Reading the HID report descriptor from
  `/sys/class/hidraw/hidrawN/device/report_descriptor`.

## 5. Essential versus optional

**Essential, already present:** Python 3.15, GTK4 + libadwaita, PyGObject,
pytest, git.

**Essential, missing:**
- GitHub SSH access (blocker for the mandatory push workflow).
- Packaging: PyInstaller or python-appimage, appimagetool, linuxdeploy (GTK
  plugin) and patchelf.

**Optional:** gh, Ghidra, Wireshark GUI, hidrd, meson, strace, Xvfb, Nuitka.

## 6. Purpose of each tool

- **PyInstaller / python-appimage:** freeze the Python application and its
  dependencies into a relocatable directory tree.
- **appimagetool:** turn an AppDir into a single executable AppImage.
- **linuxdeploy + GTK plugin:** collect shared libraries, GIO modules,
  GdkPixbuf loaders and schemas required by GTK4.
- **patchelf:** set `RPATH`/interpreter on bundled ELF files so they load the
  bundled libraries.
- **tshark / usbhid-dump:** capture and decode USB/HID traffic when confirming
  the protocol against the real device.
- **rizin / objdump / strings:** static analysis of the original Windows
  application and DLLs in `original/`.
- **broadwayd:** run GTK4 headless for automated GUI smoke tests.

## 7. Recommended alternatives

- **No `gh`:** use `git` with SSH (preferred) or an HTTPS token.
- **No `linuxdeploy-plugin-gtk` for GTK4:** the plugin's GTK4 support is
  limited; plan a custom AppDir bundling script that copies GTK4,
  libadwaita, PyGObject, typelibs, GdkPixbuf loaders, GIO modules and
  `gschemas.compiled`.
- **No libfuse2:** run AppImages with `--appimage-extract-and-run`; end users
  on modern distros may need the same fallback.
- **No Xvfb:** use `GDK_BACKEND=broadway` with `broadwayd`.
- **No hidrd:** decode descriptors with a short Python parser or read the raw
  descriptor from sysfs.

## 8. Compatibility concerns

1. **Python 3.15 is very new.** PyInstaller 6.22.3 and python-appimage may not
   support it yet. This must be tested early with a throwaway freeze before
   the release milestone; a fallback is to bundle a python-appimage runtime
   built on an older CPython.
2. **GTK4 AppImage bundling** is the largest packaging risk: PyGObject,
   introspection typelibs, GTK4, libadwaita, GdkPixbuf loaders, GIO modules
   and GSettings schemas all must be shipped and found at runtime.
3. **Device permissions** currently rely on the unusual group `nobody`
   membership. For distribution, a udev rule (root) or a documented group
   is needed.
4. **No graphical session** is available in this environment; GUI work must
   be smoke-tested via broadwayd.
5. **GitHub push is blocked** until SSH credentials are provided.

## 9. Recommended minimum viable toolchain

- **Development now:** Python 3.15 + GTK4 + libadwaita + PyGObject + pytest +
  git (all present).
- **Hardware work:** current hidraw access suffices for read-only tests; an
  approved protocol session is required for active queries.
- **Release milestone:** PyInstaller (or python-appimage) + appimagetool +
  linuxdeploy/patchelf, installed at user level in a venv after approval.
- **Git workflow:** user-provided SSH key for GitHub.

## Approval request

Installing any missing tool (PyInstaller, appimagetool, linuxdeploy,
patchelf) modifies the environment, so work stops here until approved. The
recommended next step after approval is to fix GitHub push access, then
continue the original-application investigation.
