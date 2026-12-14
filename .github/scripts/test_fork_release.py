import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("fork_release", Path(__file__).with_name("fork_release.py"))
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ForkReleaseTests(unittest.TestCase):
    def test_version_and_native_upgrade_order(self):
        self.assertLess(release.parse_tag("1.5.1-gx.9")[2], release.parse_tag("1.5.1-gx.10")[2])
        self.assertLess(release.parse_tag("1.5.1-gx.999")[2], release.parse_tag("1.5.2-gx.1")[2])
        for tag in ["nightly", "1.5.1", "v1.5.1-gx.1", "1.5.1-gx.0", "1.5.1-gx.1000", "1.5.1-gx.1;echo bad"]:
            with self.assertRaises(ValueError):
                release.parse_tag(tag)

    def test_prepare_stamps_identity_without_breaking_native_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ["Cargo.toml", "res/fork-version", "flutter/pubspec.yaml", "flutter/android/app/build.gradle", "build.py", "res/msi/preprocess.py", "res/PKGBUILD", "res/rpm.spec"]:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(release.ROOT / name, target)
            base = release.package_version()
            tag = base + "-gx.2"
            with patch.object(release, "ROOT", root), patch.object(os, "environ", {"GITHUB_JOB": "build-rustdesk-android"}):
                release.prepare(tag)
                self.assertEqual(release.package_version(), base)
                self.assertEqual((root / "res/fork-version").read_text(encoding="utf-8").strip(), tag)
                self.assertIn("+" + str(release.parse_tag(tag)[2]), (root / "flutter/pubspec.yaml").read_text(encoding="utf-8"))
                self.assertIn("output.versionCodeOverride = " + str(release.parse_tag(tag)[2]), (root / "flutter/android/app/build.gradle").read_text(encoding="utf-8"))
                self.assertIn("Version: %s-gx.2", (root / "build.py").read_text(encoding="utf-8"))
                self.assertIn("Release:    2.gx", (root / "res/rpm.spec").read_text(encoding="utf-8"))

    def test_incomplete_or_published_release_cannot_be_finalized(self):
        tag = "1.5.1-gx.1"
        with patch.object(release, "check_source", return_value=("1.5.1", "1.5.0")):
            for value in [None, {"draft": False}, {"draft": True, "assets": []}]:
                with patch.object(release, "release", return_value=value), self.assertRaises(ValueError):
                    release.finalize(tag, Path("unused"))
        self.assertEqual(release.normalized_name("rustdesk-1.5.1-universal-signed.apk", "1.5.1", tag), f"rustdesk-{tag}-universal.apk")

    def test_apk_architecture_offsets_cannot_break_universal_upgrades(self):
        tag = "1.5.1-gx.2"
        expected = release.parse_tag(tag)[2]
        with patch.object(os, "environ", {"ANDROID_HOME": "/sdk", "ANDROID_SIGN_TOOL_VERSION": "36.0.0"}):
            for offset in [1000, 2000, 4000]:
                with patch.object(release, "command", return_value=f"package: name='rustdesk' versionCode='{expected + offset}'"), self.assertRaises(ValueError):
                    release.verify_apk(tag, Path("arm.apk"))
            badging = f"package: name='com.gxdesk.android' versionCode='{expected}'\napplication-label:'GxDesk'"
            with patch.object(release, "verify_android_controller"), patch.object(release, "command", side_effect=[badging, ""]):
                release.verify_apk(tag, Path("universal.apk"))

    def test_android_controller_excludes_host_files_and_components(self):
        app = release.ROOT / "flutter/android/app"
        main = app / "src/main"
        self.assertNotIn("upstreamHost", (app / "build.gradle").read_text(encoding="utf-8"))
        for path in main.rglob("*.kt"):
            self.assertNotIn(path.stem, release.ANDROID_HOST_COMPONENTS, f"Host source in main: {path}")
        manifest = ET.parse(main / "AndroidManifest.xml")
        components = [node.get("{http://schemas.android.com/apk/res/android}name")
                      for node in manifest.findall("application/*")
                      if node.tag in ("service", "receiver")
                      and node.get("{http://schemas.android.com/tools}node") != "remove"]
        self.assertEqual(components, [".RemoteSessionService"], "Review new Android services and receivers")
        service = manifest.find("application/service")
        android = "{http://schemas.android.com/apk/res/android}"
        self.assertEqual(service.get(android + "foregroundServiceType"), "connectedDevice")
        self.assertEqual(service.get(android + "exported"), "false")
        self.assertEqual(service.get(android + "stopWithTask"), "true")

    def test_android_controller_jni_after_upstream_merge(self):
        # Only src/main calls belong in GxDesk. Calls in src/upstreamHost stay upstream-only.
        kotlin = release.ROOT / "flutter/android/app/src/main/kotlin"
        calls = {method for path in kotlin.rglob("*.kt")
                 for method in re.findall(r"\bFFI\.(\w+)\s*\(", path.read_text(encoding="utf-8"))}
        declarations = re.findall(r"\bexternal\s+fun\s+(\w+)", (kotlin / "ffi.kt").read_text(encoding="utf-8"))
        rust = release.command("git", "grep", "-hE", r"fn[[:space:]]+Java_ffi_FFI_", "--", "src/*.rs", "libs/*.rs")
        exports = re.findall(r"\bfn\s+Java_ffi_FFI_(\w+)", rust)
        self.assertEqual(calls, release.ANDROID_CONTROLLER_JNI, "Review calls in src/main, excluding upstreamHost")
        self.assertCountEqual(declarations, release.ANDROID_CONTROLLER_JNI, "Check ffi.kt declarations")
        self.assertCountEqual(exports, release.ANDROID_CONTROLLER_JNI, "Check Rust JNI exports")

    def test_android_controller_checks_all_dex_files_and_native_libraries(self):
        controller = b"".join(f"Java_ffi_FFI_{method} T 100 4\n".encode() for method in release.ANDROID_CONTROLLER_JNI)
        registrant = b"Lio/flutter/plugins/GeneratedPluginRegistrant;"
        session = ('android.permission.FOREGROUND_SERVICE android.permission.FOREGROUND_SERVICE_CONNECTED_DEVICE '
                   'android.permission.POST_NOTIFICATIONS android.permission.CHANGE_NETWORK_STATE '
                   'com.carriez.flutter_hbb.RemoteSessionService" ')
        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "universal.apk"
            for manifest, dex, native, error in [
                ("", registrant, controller, None),
                ("", b"", controller, "missing Flutter plugin registrant"),
                ("android.permission.SYSTEM_ALERT_WINDOW", b"", controller, "host permission"),
                ("android.permission.FOREGROUND_SERVICE_MEDIA_PROJECTION", registrant, controller, "foreground permissions"),
                ("android.permission.FOREGROUND_SERVICE_MICROPHONE", registrant, controller, "foreground permissions"),
                ('.MainService"', registrant, controller, "host component"),
                ("", b"Landroid/accessibilityservice/AccessibilityService;", controller, "classes2.dex"),
                ("", registrant, controller + b"Java_ffi_FFI_startServer T 110 4\n", "lib/x86_64.*startServer"),
                ("", registrant, controller + b"Java_ffi_FFI_setInputServiceOpen T 110 4\n", "unexpected JNI.*setInputServiceOpen"),
                ("", registrant, controller + b"Java_ffi_FFI_newHostMethod T 110 4\n", "unexpected JNI.*newHostMethod"),
                ("", registrant, controller.replace(b"Java_ffi_FFI_onAppStart T 100 4\n", b""), "missing JNI.*onAppStart"),
                ("", registrant, controller.replace(b"onAppStart T", b"onAppStart D"), "missing JNI.*onAppStart"),
            ]:
                with self.subTest(error=error), patch.object(release, "command", return_value=session + manifest):
                    with zipfile.ZipFile(apk, "w") as package:
                        package.writestr("classes.dex", b"")
                        package.writestr("classes2.dex", dex)
                        package.writestr("lib/arm64-v8a/librustdesk.so", controller)
                        package.writestr("lib/x86_64/librustdesk.so", native)
                    with patch.object(release.subprocess, "check_output", side_effect=lambda args, input: input):
                        if error:
                            with self.assertRaisesRegex(ValueError, error):
                                release.verify_android_controller(apk, Path("/sdk"))
                        else:
                            release.verify_android_controller(apk, Path("/sdk"))

    def test_finalization_requires_every_build_output_before_writing_completion_marker(self):
        tag = "1.5.1-gx.3"
        # Independent inventory of the supported release matrix.
        suffixes = [
            "x86_64.exe", "x86_64.msi", "aarch64.exe", "aarch64.msi", "x86-sciter.exe",
            "x86_64.dmg", "aarch64.dmg", "aarch64.apk", "armv7.apk", "x86_64.apk", "universal.apk",
            "x86_64.deb", "aarch64.deb", "riscv64.deb", "armv7-sciter.deb", "x86_64-sciter.deb",
            "x86_64.AppImage", "aarch64.AppImage", "x86_64.flatpak", "aarch64.flatpak",
            "x86_64-sciter.flatpak", "ios-unsigned.xcarchive.zip", "unsigned.tar.gz",
            "3-x86_64.pkg.tar.zst", "3.gx.x86_64.rpm", "3.gx.aarch64.rpm",
            "3.gx.x86_64-suse.rpm", "3.gx.aarch64-suse.rpm",
        ]
        names = [f"rustdesk-{tag}-{suffix}" for suffix in suffixes]
        names.append("rustdesk.sbom.json")
        lock = release.suite.load()
        for component, targets in [("server", ["x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu", "x86_64-pc-windows-msvc"]),
                                   ("account", ["x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu", "x86_64-pc-windows-msvc", "aarch64-apple-darwin", "x86_64-apple-darwin"])]:
            prefix = "rustdesk-server" if component == "server" else "rustdesk-account-server"
            names += [f"{prefix}-{lock[component]['version']}-{target}" + (".zip" if "windows" in target else ".tar.gz") for target in targets]
        names += [f"rustdesk-account-server-{lock['account']['version']}-docker-linux-x86_64.tar.gz",
                  f"rustdesk-hbb-common-client-{lock['client_common']}.tar.gz",
                  f"rustdesk-hbb-common-server-{lock['server']['common']}.tar.gz",
                  f"rustdesk-{tag}-server-guide.zip", "suite-components.json"]
        self.assertEqual(len(names), 42)
        assets = [{"id": i, "name": name, "size": 1} for i, name in enumerate(names)]
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(release, "check_source", return_value=("1.5.1", "1.5.0")), \
                patch.object(release, "command", return_value="source-commit") as command:
            destination = Path(directory)
            for asset in assets:
                (destination / asset["name"]).write_bytes(b"x")
            source_manifest = destination / "suite-components.json"
            source_manifest.write_text(json.dumps(release.suite.manifest(tag, "source-commit")))
            for missing in assets:
                with self.subTest(missing=missing["name"]), \
                        patch.object(release, "release", return_value={"draft": True, "assets": [a for a in assets if a != missing]}), \
                        self.assertRaisesRegex(ValueError, "Build assets incomplete"):
                    release.finalize(tag, destination)
                command.assert_not_called()
                self.assertFalse((destination / "fork-release.json").exists())
            with patch.object(release, "release", return_value={"draft": True, "assets": assets}):
                release.finalize(tag, destination)
            manifest = json.loads((destination / "fork-release.json").read_text())
            self.assertEqual({a["name"] for a in manifest["assets"]}, set(names))
            self.assertEqual(Path(command.call_args.args[4]).name, "fork-release.json")
            source_manifest.write_text(json.dumps(release.suite.manifest("different-release", "source-commit")))
            command.reset_mock()
            with patch.object(release, "release", return_value={"draft": True, "assets": assets}), \
                    self.assertRaisesRegex(ValueError, "pinned source manifest"):
                release.finalize(tag, destination)
            self.assertFalse(any("upload" in call.args or "edit" in call.args for call in command.call_args_list))

    def test_client_renaming_never_changes_companion_versions(self):
        for name in ["rustdesk-server-1.5.1-x86_64-unknown-linux-gnu.tar.gz", "rustdesk-account-server-1.5.1-x86_64-pc-windows-msvc.zip"]:
            self.assertEqual(release.normalized_name(name, "1.5.1", "1.5.1-gx.3"), name)
        self.assertEqual(release.normalized_name("rustdesk-unattended-wayland-1.5.1-x86_64.deb", "1.5.1", "1.5.1-gx.3"), "rustdesk-unattended-wayland-1.5.1-gx.3-x86_64.deb")


if __name__ == "__main__":
    unittest.main()
