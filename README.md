# OpenCore EFI Check

Checks an OpenCore EFI folder before you restart: missing files, kexts in the wrong order, leftover sample values, and settings that do not fit your macOS version.

**Created and owned by Shoukhin.** Python 3.10 or later, standard library only. Part of the [Hackintosh Guide](https://github.com/Shoukhin777/hackintosh-guide).

OpenCore comes with `ocvalidate`, which checks the config file by itself. This tool looks at the folder as well: are the files really there, and does each kext stand after the ones that it asks for? `ocvalidate` knows that order only for a list of well-known kexts. It also checks whether all of it fits the macOS version that you want to start. Use both.

## Use it

    python tool.py E:\ --macos 26          (Windows)
    python tool.py /Volumes/EFI --macos 15

Give it the disk, the `EFI` folder or the `OC` folder. `--macos` takes 10.13 to 26.

## Example

[make_example.py](make_example.py) builds a small made-up EFI folder with four mistakes in it.

    $ python make_example.py example
    $ python tool.py example --macos 26

    ERROR   ACPI: SSDT-AWAC.aml is switched on, but the file is not in the ACPI folder.
    ERROR   Kexts: WhateverGreen.kext stands before Lilu.kext, but it needs it. Move Lilu.kext up.
    ERROR   PlatformInfo: Apple does not support macOS 26 on iMac19,1. The installer will refuse it. Use one of MacBookPro16,1, MacBookPro16,2, MacBookPro16,4, MacPro7,1, iMac20,1, iMac20,2.
    WARNING Kernel: XhciPortLimit is on. Since macOS 11.3 it can cause restart loops. Make a USB map and switch it off.

    3 errors, 1 warning.

`--quiet` leaves out the notes, `--json` gives the same as data. The exit code is 1 if there are errors. Serial numbers are never printed.

## What it checks

- **Files**: everything that is switched on exists, spelled the same way. Files that lie around unused.
- **Kexts**: program and Info.plist paths, double entries, missing needs, order, and version limits (MinKernel, MaxKernel).
- **Drivers**: OpenRuntime and exactly one HFS driver.
- **Mac model**: supported by your macOS version.
- **Settings**: Vault, SecureBootModel, ScanPolicy, pairs of quirks that clash, AMD core count, system protection (SIP), boot arguments.
- **Leftovers**: serial numbers of the sample file, sections from Clover.

It was tried with the real files of OpenCore 1.0.8, Lilu, VirtualSMC, WhateverGreen, VoodooPS2 and BrcmPatchRAM.

## Limits

It does not replace ocvalidate, which checks every setting against the OpenCore version. It cannot know your hardware, so a clean result does not promise a start.

Apple allows macOS only on its own computers. Read the [notes about the license](https://github.com/Shoukhin777/hackintosh-guide/blob/main/docs/01-before-you-start.md#is-it-allowed) first.

## Tests

    python -m unittest -v

The tests run on Linux and Windows with Python 3.10 and 3.13.

## License

MIT. Apple, Mac and macOS are trademarks of Apple Inc. This project has nothing to do with Apple.
