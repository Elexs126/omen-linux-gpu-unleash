# SPDX-License-Identifier: GPL-3.0-or-later
# Load train-mode / desktop-mode helpers in interactive bash login shells (including TTY3).
if [ -n "${BASH_VERSION:-}" ]; then
    case "$-" in
        *i*)
            if [ -f /usr/local/share/omen-linux-gpu-unleash/train-mode.sh ]; then
                . /usr/local/share/omen-linux-gpu-unleash/train-mode.sh
            fi
            ;;
    esac
fi
