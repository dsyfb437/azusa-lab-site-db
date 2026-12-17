# Interactive ping only. Background health checks use non-interactive shells.
ping() {
    command ping "$@" || return $?
    if [[ " $* " == *" 10.52.7.20 "* ]]; then
        touch /tmp/lab-ping-ok
    fi
}
