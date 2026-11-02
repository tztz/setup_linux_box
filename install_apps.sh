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

OPERATING_SYSTEM=$(uname -s)
INSTALL_FAILED=0

if [[ "${OPERATING_SYSTEM}" == 'Linux' ]]; then
    LINUX_DISTRIBUTION=$(sed -nE 's/^NAME="(.*)"$/\1/p' /etc/os-release)

    # Install Linux apps ...

    if [[ "${LINUX_DISTRIBUTION}" == 'EndeavourOS' || "${LINUX_DISTRIBUTION}" == 'Arch Linux' ]]; then
        echo ">>>>  Installing via yay ..."
        "$BASE_FOLDER/install_apps_yay.sh" || INSTALL_FAILED=1

        echo ">>>>  Installing flatpak applications ..."
        "$BASE_FOLDER/install_apps_flatpak.sh" || INSTALL_FAILED=1

        echo ">>>>  Starting the Docker engine ..."
        "$BASE_FOLDER/setup_docker.sh" || INSTALL_FAILED=1
    else
        echo ">>>>  Installing via apt ..."
        "$BASE_FOLDER/install_apps_apt.sh" || INSTALL_FAILED=1

        #echo ">>>>  Installing deb files ..."
        #"$BASE_FOLDER/install_apps_deb.sh"

        echo ">>>>  Installing the Docker engine ..."
        "$BASE_FOLDER/install_docker_engine.sh" || INSTALL_FAILED=1

        echo ">>>>  Installing snap applications ..."
        "$BASE_FOLDER/install_apps_snap.sh" || INSTALL_FAILED=1
    fi
fi

if [[ "${OPERATING_SYSTEM}" == 'Darwin' ]]; then
    # Install macOS apps ...

    echo "TODO: Install macOS apps"
fi

exit "$INSTALL_FAILED"
