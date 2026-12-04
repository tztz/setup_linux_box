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


if __name__ == "__main__":
    unittest.main()
