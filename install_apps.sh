#!/bin/bash

#
# This script installs applications.
#
# This is the main script for installing applications. It calls other scripts to
# install applications via different package managers (e.g. apt, snap, flatpak, yay).
#

if [[ "${BASE_FOLDER:-}" == '' ]]; then
    BASE_FOLDER=~/mydata/projects/private/shell-tools/setup_linux_box
fi

OPERATING_SYSTEM=$(uname -s) || exit 1
INSTALL_FAILED=0

if [[ "${OPERATING_SYSTEM}" != 'Linux' ]]; then
    echo "ERROR: Unsupported operating system: ${OPERATING_SYSTEM}" >&2
    exit 1
fi

LINUX_DISTRIBUTION=$(sed -nE 's/^ID="?([^"]+)"?$/\1/p' /etc/os-release) || exit 1

case "${LINUX_DISTRIBUTION}" in
    ubuntu|endeavouros|arch) ;;
    *)
        echo "ERROR: Unsupported Linux distribution: ${LINUX_DISTRIBUTION:-unknown}. Supported: Ubuntu, EndeavourOS, Arch Linux." >&2
        exit 1
        ;;
esac

if [[ "${1:-}" == '--check-platform' ]]; then
    exit 0
fi

case "${LINUX_DISTRIBUTION}" in
    endeavouros|arch)
        echo ">>>>  Installing via yay ..."
        "$BASE_FOLDER/install_apps_yay.sh" || INSTALL_FAILED=1

        echo ">>>>  Installing flatpak applications ..."
        "$BASE_FOLDER/install_apps_flatpak.sh" || INSTALL_FAILED=1

        echo ">>>>  Starting the Docker engine ..."
        "$BASE_FOLDER/setup_docker.sh" || INSTALL_FAILED=1
        ;;
    ubuntu)
        echo ">>>>  Installing via apt ..."
        "$BASE_FOLDER/install_apps_apt.sh" || INSTALL_FAILED=1

        #echo ">>>>  Installing deb files ..."
        #"$BASE_FOLDER/install_apps_deb.sh"

        echo ">>>>  Installing the Docker engine ..."
        "$BASE_FOLDER/install_docker_engine.sh" || INSTALL_FAILED=1

        echo ">>>>  Installing snap applications ..."
        "$BASE_FOLDER/install_apps_snap.sh" || INSTALL_FAILED=1
        ;;
esac

exit "$INSTALL_FAILED"
