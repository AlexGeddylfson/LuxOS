# For "ask why": remembers the last command and its exit status, in this shell only. Nothing is
# written down or sent until you run "ask why", which shows it first.
if [ -n "${BASH_VERSION-}" ] && [[ $- == *i* ]]; then
    __luxos_ask_remember() {
        __luxos_ask_code=$?
        __luxos_ask_command=$(HISTTIMEFORMAT= builtin history 1)
        __luxos_ask_command=${__luxos_ask_command#*[0-9][ \*] }
        return $__luxos_ask_code
    }
    ask() {
        LUXOS_LAST_COMMAND=$__luxos_ask_command LUXOS_LAST_CODE=$__luxos_ask_code command ask "$@"
    }
    case "${PROMPT_COMMAND-}" in
        *__luxos_ask_remember*) ;;
        *) PROMPT_COMMAND="__luxos_ask_remember${PROMPT_COMMAND:+; $PROMPT_COMMAND}" ;;
    esac
fi
