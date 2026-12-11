# GK65 – Windows VM Setup

Use the Windows VM to run the official Geeky keyboard utility when you need OEM functionality, firmware updates, or keyboard recovery.

The VM passes the physical GK65 USB device directly to Windows. Keyboard configuration is stored onboard, so the VM does not need to be running for your settings to remain active.

## 1. Install virtualisation tools (one time)

Run:

```bash
ujust setup-virtualization
```

Reboot when installation is complete.

## 2. Obtain Tiny10 and create the VM (one time)

This VM uses **Tiny10 23H2** by NTDEV, a lightweight modified Windows 10 installation.

1. Visit https://archive.org/details/tiny-10-23-h2
2. Download the ISO image.
3. Open **Virtual Machine Manager**.
4. Create a new virtual machine using the downloaded ISO as installation media.
5. Configure the VM and allocate its virtual disk.
6. Name the VM `GK65`.
7. Install Tiny10 and complete the initial Windows setup.

Keep the ISO somewhere safe if you may need to recreate the VM later.

**Note:** Tiny10 is an unofficial modified Windows distribution, not an original Microsoft ISO. Use it with that trade-off in mind.

## 3. Attach the GK65 USB device

The keyboard must be explicitly passed through to the VM so Windows can access it.

1. Connect the GK65 to the Linux machine.
2. Open **Virtual Machine Manager**.
3. Select `GK65` and open its hardware details.
4. Click **Add Hardware**.
5. Select **USB Host Device**.
6. Find the GK65 (USB ID `3532:c0c2`).
7. Select it and click **Finish**.

The GK65 should now be attached to the VM. Windows should detect it as a USB device.

**Important:** While the VM owns the USB device, the keyboard is unavailable to Linux. Use another keyboard to control the host.

If the keyboard is disconnected and reconnected, you may need to remove and re-add the USB device in the VM hardware settings.


## 4. Configure USB permissions (one time)

Add a udev rule so QEMU/libvirt can access the GK65 USB device.

```bash
sudo tee /etc/udev/rules.d/70-gk65-usb.rules <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="3532", ATTR{idProduct}=="c0c2", MODE="0666", TAG+="uaccess"
EOF

sudo udevadm control --reload-rules
sudo udevadm trigger
```

This rule grants access to the USB device for VM passthrough. No separate `hidraw` rule is required.

## 5. Start the Windows VM

Start the VM:

```bash
flatpak run --command=virsh org.virt_manager.virt-manager start GK65-Windows
```

Open the VM display:

```bash
flatpak run --command=spicy org.virt_manager.virt-manager -h 127.0.0.1 -p 5900
```

Alternatively, open **Virtual Machine Manager** and double-click `GK65`.

## 6. Install the official Geeky utility (one time)

Inside Windows:

1. Open a browser.
2. Visit https://geeky.gg/pages/download
3. Download `GK_Series_Setup_v3.2.0.exe`.
4. Install and launch the utility.

Version 3.2.0 is the version used for the GK65.

The utility should detect the keyboard once USB passthrough is working.

## 7. Everyday use

Whenever you need the Geeky utility:

1. Start `GK65`.
2. Open the VM display using `spicy`.
3. Configure the keyboard using the Geeky utility.
4. Shut down Windows normally when finished.

**Your keyboard settings are saved directly to the keyboard.** They remain active after Windows shuts down and the keyboard returns to Linux.

## Keyboard notes and troubleshooting

### USB ownership

While the VM has the keyboard attached, Windows owns the physical USB device.

You will need another keyboard to control Linux while the GK65 is passed through to Windows.

When the VM releases the device, the GK65 becomes available to Linux again.

### Keyboard not detected

If the Geeky utility reports that no device is connected, or the keyboard stops responding:

1. Shut down or stop the VM.
2. Unplug and reconnect the GK65 if necessary.
3. Start the VM again.

If Windows or the VM gets stuck, you can forcibly stop it:

```bash
flatpak run --command=virsh org.virt_manager.virt-manager destroy GK65-Windows
```

This is equivalent to pulling the power on a physical machine, so use it only when a normal shutdown is not possible.

Then start the VM again using the command in section 4.

### Viewer shortcuts

- `Shift+F11` – Toggle fullscreen.
- `Shift+F12` – Release keyboard and mouse capture.
- If the viewer traps input, close it from another Linux terminal:

```bash
pkill -x spicy
```

## VM files and migration

The VM already exists on this machine.

- Virtual disk: `~/Downloads/GK65-VM/`
- Domain XML: `~/Projects/gk65/GK65-Windows.xml`

To move the VM to another machine:

1. Copy the virtual disk and XML file.
2. Install and configure virtualisation tools on the new machine.
3. Recreate the USB udev rule.
4. Update the disk paths in the XML to match the new machine.
5. Define the VM:

```bash
flatpak run --command=virsh org.virt_manager.virt-manager define domain.xml
```

6. Start the VM as described in section 4.

The Windows installation and Geeky utility are already on the virtual disk, so there is no need to reinstall Tiny10 or the Geeky utility when migrating the VM.
