import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.env = os.environ.copy()
        self.env.update(HOME=str(self.home), PATH=f"{self.bin}:{os.defpath}")

    def stub(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)
        return path

    def run_script(self, name, *args, env=None):
        return subprocess.run(
            [str(ROOT / name), *args],
            env=env or self.env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_platform_check_and_supported_installers(self):
        # Given
        self.stub("uname", "echo Linux")
        distribution = self.bin / "distribution"
        self.stub("sed", f'cat "{distribution}"')
        installers = self.home / "installers"
        installers.mkdir()
        calls = self.home / "calls"
        for script in (
            "install_apps_apt.sh",
            "install_docker_engine.sh",
            "install_apps_snap.sh",
            "install_apps_yay.sh",
            "install_apps_flatpak.sh",
            "setup_docker.sh",
        ):
            path = installers / script
            path.write_text(f'#!/bin/bash\necho "{script}" >> "{calls}"\n')
            path.chmod(0o755)
        self.env["BASE_FOLDER"] = str(installers)

        # When
        for distro, expected in (
            ("ubuntu", ["install_apps_apt.sh", "install_docker_engine.sh", "install_apps_snap.sh"]),
            ("arch", ["install_apps_yay.sh", "install_apps_flatpak.sh", "setup_docker.sh"]),
            ("endeavouros", ["install_apps_yay.sh", "install_apps_flatpak.sh", "setup_docker.sh"]),
        ):
            with self.subTest(distro=distro):
                distribution.write_text(distro + "\n")
                check = self.run_script("install_apps.sh", "--check-platform")
                result = self.run_script("install_apps.sh")

                # Then
                self.assertEqual(check.returncode, 0, check.stderr)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls.read_text().splitlines(), expected)
                calls.unlink()

    def test_unsupported_platforms_fail_without_installing(self):
        # Given
        self.stub("uname", "echo Linux")
        self.stub("sed", "echo fedora")
        self.env["BASE_FOLDER"] = str(self.home / "missing-installers")

        # When
        fedora = self.run_script("install_apps.sh")
        self.stub("uname", "echo Darwin")
        darwin = self.run_script("install_apps.sh")

        # Then
        self.assertNotEqual(fedora.returncode, 0)
        self.assertIn("Unsupported Linux distribution: fedora", fedora.stderr)
        self.assertNotEqual(darwin.returncode, 0)
        self.assertIn("Unsupported operating system: Darwin", darwin.stderr)

    def test_supported_installation_reports_errors_and_continues(self):
        # Given
        self.stub("uname", "echo Linux")
        self.stub("sed", "echo ubuntu")
        installers = self.home / "installers"
        installers.mkdir()
        calls = self.home / "calls"
        for script, exit_code in (
            ("install_apps_apt.sh", 1),
            ("install_docker_engine.sh", 0),
            ("install_apps_snap.sh", 0),
        ):
            path = installers / script
            path.write_text(f'#!/bin/bash\necho "{script}" >> "{calls}"\nexit {exit_code}\n')
            path.chmod(0o755)
        self.env["BASE_FOLDER"] = str(installers)

        # When
        result = self.run_script("install_apps.sh")

        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(
            calls.read_text().splitlines(),
            ["install_apps_apt.sh", "install_docker_engine.sh", "install_apps_snap.sh"],
        )

    def test_main_setup_stops_before_download_on_unsupported_platform(self):
        # Given
        self.stub("uname", "echo Linux")
        self.stub("sed", "echo fedora")
        base = self.home / "mydata/projects/private/shell-tools/setup_linux_box"
        base.mkdir(parents=True)
        (base / "install_apps.sh").symlink_to(ROOT / "install_apps.sh")
        marker = self.home / "download-ran"
        download = base / "download_files.sh"
        download.write_text(f'#!/bin/bash\ntouch "{marker}"\n')
        download.chmod(0o755)

        # When
        result = self.run_script("setup_linux_box.sh")

        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsupported Linux distribution: fedora", result.stderr)
        self.assertFalse(marker.exists())

    def test_symlink_reruns_preserve_links_and_colliding_backups(self):
        # Given
        self.stub("date", "echo 2026-01-01_00-00-00")
        source = self.home / "mydata/dotfiles-private/.gitconfig"
        source.parent.mkdir(parents=True)
        source.write_text("managed\n")
        destination = self.home / ".gitconfig"
        destination.write_text("first original\n")

        # When
        first = self.run_script("setup_symlinks.sh")
        second = self.run_script("setup_symlinks.sh")
        backups_after_second = sorted(self.home.glob(".gitconfig.setup_symlinks_backup_*"))
        destination.unlink()
        destination.write_text("second original\n")
        third = self.run_script("setup_symlinks.sh")

        # Then
        for result in (first, second, third):
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(backups_after_second), 1)
        backups = sorted(self.home.glob(".gitconfig.setup_symlinks_backup_*"))
        self.assertEqual([path.read_text() for path in backups], ["first original\n", "second original\n"])
        self.assertEqual(destination.readlink(), source)

    def test_terraform_reports_failures_and_accepts_existing_autocomplete(self):
        # Given
        self.stub("terraform", 'echo "installation failed" >&2; exit 7')

        # When
        failure = self.run_script("setup_terraform_cli.sh")
        self.stub("terraform", 'echo "Autocomplete already installed"; exit 1')
        already_installed = self.run_script("setup_terraform_cli.sh")
        missing_env = self.env.copy()
        missing_env["PATH"] = str(self.home / "empty-path")
        missing = self.run_script("setup_terraform_cli.sh", env=missing_env)

        # Then
        self.assertEqual(failure.returncode, 7)
        self.assertIn("installation failed", failure.stderr)
        self.assertEqual(already_installed.returncode, 0)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("terraform not found", missing.stderr)

    def test_truststore_uses_keytool_from_selected_relative_java_home(self):
        # Given
        java_home = self.home / "selected jdk"
        security = java_home / "lib/security"
        security.mkdir(parents=True)
        (security / "cacerts").write_text("stock\n")
        keytool = java_home / "bin/keytool"
        keytool.parent.mkdir()
        keytool.write_text('#!/bin/bash\nprintf "%s\\n" "$1" >> "$KEYTOOL_LOG"\n')
        keytool.chmod(0o755)
        self.stub("keytool", 'echo "wrong keytool" >&2; exit 1')
        certs = self.home / "mydata/auth_certificates_keys/rewedigital/java/cacerts"
        certs.mkdir(parents=True)
        (certs / "cacerts_rewedigital.cer").write_text("bundle\n")
        log = self.home / "keytool.log"
        self.env["KEYTOOL_LOG"] = str(log)
        self.env["JAVA_HOME"] = str(self.home / "different-jdk")

        # When
        result = subprocess.run(
            [str(ROOT / "setup_java_truststore_rewe.sh"), "selected jdk"],
            cwd=self.home,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )

        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = log.read_text().splitlines()
        self.assertEqual(calls[0], "-importkeystore")
        self.assertEqual(calls[1:], ["-delete", "-import"] * 10)
        self.assertEqual((security / "backups/cacerts.pristine").read_text(), "stock\n")

    def test_truststore_rejects_missing_selected_keytool_before_modifying_files(self):
        # Given
        java_home = self.home / "jdk"
        security = java_home / "lib/security"
        security.mkdir(parents=True)
        (security / "cacerts").write_text("stock\n")
        self.stub("keytool", "exit 0")
        self.env["JAVA_HOME"] = str(java_home)

        # When
        result = self.run_script("setup_java_truststore_rewe.sh")

        # Then
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("executable keytool not found", result.stderr)
        self.assertEqual((security / "cacerts").read_text(), "stock\n")
        self.assertFalse((security / "backups").exists())


if __name__ == "__main__":
    unittest.main()
