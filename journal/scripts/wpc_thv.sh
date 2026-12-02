#!/usr/bin/env bash
# wpc_thv.sh — lifecycle of the ToolHive proxy (thv) for wpc_run.sh. Sourced, not executed.
#
# Pilot 1 (2026-11-27): the T-req/K-shared run ended FAILED_CREDCHECK. Its thv had started and was
# ready, then received a signal two seconds later and removed its workload: every run used the same
# workload name, and the stop/removal of the PREVIOUS run's workload, issued by that shared name,
# reached the new one. Rules since then:
#   * nothing is taken from the environment: sourcing this file resets its state, so an exported
#     THV_PID or THV_NAME of the operator's shell can never be killed or stopped by this script;
#   * every invocation has its own prefix (UTC time + random suffix) and every run its own workload
#     name under it (thv_new_name RUN_TAG); `thv stop` / `thv rm` are issued only for a name that
#     carries this invocation's prefix;
#   * a process is "ours" only if pid AND start time (/proc/<pid>/stat) are those recorded at launch:
#     a reused pid is never signalled and never counts as alive;
#   * the previous thv must have exited (bounded wait) before anything by its name is cleaned up and
#     before the next one starts; the proxy port must be free before a start;
#   * the caller records the launch (thv_launched), checks thv_alive after readiness, hands pid and
#     start time to the runner (checked after the credential check and after every record), and checks
#     again after the runner.
THV_PID=""; THV_NAME=""; THV_START=""; THV_SEQ=0
THV_EXIT_WAIT_S=20
THV_PREFIX="oj-c-stuga-$(date -u +%Y%m%dt%H%M%Sz)-$(od -An -N3 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')"

pid_start() {      # PID -> start time (field 22 of /proc/PID/stat); empty if gone or a zombie
  local s; s="$(cat "/proc/$1/stat" 2>/dev/null)" || return 0
  [ -n "${s}" ] || return 0
  s="${s##*) }"                                  # drop "pid (comm) "; comm may hold spaces
  # shellcheck disable=SC2086
  set -- ${s}
  [ "$1" = "Z" ] || printf '%s' "${20}"
}
pid_running() { [ -n "$(pid_start "$1")" ]; }    # PID -> 0 while the process exists and is not a zombie
port_in_use() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }
wait_port_free() {  # PORT SECONDS -> 0 when nothing accepts on 127.0.0.1:PORT
  local i; for i in $(seq 1 $(( $2 * 2 ))); do port_in_use "$1" || return 0; sleep 0.5; done; ! port_in_use "$1"
}
thv_new_name() {    # RUN_TAG -> a workload name under this invocation's prefix, used by one run only
  THV_SEQ=$(( THV_SEQ + 1 ))
  local tag; tag="$(printf '%s' "$1" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9' '-' | sed 's/--*/-/g; s/^-//; s/-$//')"
  THV_NAME="${THV_PREFIX}-${tag}-${THV_SEQ}"
}
thv_launched() {    # PID -> remember the process just started (pid + start time)
  THV_PID="$1"; THV_START=""
  local i; for i in 1 2 3 4 5 6 7 8 9 10; do THV_START="$(pid_start "${THV_PID}")"; [ -n "${THV_START}" ] && break; sleep 0.1; done
}
thv_alive() {       # 0 only while the SAME process that was launched is running
  [ -n "${THV_PID}" ] && [ -n "${THV_START}" ] && [ "$(pid_start "${THV_PID}")" = "${THV_START}" ]
}
thv_wait_exit() {   # SECONDS -> 0 when our process is gone (or the pid now belongs to another process)
  local i; for i in $(seq 1 $(( $1 * 5 ))); do thv_alive || return 0; sleep 0.2; done; ! thv_alive
}
thv_stop() {        # stop OUR proxy: by pid first, wait for the exit, only then clean up by its own name
  local rc=0
  if [ -n "${THV_PID}" ]; then
    if [ -z "${THV_START}" ]; then
      # launched, but its start time could not be read: it cannot be told from another process, so it is
      # neither signalled nor waited for. Reported; the caller records the run as failed.
      pid_running "${THV_PID}" && rc=1
    elif thv_alive; then                         # never signal a pid that is not the process we started
      kill "${THV_PID}" >/dev/null 2>&1 || true
      if ! thv_wait_exit "${THV_EXIT_WAIT_S}"; then
        thv_alive && kill -KILL "${THV_PID}" >/dev/null 2>&1 || true
        thv_wait_exit 5 || rc=1
      fi
      # reap only a child that was ours and whose exit was SEEN: `wait` then returns at once
      [ "${rc}" = 0 ] && { wait "${THV_PID}" 2>/dev/null || true; }
    fi
  fi
  if [ "${rc}" = 0 ] && [ -n "${THV_NAME}" ] && [ "${THV_NAME#"${THV_PREFIX}"-}" != "${THV_NAME}" ]; then
    thv stop "${THV_NAME}" >/dev/null 2>&1 || true
    thv rm "${THV_NAME}" >/dev/null 2>&1 || true
  fi
  [ "${rc}" = 0 ] && { THV_PID=""; THV_NAME=""; THV_START=""; }
  return "${rc}"
}

# The agentgateway trace reader (curl) is owned the same way: pid + start time, bounded stop.
TRACE_PID=""; TRACE_START=""
trace_launched() { TRACE_PID="$1"; TRACE_START=""; local i; for i in 1 2 3 4 5 6 7 8 9 10; do TRACE_START="$(pid_start "${TRACE_PID}")"; [ -n "${TRACE_START}" ] && break; sleep 0.1; done; }
trace_alive() { [ -n "${TRACE_PID}" ] && [ -n "${TRACE_START}" ] && [ "$(pid_start "${TRACE_PID}")" = "${TRACE_START}" ]; }
trace_stop() {
  if trace_alive; then
    kill "${TRACE_PID}" >/dev/null 2>&1 || true
    local i; for i in $(seq 1 25); do trace_alive || break; sleep 0.2; done
    trace_alive && kill -KILL "${TRACE_PID}" >/dev/null 2>&1 || true
  fi
  TRACE_PID=""; TRACE_START=""
}
