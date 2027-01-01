import contextlib, io, json, plistlib, tempfile, unittest
from pathlib import Path
import efi as E
import make_example as M
import tool


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir, self.c = Path(t.name), M.config()

    def found(self, macos=None, level=None):
        self.oc = self.oc if hasattr(self, 'oc') else M.build(self.dir, self.c)
        return [f'{w}: {t}' for x, w, t in E.Check(self.dir, macos).found if level in (None, x)]

    def one(self, part, macos=None, level='error'):
        rows = self.found(macos, level)
        self.assertEqual(len(rows), 1, rows)
        self.assertIn(part, rows[0])


class Folder(Base):
    def test_good(self):
        for v in (None, '15', '26'):
            self.assertEqual(self.found(v), [])

    def test_each_start_folder(self):
        M.build(self.dir)
        for p in ('', 'EFI', 'EFI/OC'):
            self.assertEqual(E.Check(self.dir / p).found, [])

    def test_missing_files(self):
        for name in ('EFI/BOOT/BOOTx64.efi', 'EFI/OC/OpenCore.efi', 'EFI/OC/Drivers/HfsPlus.efi', 'EFI/OC/ACPI/SSDT-EC-USBX.aml', 'EFI/OC/Kexts/WhateverGreen.kext/Contents/MacOS/WhateverGreen'):
            oc = M.build(self.dir)
            (self.dir / name).unlink()
            self.oc = oc
            self.one(name.split('/')[-1])

    def test_spelling_counts(self):
        self.c['UEFI']['Drivers'][0]['Path'] = 'hfsplus.efi'
        self.one('hfsplus.efi is switched on, but the file is not')

    def test_extra_file(self):
        self.oc = M.build(self.dir)
        (self.oc / 'ACPI/SSDT-OLD.aml').write_bytes(b'')
        self.one('SSDT-OLD.aml lies in the folder', level='note')

    def test_clover_sections(self):
        self.c['RtVariables'] = {}
        self.one('RtVariables')


class Kexts(Base):
    def test_order(self):
        self.c = M.config(('VirtualSMC', 'Lilu', 'WhateverGreen', 'USBMap'))
        self.one('VirtualSMC.kext stands before Lilu.kext')

    def test_missing_need(self):
        self.c = M.config(('VirtualSMC', 'USBMap'))
        rows = self.found(level='error')
        self.assertTrue(any('needs as.vit9696.Lilu' in r for r in rows) and any('Lilu.kext is not loaded' in r for r in rows))

    def test_executable(self):
        self.c['Kernel']['Add'][0]['ExecutablePath'] = ''
        self.one('should be Contents/MacOS/Lilu')
        del self.oc
        self.c = M.config()
        self.c['Kernel']['Add'][3]['ExecutablePath'] = 'Contents/MacOS/USBMap'
        self.one('leave the field empty')

    def test_twice(self):
        self.c['Kernel']['Add'].append(dict(self.c['Kernel']['Add'][2]))
        self.one('in the list twice')

    def test_kernel_range(self):
        self.c['Kernel']['Add'][2]['MaxKernel'] = '24.99.99'
        self.assertEqual(self.found('15'), [])
        self.one('not loaded on macOS 26', '26', 'note')


class Settings(Base):
    def test_model(self):
        self.c['PlatformInfo']['Generic']['SystemProductName'] = 'iMac19,1'
        self.assertEqual(self.found('15'), [])
        self.one('does not support macOS 26 on iMac19,1', '26')

    def test_model_limits(self):
        for version, good, bad in (('14', 'MacBookPro15,1', 'MacBookPro14,1'), ('15', 'MacBookAir9,1', 'MacBookAir8,2'), ('12', 'MacBookPro11,4', 'MacBookPro11,3'), ('13', 'MacPro7,1', 'MacPro6,1')):
            for name, n in ((good, 0), (bad, 1)):
                self.c['PlatformInfo']['Generic']['SystemProductName'] = name
                M.build(self.dir, self.c)
                self.oc = True
                self.assertEqual(len([r for r in self.found(version, 'error') if 'PlatformInfo' in r]), n, name)

    def test_sample_serials(self):
        self.c['PlatformInfo']['Generic']['SystemSerialNumber'] = 'W00000000001'
        self.one('SystemSerialNumber', level='warning')

    def test_port_limit(self):
        self.c['Kernel']['Quirks']['XhciPortLimit'] = True
        self.assertEqual(self.found(), [])
        self.one('XhciPortLimit', '26', 'warning')

    def test_security(self):
        self.c['Misc']['Security'].update(Vault='Secure', SecureBootModel='Default', DmgLoading='Any')
        self.assertEqual(len(self.found('15', 'error')), 2)
        self.one('iBridged', '15', 'warning')

    def test_sip(self):
        self.c['NVRAM']['Add']['7C436110-AB2A-4BBB-A880-FE41995C9F82']['csr-active-config'] = bytes.fromhex('03000000')
        self.one('SIP', level='warning')

    def test_amd(self):
        self.c['Kernel']['Patch'] = [{'Enabled': True, 'Comment': 'algrey - Force cpuid_cores_per_package', 'Replace': bytes.fromhex('BA0000000090')}]
        rows = self.found(level='error')
        self.assertEqual(len(rows), 2)
        self.assertTrue(any('core count' in r for r in rows) and any('ProvideCurrentCpuInfo' in r for r in rows))

    def test_old_driver_list(self):
        self.c['UEFI']['Drivers'] = ['HfsPlus.efi', 'OpenRuntime.efi']
        self.one('old form')


class Commands(Base):
    def run_tool(self, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(list(a))
        return code, out.getvalue()

    def test_exit_codes(self):
        M.build(self.dir)
        self.assertEqual(self.run_tool(str(self.dir), '--macos', '26'), (0, '\n0 errors, 0 warnings.\n'))
        self.c['Kernel']['Add'][0]['Enabled'] = False
        M.build(self.dir, self.c)
        code, text = self.run_tool(str(self.dir), '--json')
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(text))

    def test_serials_are_never_shown(self):
        M.build(self.dir, self.c)
        self.c['PlatformInfo']['Generic']['ROM'] = b''
        M.build(self.dir, self.c)
        self.assertNotIn('C02EXAMPLE', self.run_tool(str(self.dir))[1])

    def test_no_config(self):
        for content in (None, b'junk', plistlib.dumps([1])):
            if content is not None:
                (self.dir / 'config.plist').write_bytes(content)
            with self.assertRaises(SystemExit):
                tool.main([str(self.dir)])


if __name__ == '__main__':
    unittest.main()
