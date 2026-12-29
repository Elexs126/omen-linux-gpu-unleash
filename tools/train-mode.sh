# SPDX-License-Identifier: GPL-3.0-or-later
# Headless pure-compute GPU mode (TTY3) and GUI desktop restore helpers.
# Source from ~/.bashrc or /etc/profile.d/omen-train-mode.sh.
# All output is pure ASCII English for clean Linux virtual console (TTY) rendering.

# Self-heal GNOME text-scaling-factor / scale if a previous temp-scale session was SIGKILLed
if [ -d "$HOME/.cache/ov/isaac-sim-fast.scale.d" ] && { [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; }; then
  (
    flock -n 9 || exit 0
    [ -d "$HOME/.cache/ov/isaac-sim-fast.scale.d" ] || exit 0
    _omen_scale_alive=0
    for _f in "$HOME/.cache/ov/isaac-sim-fast.scale.d"/pid.*; do
      [ -e "$_f" ] || continue
      _pid="${_f##*.}"
      if kill -0 "$_pid" 2>/dev/null \
         && awk -v RS='\0' '
           NR==1 { a1=$0; if (a1 ~ /(^|\/)isaac-sim-fast$/) ok=1 }
           NR==2 && a1 ~ /(^|\/)(bash|sh|env)$/ && $0 ~ /(^|\/)isaac-sim-fast$/ { ok=1 }
           NR==3 && a1 ~ /(^|\/)env$/ && $0 ~ /(^|\/)isaac-sim-fast$/ { ok=1 }
           END { exit !ok }
         ' "/proc/$_pid/cmdline" 2>/dev/null; then
        _omen_scale_alive=1
        break
      fi
      rm -f "$_f"
    done
    if [ "$_omen_scale_alive" -eq 0 ]; then
      _orig_scale="$(cat "$HOME/.cache/ov/isaac-sim-fast.scale.d/orig_scale" 2>/dev/null || true)"
      _orig_text="$(cat "$HOME/.cache/ov/isaac-sim-fast.scale.d/orig_text_scale" 2>/dev/null || echo 1.0)"
      if [ -n "$_orig_scale" ] && command -v gnome-temp-scale >/dev/null 2>&1; then
        if ! gnome-temp-scale set "$_orig_scale" --text-scale "${_orig_text:-1.0}" >/dev/null 2>&1; then
          command -v gsettings >/dev/null 2>&1 \
            && gsettings set org.gnome.desktop.interface text-scaling-factor "${_orig_text:-1.0}" >/dev/null 2>&1 || true
        fi
      elif command -v gsettings >/dev/null 2>&1; then
        gsettings set org.gnome.desktop.interface text-scaling-factor "${_orig_text:-1.0}" >/dev/null 2>&1 || true
      fi
      rm -rf "$HOME/.cache/ov/isaac-sim-fast.scale.d"
    fi
  ) 9>"$HOME/.cache/ov/isaac-sim-fast.scale.lock" 2>/dev/null || true
fi

_omen_detect_omp_threads() {
  if [ -n "${OMEN_OMP_THREADS:-}" ]; then
    printf '%s\n' "$OMEN_OMP_THREADS"
  elif command -v pcore-run >/dev/null 2>&1; then
    pcore-run --print-threads 2>/dev/null || nproc 2>/dev/null || echo 8
  else
    nproc 2>/dev/null || echo 8
  fi
}

train-mode() {
  if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ] \
     || [ "${XDG_SESSION_TYPE:-}" = "x11" ] || [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    echo "[BLOCKED] You are inside a graphical desktop session."
    echo "Save your work first, press Ctrl+Alt+F3 to log into TTY3, then run: train-mode"
    return 1
  fi

  if ! command -v nvidia-smi >/dev/null 2>&1 || ! nvidia-smi >/dev/null 2>&1; then
    echo "[ERROR] NVIDIA GPU not detected (likely in pure-iGPU eco mode)."
    echo "Run 'sudo gpu-mode work' and reboot before using train-mode."
    return 1
  fi

  local gpu_name cur_tty cur_vt=""
  gpu_name="$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -n 1 | xargs)"
  cur_tty="$(tty 2>/dev/null || true)"
  if [[ "$cur_tty" =~ ^/dev/tty([0-9]+)$ ]]; then
    cur_vt="${BASH_REMATCH[1]}"
  fi

  local pm_mode pci_bus pci_dev pwr_ctrl
  pm_mode="$(nvidia-smi --query-gpu=persistence_mode --format=csv,noheader 2>/dev/null | head -n 1 | xargs)"
  pci_bus="$(nvidia-smi --query-gpu=pci.bus_id --format=csv,noheader 2>/dev/null | head -n 1 | xargs | tr '[:upper:]' '[:lower:]')"
  pci_bus="${pci_bus#0000}"
  pci_dev="/sys/bus/pci/devices/${pci_bus:-0000:01:00.0}"
  pwr_ctrl="$(cat "${pci_dev}/power/control" 2>/dev/null || echo unknown)"

  if [ "$pm_mode" != "Enabled" ]; then
    echo "[WARN] GPU Persistence Mode is '${pm_mode:-Unknown}' (expected Enabled); starting nvidia-persistenced to prevent RTD3 D3cold re-lock..."
    sudo systemctl start nvidia-persistenced || true
  fi
  if [ "$pwr_ctrl" != "on" ] && [ -e "${pci_dev}/power/control" ]; then
    echo "[INFO] PCI power/control (${pci_dev}) is '${pwr_ctrl}'; forcing 'on' to prevent RTD3 D3cold re-lock..."
    if echo on | sudo tee "${pci_dev}/power/control" >/dev/null 2>&1; then
      printf '%s %s\n' "$pci_dev" "$pwr_ctrl" > "${XDG_RUNTIME_DIR:-/tmp}/omen-train-mode.pwr" 2>/dev/null || true
    fi
  fi

  echo "[INFO] Stopping graphical desktop (display-manager)..."
  if ! sudo systemctl stop display-manager; then
    echo "[ERROR] Failed to stop display-manager (sudo denied or service error)." >&2
    return 1
  fi

  # Immediately switch back to current VT (e.g. tty3) if stop bounced focus to blank tty1
  if [ -n "$cur_vt" ]; then
    sudo chvt "$cur_vt" 2>/dev/null || true
  fi

  # Poll until Xorg, gnome-shell, and GPU desktop apps exit (max 8s)
  local i=0 procs=""
  while [ "$i" -lt 16 ]; do
    procs="$({
      nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null || true
      nvidia-smi --query-graphics-apps=pid --format=csv,noheader 2>/dev/null || true
    } | tr -d '[:space:]')"
    if ! pgrep -x Xorg >/dev/null 2>&1 && ! pgrep -x gnome-shell >/dev/null 2>&1 && [ -z "$procs" ]; then
      break
    fi
    sleep 0.5
    i=$((i + 1))
  done

  # Re-assert current VT after Xorg teardown in case logind/kernel jumped to tty1
  if [ -n "$cur_vt" ]; then
    sudo chvt "$cur_vt" 2>/dev/null || true
  fi

  local threads
  threads="$(_omen_detect_omp_threads)"

  # Export tuned CUDA / Warp / Triton / TorchInductor / OpenMP env vars for this TTY shell
  export CUDA_MODULE_LOADING=LAZY
  export CUDA_CACHE_DISABLE=0
  export CUDA_CACHE_MAXSIZE=4294967296
  export WARP_CACHE_PATH="$HOME/.cache/warp"
  export TORCHINDUCTOR_CACHE_DIR="$HOME/.cache/torchinductor"
  export TORCHINDUCTOR_FX_GRAPH_CACHE=1
  export TRITON_CACHE_DIR="$HOME/.cache/triton"
  export OMP_NUM_THREADS="$threads"
  export MKL_NUM_THREADS="$threads"
  export OPENBLAS_NUM_THREADS="$threads"
  export ISAACLAB_DISABLE_LIVE_PLOTS=1

  echo "=== Desktop stopped. ${gpu_name:-NVIDIA GPU} is now in pure-compute mode ==="
  nvidia-smi
  echo ""
  echo "Notes:"
  echo "  1. Desktop GUI apps (including GUI proxy clients) stopped with display-manager."
  echo "  2. CUDA/Warp/Triton/TorchInductor caches and OMP_NUM_THREADS=${threads} are exported."
  echo "     Tip: run workloads with 'pcore-run <cmd>' (or 'isaac-lab-fast --offline ...')."
  echo "  3. To restart the graphical login screen (closed windows are not restored), run: desktop-mode"
}

desktop-mode() {
  local pwr_file="${XDG_RUNTIME_DIR:-/tmp}/omen-train-mode.pwr"
  if [ -f "$pwr_file" ]; then
    local saved_dev saved_ctrl
    read -r saved_dev saved_ctrl < "$pwr_file" || true
    if [ -n "${saved_dev:-}" ] && [ -n "${saved_ctrl:-}" ] && [ -e "${saved_dev}/power/control" ]; then
      echo "$saved_ctrl" | sudo tee "${saved_dev}/power/control" >/dev/null 2>&1 || true
    fi
    rm -f "$pwr_file"
  fi
  echo "[INFO] Starting graphical desktop (display-manager)..."
  sudo systemctl start display-manager
  sleep 2
  echo "[DONE] Graphical desktop started. If login screen does not appear automatically, press Ctrl+Alt+F1 (or Ctrl+Alt+F2)."
}
