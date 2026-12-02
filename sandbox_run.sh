#!/bin/bash
export LD_LIBRARY_PATH=$HOME/rootfs/usr/lib/x86_64-linux-gnu/pulseaudio:$HOME/rootfs/usr/lib/x86_64-linux-gnu:$HOME/rootfs/usr/lib
export FONTCONFIG_FILE=$HOME/rootfs/etc/fonts/fonts.conf
cd "$(dirname "$0")"
python3 "$@"
