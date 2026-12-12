# GK65 – Windows VM Setup

Use the Windows VM to run the official Geeky keyboard utility when you need OEM functionality, firmware updates, or keyboard recovery.

The VM passes the physical GK65 USB device directly to Windows. Keyboard configuration is stored onboard, so the VM does not need to be running for your settings to remain active.

## 1. Install virtualisation tools (one time)

Install libvirt/QEMU and Virtual Machine Manager for your distribution:

- **Bluefin/ublue:** `ujust setup-virtualization`
- **Fedora/RHEL:** `sudo dnf install @virtualization`
- **Debian/Ubuntu:** `sudo apt install qemu-kvm libvirt-daemon-system virt-manager`
- **Arch:** `sudo pacman -S qemu-full libvirt virt-manager` (then enable `libvirtd`)

Reboot when installation is complete. The commands below use the Flatpak
build of virt-manager (`flatpak run --command=virsh org.virt_manager.virt-manager`);
if you installed it from your distro instead, use plain `virsh` and
`virt-manager`.

## 2. Obtain Tiny10 and create the VM (one time)

This VM uses **Tiny10 23H2** by NTDEV, a lightweight modified Windows 10 installation.

1. Visit https://archive.org/details/tiny-10-23-h2
2. Download the ISO image.
3. Open **Virtual Machine Manager**.
4. Create a new virtual machine using the downloaded ISO as installation media.
5. Configure the VM and allocate its virtual disk.
6. Name the VM `GK65-Windows` (the commands in this guide use this name).
7. Install Tiny10 and complete the initial Windows setup.

Keep the ISO somewhere safe if you may need to recreate the VM later.

**Note:** Tiny10 is an unofficial modified Windows distribution, not an original Microsoft ISO. Use it with that trade-off in mind.

## 3. Attach the GK65 USB device

The keyboard must be explicitly passed through to the VM so Windows can access it.

1. Connect the GK65 to the Linux machine.
2. Open **Virtual Machine Manager**.
3. Select `GK65-Windows` and open its hardware details.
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

Alternatively, open **Virtual Machine Manager** and double-click `GK65-Windows`.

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

1. Start `GK65-Windows`.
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

Then start the VM again using the command in section 5.

### Viewer shortcuts

- `Shift+F11` – Toggle fullscreen.
- `Shift+F12` – Release keyboard and mouse capture.
- If the viewer traps input, close it from another Linux terminal:

```bash
pkill -x spicy
```

## VM files and migration

A VM like this consists of two files: the virtual disk image (usually a
`.qcow2` file, wherever you chose to put it when creating the VM — on the
author's machine that's `~/Downloads/GK65-VM/disk.qcow2`) and its domain
XML definition. Remember where both live on your machine; the exact paths
are up to you.

To move the VM to another machine:

1. Shut the VM down normally.
2. Export its definition (or reuse the XML you originally defined it from):

```bash
virsh dumpxml GK65-Windows > GK65-Windows.xml
```

3. Copy the disk image and the XML file to the new machine.
4. Install and configure virtualisation tools on the new machine
   (section 1) and recreate the USB udev rule (section 4).
5. Update the disk/source paths in the XML to match the new machine.
6. Define the VM (point `define` at wherever you saved the XML):

```bash
flatpak run --command=virsh org.virt_manager.virt-manager define GK65-Windows.xml
```

7. Start the VM as described in section 5.

The Windows installation and Geeky utility are already on the virtual disk, so there is no need to reinstall Tiny10 or the Geeky utility when migrating the VM.
