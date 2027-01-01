"""Compares an OpenCore folder with its config.plist and with the macOS version you want to start."""
import os
import plistlib
import re
from pathlib import Path

KERNEL = {'10.13': 17, '10.14': 18, '10.15': 19, '11': 20, '12': 21, '13': 22, '14': 23, '15': 24, '26': 25}
# the last macOS each Mac model can install, and the first model number that a version still accepts
LOWEST = {
    '10.15': {'iMac': (13, 1), 'iMacPro': (1, 1), 'MacPro': (6, 1), 'Macmini': (6, 1), 'MacBook': (8, 1), 'MacBookAir': (5, 1), 'MacBookPro': (9, 1)},
    '11': {'iMac': (14, 4), 'iMacPro': (1, 1), 'MacPro': (6, 1), 'Macmini': (7, 1), 'MacBook': (8, 1), 'MacBookAir': (6, 1), 'MacBookPro': (11, 1)},
    '12': {'iMac': (16, 1), 'iMacPro': (1, 1), 'MacPro': (6, 1), 'Macmini': (7, 1), 'MacBook': (9, 1), 'MacBookAir': (7, 1), 'MacBookPro': (11, 4)},
    '13': {'iMac': (18, 1), 'iMacPro': (1, 1), 'MacPro': (7, 1), 'Macmini': (8, 1), 'MacBook': (10, 1), 'MacBookAir': (8, 1), 'MacBookPro': (14, 1)},
    '14': {'iMac': (19, 1), 'iMacPro': (1, 1), 'MacPro': (7, 1), 'Macmini': (8, 1), 'MacBookAir': (8, 1), 'MacBookPro': (15, 1)},
    '15': {'iMac': (19, 1), 'iMacPro': (1, 1), 'MacPro': (7, 1), 'Macmini': (8, 1), 'MacBookAir': (9, 1), 'MacBookPro': (15, 1)},
}
TAHOE = {'iMac20,1', 'iMac20,2', 'MacPro7,1', 'MacBookPro16,1', 'MacBookPro16,2', 'MacBookPro16,4'}
HFS = {'hfsplus.efi', 'hfspluslegacy.efi', 'hfsplus32.efi', 'openhfsplus.efi', 'vboxhfs.efi'}
SECTIONS = {'ACPI', 'Booter', 'DeviceProperties', 'Kernel', 'Misc', 'NVRAM', 'PlatformInfo', 'UEFI'}


class Problem(ValueError):
    pass


def real(base, rel):
    """True if base/rel exists with exactly this spelling. OpenCore's own file systems ignore case, macOS tools may not."""
    p = base
    for part in rel.replace('\\', '/').strip('/').split('/'):
        try:
            if part not in os.listdir(p):
                return False
        except OSError:
            return False
        p = p / part
    return True


def locate(folder):
    """Finds the folder that holds config.plist: EFI/OC, OC, or the folder itself."""
    f = Path(folder)
    for p in (f / 'EFI/OC', f / 'OC', f):
        if (p / 'config.plist').is_file():
            return p
    raise Problem(f'no config.plist in {folder}, {folder}/OC or {folder}/EFI/OC')


def plist(path):
    try:
        with open(path, 'rb') as f:
            d = plistlib.load(f)
    except OSError as e:
        raise Problem(f'cannot read {path}: {e.strerror}')
    except Exception as e:
        raise Problem(f'{path} is not a readable plist file: {e}')
    if not isinstance(d, dict):
        raise Problem(f'{path} does not hold a dictionary')
    return d


def darwin(text, top):
    """'20.4.0' -> (20, 4, 0); '' -> the open end."""
    if not text:
        return (99,) * 3 if top else (0,) * 3
    return tuple((list(int(x) if x.isdigit() else 0 for x in text.split('.')) + [0, 0])[:3])


def get(d, *path, default=None):
    for p in path:
        if not isinstance(d, dict) or p not in d:
            return default
        d = d[p]
    return d


def entries(c, *path):
    v = get(c, *path, default=[])
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


