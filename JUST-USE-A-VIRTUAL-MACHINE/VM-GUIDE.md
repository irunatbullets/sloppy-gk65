# GK65 on Windows VM - quick setup

Use this if the native Linux app can't do what you need (firmware update, full
OEM features, recovery). The VM is only for running the official Geeky utility.

## 1. Install the VM tools (one time)

```bash
ujust setup-virtualization
```

Then **reboot**.

## 2. udev rules (one time)

These give QEMU access to the keyboard and give local tools access to its HID
nodes. Run both blocks:

```bash
sudo tee /etc/udev/rules.d/70-gk65-usb.rules <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="3532", ATTR{idProduct}=="c0c2", MODE="0666", TAG+="uaccess"
EOF

sudo udevadm control --reload-rules && sudo udevadm trigger
```

## 3. Start the VM

```bash
flatpak run --command=virsh org.virt_manager.virt-manager start GK65-Windows
flatpak run --command=spicy org.virt_manager.virt-manager -h 127.0.0.1 -p 5900
```

The second command opens the Windows screen. (You can also open the
**Virtual Machine Manager** app and double-click `GK65-Windows`.)

## 4. Install the Geeky utility inside Windows

In the VM, open the browser and go to <https://geeky.gg/pages/download>,
download **GK_Series_Setup_v3.2.0.exe** (v3.2 is the one for the GK65) and
install it. Launch the utility - it should see the keyboard right away.

## 5. Later use

Same as step 3 - start the VM, open the viewer, use the utility. Configure
whatever you need; the settings are saved **on the keyboard itself**.

When the VM is closed, the keyboard comes back to Linux with the new settings.

## Keyboard notes

- While the VM runs it **owns the keyboard** - use another keyboard on Linux.
- After a replug (or if the utility says "no device"), restart the VM:
  `flatpak run --command=virsh org.virt_manager.virt-manager destroy GK65-Windows`
  then start it again.
- Viewer shortcuts: **Shift+F11** fullscreen, **Shift+F12** release keyboard.
  If it traps you: `pkill -x spicy` from another terminal.
- The VM already exists on this machine (disk in `~/Downloads/GK65-VM/`,
  XML copy in `~/Projects/gk65/GK65-Windows.xml`). On another machine, copy
  both, fix the paths in the XML, then:
  `flatpak run --command=virsh org.virt_manager.virt-manager define domain.xml`
