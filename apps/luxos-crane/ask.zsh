# For "ask why" in zsh. Add this to ~/.zshrc: source /usr/share/luxos-crane/ask.zsh
# It remembers the last command and its exit status, in this shell only.
__luxos_ask_preexec() { __luxos_ask_running=$1 }
__luxos_ask_precmd() {
    local code=$?
    if [[ -n $__luxos_ask_running ]]; then
        __luxos_ask_command=$__luxos_ask_running __luxos_ask_code=$code __luxos_ask_running=
    fi
}
ask() { LUXOS_LAST_COMMAND=$__luxos_ask_command LUXOS_LAST_CODE=$__luxos_ask_code command ask "$@" }
autoload -Uz add-zsh-hook
add-zsh-hook preexec __luxos_ask_preexec
precmd_functions=(__luxos_ask_precmd ${precmd_functions:#__luxos_ask_precmd})