class Check:
    def __init__(self, folder, macos=None):
        self.oc = locate(folder)
        self.c = plist(self.oc / 'config.plist')
        self.macos, self.found = macos, []
        for part in (self.structure, self.acpi, self.drivers, self.kexts, self.quirks, self.identity, self.security, self.arguments):
            part()

    def add(self, level, where, text):
        self.found.append((level, where, text))

    def structure(self):
        boot = self.oc.parent / 'BOOT/BOOTx64.efi'
        if self.oc.name == 'OC' and self.oc.parent.name == 'EFI':
            if not any(p.name.lower() == 'bootx64.efi' for p in boot.parent.glob('*')):
                self.add('error', 'EFI/BOOT', 'BOOTx64.efi is missing. The PC cannot start from this disk.')
        if not (self.oc / 'OpenCore.efi').is_file():
            self.add('error', 'OC', 'OpenCore.efi is missing.')
        old = [k for k in self.c if k not in SECTIONS and not k.startswith('#')]
        if old:
            self.add('error', 'config', f'Unknown sections: {", ".join(sorted(old))}. They come from Clover or from a configurator app. OpenCore does not use them.')
        for k in sorted(SECTIONS - set(self.c)):
            self.add('error', 'config', f'The section {k} is missing.')
        if any(k.startswith('#WARNING') for k in self.c):
            self.add('note', 'config', 'The #WARNING lines of the sample file are still there. They do no harm. Delete them once you have read them.')

    def files(self, folder, names, where, suffix):
        """Reports files that lie in a folder but are not in the config."""
        base = self.oc / folder
        if base.is_dir():
            known = {n.replace('\\', '/').split('/')[0].lower() for n in names}
            for p in sorted(base.iterdir()):
                if p.name.startswith('._'):
                    self.add('warning', where, f'{p.name} is a leftover from copying on a Mac. Delete it.')
                elif p.suffix.lower() == suffix and p.name.lower() not in known:
                    self.add('note', where, f'{p.name} lies in the folder but is not in the config, so it is not used.')

    def acpi(self):
        rows = entries(self.c, 'ACPI', 'Add')
        on = [r.get('Path', '') for r in rows if r.get('Enabled')]
        for name in on:
            if not real(self.oc / 'ACPI', name):
                self.add('error', 'ACPI', f'{name} is switched on, but the file is not in the ACPI folder.')
            elif not name.lower().endswith('.aml'):
                self.add('error', 'ACPI', f'{name} is not a compiled table. Only .aml files work.')
            if name.lower() == 'dsdt.aml':
                self.add('warning', 'ACPI', 'DSDT.aml replaces a table of your own firmware and breaks with every BIOS update. Use small SSDTs instead.')
        for name in sorted({n for n in on if on.count(n) > 1}):
            self.add('error', 'ACPI', f'{name} is loaded twice.')
        self.files('ACPI', [r.get('Path', '') for r in rows], 'ACPI', '.aml')

    def drivers(self):
        rows = get(self.c, 'UEFI', 'Drivers', default=[])
        if rows and isinstance(rows[0], str):
            self.add('error', 'Drivers', 'The driver list has the old form with plain names. OpenCore 0.7.3 and later need entries. See opencore-update-check.')
            return
        rows = [r for r in rows if isinstance(r, dict)]
        on = [r.get('Path', '') for r in rows if r.get('Enabled')]
        for name in on:
            if not real(self.oc / 'Drivers', name):
                self.add('error', 'Drivers', f'{name} is switched on, but the file is not in the Drivers folder.')
        low = [n.lower() for n in on]
        if 'openruntime.efi' not in low:
            self.add('error', 'Drivers', 'OpenRuntime.efi is not switched on. Most Booter settings do nothing without it.')
        hfs = [n for n in low if n in HFS]
        if not hfs:
            self.add('error', 'Drivers', 'No HFS driver is switched on. The macOS installer and recovery will not show up. Add HfsPlus.efi.')
        elif len(hfs) > 1:
            self.add('error', 'Drivers', f'More than one HFS driver is switched on: {", ".join(hfs)}. Keep one.')
        self.files('Drivers', [r.get('Path', '') for r in rows], 'Drivers', '.efi')

    def kexts(self):
        rows = entries(self.c, 'Kernel', 'Add')
        base, seen, loaded, missing = self.oc / 'Kexts', {}, set(), set()
        now = (KERNEL[self.macos], 0, 0) if self.macos else None
        infos = []
        for i, r in enumerate(rows):
            if not r.get('Enabled'):
                continue
            path = r.get('BundlePath', '')
            name = path.split('/')[-1] or f'entry {i}'
            low, high = darwin(r.get('MinKernel', ''), False), darwin(r.get('MaxKernel', ''), True)
            runs = now is None or low[0] <= now[0] <= high[0]
            if not real(base, path):
                self.add('error', 'Kexts', f'{path} is switched on, but it is not in the Kexts folder.')
                missing.add(name.lower())
                continue
            kext, info = base / path, {}
            pl = r.get('PlistPath', '')
            if not pl or not real(kext, pl):
                self.add('error', 'Kexts', f'{name}: PlistPath "{pl}" does not exist.')
            else:
                try:
                    info = plist(kext / pl)
                except Problem as e:
                    self.add('error', 'Kexts', f'{name}: {e}')
            exe, want = r.get('ExecutablePath', ''), info.get('CFBundleExecutable')
            if exe and not real(kext, exe):
                self.add('error', 'Kexts', f'{name}: ExecutablePath "{exe}" does not exist.' + ('' if want else ' This kext has no program inside, so leave the field empty.'))
            elif want and not exe:
                self.add('error', 'Kexts', f'{name} has a program inside, but ExecutablePath is empty. It should be Contents/MacOS/{want}.')
            if not runs:
                self.add('note', 'Kexts', f'{name} is not loaded on macOS {self.macos}, because of MinKernel or MaxKernel.')
                continue
            if path in seen:
                self.add('error', 'Kexts', f'{name} is in the list twice for the same macOS version.')
            seen[path] = i
            infos.append((name, info))
        ids = {info.get('CFBundleIdentifier'): name for name, info in infos}
        for name, info in infos:
            for dep in info.get('OSBundleLibraries') or {}:
                if dep.startswith('com.apple.') or dep in loaded:
                    continue
                if dep in ids:
                    self.add('error', 'Kexts', f'{name} stands before {ids[dep]}, but it needs it. Move {ids[dep]} up.')
                else:
                    self.add('error', 'Kexts', f'{name} needs {dep}, which is not loaded.')
            loaded.add(info.get('CFBundleIdentifier'))
        names = {n.lower() for n, _ in infos} | missing
        if 'lilu.kext' not in names:
            self.add('error', 'Kexts', 'Lilu.kext is not loaded. Nearly every other kext needs it.')
        if not names & {'virtualsmc.kext', 'fakesmc.kext'}:
            self.add('error', 'Kexts', 'VirtualSMC.kext is not loaded. macOS stops early without it.')
        if {'virtualsmc.kext', 'fakesmc.kext'} <= names:
            self.add('error', 'Kexts', 'VirtualSMC and FakeSMC do the same job. Keep only VirtualSMC.')
        if 'usbtoolbox.kext' in names and not names & {'utbmap.kext', 'utbdefault.kext'}:
            self.add('error', 'Kexts', 'USBToolBox.kext does nothing without your own UTBMap.kext.')
        if 'utbdefault.kext' in names:
            self.add('warning', 'Kexts', 'UTBDefault.kext is only a stand-in. Make your own USB map.')
        if 'brcmfirmwarerepo.kext' in names:
            self.add('error', 'Kexts', 'BrcmFirmwareRepo.kext cannot be loaded by OpenCore. Use BrcmFirmwareData.kext.')
        if self.macos == '26' and 'applealc.kext' in names:
            self.add('note', 'Kexts', 'macOS 26 has no AppleHDA, so AppleALC cannot bring back the sound jacks. HDMI, DisplayPort and USB sound still work.')
        if self.macos and KERNEL[self.macos] >= 21 and names & {'brcmbluetoothinjector.kext', 'intelbluetoothinjector.kext'}:
            self.add('error', 'Kexts', 'The Bluetooth injector kexts are only for macOS 11 and older. From macOS 12 use BlueToolFixup.')
        if self.macos and KERNEL[self.macos] < 21 and 'bluetoolfixup.kext' in names:
            self.add('error', 'Kexts', 'BlueToolFixup is only for macOS 12 and later.')
        self.files('Kexts', [r.get('BundlePath', '') for r in rows], 'Kexts', '.kext')

    def quirks(self):
        b, k = get(self.c, 'Booter', 'Quirks', default={}), get(self.c, 'Kernel', 'Quirks', default={})
        if b.get('EnableWriteUnprotector') and b.get('RebuildAppleMemoryMap'):
            self.add('warning', 'Booter', 'EnableWriteUnprotector and RebuildAppleMemoryMap are both on. They get in each other\'s way. Newer boards need only the second.')
        if b.get('RebuildAppleMemoryMap') and not b.get('SyncRuntimePermissions'):
            self.add('note', 'Booter', 'RebuildAppleMemoryMap is usually used together with SyncRuntimePermissions.')
        if k.get('XhciPortLimit') and self.macos and KERNEL[self.macos] >= 20:
            self.add('warning', 'Kernel', 'XhciPortLimit is on. Since macOS 11.3 it can cause restart loops. Make a USB map and switch it off.')
        if k.get('AppleCpuPmCfgLock') and self.macos and KERNEL[self.macos] >= 22:
            self.add('note', 'Kernel', 'AppleCpuPmCfgLock is for Ivy Bridge and older processors. From macOS 13 it has no use.')
        amd = [p for p in entries(self.c, 'Kernel', 'Patch') if p.get('Enabled') and 'cpuid_cores_per_package' in str(p.get('Comment', ''))]
        if amd and not k.get('ProvideCurrentCpuInfo'):
            self.add('error', 'Kernel', 'The AMD patches are there, but ProvideCurrentCpuInfo is off. macOS will not start.')
        for p in amd:
            v = p.get('Replace')
            if isinstance(v, bytes) and len(v) > 1 and v[0] in (0xB8, 0xBA) and v[1] == 0:
                self.add('error', 'Kernel', 'The core count in the AMD patches is still 0. Enter the number of cores of your processor.')
                break

    def identity(self):
        g = get(self.c, 'PlatformInfo', 'Generic', default={})
        model = str(g.get('SystemProductName', ''))
        m = re.fullmatch(r'([A-Za-z]+)(\d+),(\d+)', model)
        if not m:
            self.add('error', 'PlatformInfo', f'"{model}" is not a Mac model name.')
        elif self.macos:
            n = (int(m[2]), int(m[3]))
            low = LOWEST.get(self.macos, {}).get(m[1])
            bad = model not in TAHOE if self.macos == '26' else self.macos in LOWEST and (low is None or n < low)
            if bad:
                self.add('error', 'PlatformInfo', f'Apple does not support macOS {self.macos} on {model}. The installer will refuse it.' + (' Use one of ' + ', '.join(sorted(TAHOE)) + '.' if self.macos == '26' else ''))
        sample = {'SystemSerialNumber': 'W00000000001', 'MLB': 'M0000000000000001', 'SystemUUID': '00000000-0000-0000-0000-000000000000', 'ROM': b'\x11"3DUf'}
        left = [k for k, v in sample.items() if g.get(k) == v or not g.get(k)]
        if left:
            self.add('warning', 'PlatformInfo', f'Still the values of the sample file, or empty: {", ".join(left)}. Generate your own with GenSMBIOS.')
        if get(self.c, 'PlatformInfo', 'Automatic') is False:
            self.add('warning', 'PlatformInfo', 'Automatic is off, so the Generic values are not used.')

    def security(self):
        s = get(self.c, 'Misc', 'Security', default={})
        model, dmg = s.get('SecureBootModel'), s.get('DmgLoading')
        if s.get('Vault', 'Secure') != 'Optional':
            self.add('error' if s.get('Vault', 'Secure') == 'Secure' else 'note', 'Security', f'Vault is {s.get("Vault", "Secure")}. Without signed files OpenCore stops with "no vault provided". Set it to Optional.')
        if model not in (None, 'Disabled') and dmg == 'Any':
            self.add('error', 'Security', 'DmgLoading may be Any only when SecureBootModel is Disabled.')
        fix = any(r.get('Enabled') and str(r.get('BundlePath', '')).lower() == 'ibridged.kext' for r in entries(self.c, 'Kernel', 'Add'))
        if self.macos in ('14', '15', '26') and model != 'Disabled' and not fix:
            self.add('warning', 'Security', f'SecureBootModel is {model}. From macOS 14.4, updates are found only when it is Disabled (or with iBridged.kext).')
        if s.get('ScanPolicy', 0) != 0:
            self.add('note', 'Security', 'ScanPolicy is not 0, so some disks may be hidden in the boot menu. Use 0 until all works.')

    def arguments(self):
        v = get(self.c, 'NVRAM', 'Add', '7C436110-AB2A-4BBB-A880-FE41995C9F82', default={})
        args = str(v.get('boot-args', '')).split()
        names = [a.split('=')[0] for a in args]
        for n in sorted({n for n in names if names.count(n) > 1}):
            self.add('warning', 'boot-args', f'{n} is there more than once.')
        if 'dart' in names and get(self.c, 'Kernel', 'Quirks', 'DisableIoMapper'):
            self.add('note', 'boot-args', 'dart=0 and DisableIoMapper do the same. The setting alone is enough.')
        if '-lilubetaall' in names:
            self.add('note', 'boot-args', '-lilubetaall is not needed with current kexts. macOS 26 is supported since Lilu 1.7.1.')
        if '-wegoff' in names or '-igfxvesa' in names or '-radvesa' in names:
            self.add('note', 'boot-args', 'Graphics acceleration is switched off by a boot argument. That is good for a test only.')
        sip = v.get('csr-active-config')
        if sip is not None and (not isinstance(sip, bytes) or len(sip) != 4):
            self.add('error', 'NVRAM', 'csr-active-config must be 4 bytes, such as 00000000.')
        elif sip and any(sip):
            self.add('warning', 'NVRAM', f'csr-active-config is {sip.hex().upper()}: a part of the system protection (SIP) is off. 00000000 is the safe value.')
        delete = get(self.c, 'NVRAM', 'Delete', '7C436110-AB2A-4BBB-A880-FE41995C9F82', default=[])
        if args and 'boot-args' not in delete:
            self.add('note', 'NVRAM', 'boot-args is not in the Delete list, so an older value can stay in memory and win.')
