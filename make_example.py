"""Builds a small, made-up EFI folder for the tests and for trying the tool. The files in it are empty stand-ins."""
import plistlib
import sys
from pathlib import Path

KEXTS = {'Lilu': ('as.vit9696.Lilu', {}), 'VirtualSMC': ('as.vit9696.VirtualSMC', {'as.vit9696.Lilu': '1.2.0'}), 'WhateverGreen': ('as.vit9696.WhateverGreen', {'as.vit9696.Lilu': '1.2.0'}), 'USBMap': ('com.example.USBMap', None)}


def config(names=('Lilu', 'VirtualSMC', 'WhateverGreen', 'USBMap')):
    add = [{'Arch': 'x86_64', 'BundlePath': f'{n}.kext', 'Comment': '', 'Enabled': True, 'ExecutablePath': f'Contents/MacOS/{n}' if KEXTS[n][1] is not None else '', 'MaxKernel': '', 'MinKernel': '', 'PlistPath': 'Contents/Info.plist'} for n in names]
    return {'ACPI': {'Add': [{'Comment': '', 'Enabled': True, 'Path': 'SSDT-EC-USBX.aml'}]},
            'Booter': {'Quirks': {'EnableWriteUnprotector': False, 'RebuildAppleMemoryMap': True, 'SyncRuntimePermissions': True}},
            'DeviceProperties': {'Add': {}},
            'Kernel': {'Add': add, 'Patch': [], 'Quirks': {'DisableIoMapper': True, 'XhciPortLimit': False}},
            'Misc': {'Security': {'DmgLoading': 'Signed', 'ScanPolicy': 0, 'SecureBootModel': 'Disabled', 'Vault': 'Optional'}},
            'NVRAM': {'Add': {'7C436110-AB2A-4BBB-A880-FE41995C9F82': {'boot-args': '-v keepsyms=1', 'csr-active-config': bytes(4)}}, 'Delete': {'7C436110-AB2A-4BBB-A880-FE41995C9F82': ['boot-args']}},
            'PlatformInfo': {'Automatic': True, 'Generic': {'MLB': 'C02EXAMPLE0000001', 'ROM': bytes.fromhex('020000000001'), 'SystemProductName': 'iMac20,1', 'SystemSerialNumber': 'C02EXAMPLE01', 'SystemUUID': '12345678-1234-1234-1234-123456789ABC'}},
            'UEFI': {'Drivers': [{'Arguments': '', 'Comment': '', 'Enabled': True, 'LoadEarly': False, 'Path': p} for p in ('HfsPlus.efi', 'OpenRuntime.efi')]}}


def build(folder, c=None):
    oc = Path(folder) / 'EFI/OC'
    for p in ('EFI/BOOT/BOOTx64.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/Drivers/HfsPlus.efi', 'EFI/OC/Drivers/OpenRuntime.efi', 'EFI/OC/ACPI/SSDT-EC-USBX.aml'):
        q = Path(folder) / p
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(b'')
    for n, (ident, libs) in KEXTS.items():
        k = oc / f'Kexts/{n}.kext/Contents'
        k.mkdir(parents=True, exist_ok=True)
        info = {'CFBundleIdentifier': ident, 'CFBundlePackageType': 'KEXT'}
        if libs is not None:
            info.update(CFBundleExecutable=n, OSBundleLibraries={'com.apple.kpi.bsd': '12.0.0', **libs})
            (k / 'MacOS').mkdir(exist_ok=True)
            (k / 'MacOS' / n).write_bytes(b'')
        (k / 'Info.plist').write_bytes(plistlib.dumps(info))
    (oc / 'config.plist').write_bytes(plistlib.dumps(c or config(), sort_keys=False))
    return oc


if __name__ == '__main__':
    target = sys.argv[1] if len(sys.argv) > 1 else 'example'
    c = config(('WhateverGreen', 'Lilu', 'VirtualSMC', 'USBMap'))
    c['PlatformInfo']['Generic']['SystemProductName'] = 'iMac19,1'
    c['Kernel']['Quirks']['XhciPortLimit'] = True
    c['ACPI']['Add'].append({'Comment': '', 'Enabled': True, 'Path': 'SSDT-AWAC.aml'})
    build(target, c)
    print(f'{target}: an EFI folder with four mistakes. Try: python tool.py {target} --macos 26')
