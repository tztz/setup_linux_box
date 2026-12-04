#!/bin/bash

if ! command -v terraform &> /dev/null; then
    echo "terraform not found on PATH. Install it (e.g. via devbox global) and run this script again." >&2
    exit 1
fi

# Enable tab completion (idempotent: skip if it was already installed)
output=$(terraform -install-autocomplete 2>&1)
exit_code=$?
if echo "$output" | grep -qi "already installed"; then
    echo "Terraform autocomplete already installed. Skipping."
elif [[ $exit_code -ne 0 ]]; then
    echo "ERROR: terraform -install-autocomplete failed: $output" >&2
    exit "$exit_code"
else
    echo "Terraform autocomplete installed."
fi
