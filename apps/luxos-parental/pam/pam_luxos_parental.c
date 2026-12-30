/*
 * pam_luxos_parental: a child's account that a parent has locked opens only with the parent's
 * password; and it can't log in another way meanwhile.
 *
 *   auth     a child's account locked by a parent: asks for the parent's password and checks it
 *            with luxos-parental-daemon, refusing anything else (the child's own password too);
 *            any other account: PAM_IGNORE, and the usual password is asked for
 *   account  refuses a locked child's account, to everything: a text console, SSH, and a lock
 *            screen that started asking before the parent locked it (it got the child's own
 *            password). The parent's password lifts the lock before this step, so it goes through.
 *
 * Whether an account is locked: /run/luxos-parental/locked/USER exists. The daemon makes it, and
 * keeps the parent's password, readable by root only; this module runs as the child at the lock
 * screen, so it asks the daemon over its socket. If the daemon can't be reached, a locked account
 * stays locked.
 */
#define PAM_SM_AUTH
#define PAM_SM_ACCOUNT
#include <security/pam_modules.h>
#include <security/pam_ext.h>
#include <security/pam_appl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <syslog.h>
#include <unistd.h>

#define LOCKED_DIR "/run/luxos-parental/locked/"
#define SOCKET_PATH "/run/luxos-parental/socket"

static int user_ok(const char *user) {
    /* A user name safe to put in a path: no slash, no dot first, not too long. */
    if (!user || !*user || user[0] == '.' || strlen(user) > 64) return 0;
    for (const char *c = user; *c; c++)
        if (*c == '/') return 0;
    return 1;
}

/* The lock file: why (parent, time or hours) on its first line, the parent's message on its second. */
static int locked(const char *user, char *reason, size_t size, char *message, size_t message_size) {
    char path[sizeof LOCKED_DIR + 65];
    if (!user_ok(user)) return 0;
    snprintf(path, sizeof path, LOCKED_DIR "%s", user);
    FILE *file = fopen(path, "r");
    if (!file) return 0;
    if (reason && size) {
        reason[0] = 0;
        if (fgets(reason, (int)size, file)) reason[strcspn(reason, "\n")] = 0;
    }
    if (message && message_size) {
        message[0] = 0;
        if (fgets(message, (int)message_size, file)) message[strcspn(message, "\n")] = 0;
    }
    fclose(file);
    return 1;
}

/* Whether the lock file's third line says a wrong parent's password was given in the last two
   minutes: the daemon writes "wrong SECONDS" there. */
static int wrong_lately(const char *user) {
    char path[sizeof LOCKED_DIR + 65], line[256];
    if (!user_ok(user)) return 0;
    snprintf(path, sizeof path, LOCKED_DIR "%s", user);
    FILE *file = fopen(path, "r");
    if (!file) return 0;
    long when = 0;
    for (int n = 0; n < 3 && fgets(line, sizeof line, file); n++)
        if (n == 2 && sscanf(line, "wrong %ld", &when) != 1) when = 0;
    fclose(file);
    long now = (long)time(NULL);
    return when > 0 && now >= when && now - when < 120;
}

/* JSON string escaping for the password and user name. Returns 0 if out doesn't fit. */
static int json_string(char *out, size_t size, const char *in) {
    size_t n = 0;
    if (size < 3) return 0;
    out[n++] = '"';
    for (const unsigned char *c = (const unsigned char *)in; *c; c++) {
        char piece[8];
        if (*c == '"' || *c == '\\') snprintf(piece, sizeof piece, "\\%c", *c);
        else if (*c < 0x20) snprintf(piece, sizeof piece, "\\u%04x", *c);
        else { piece[0] = (char)*c; piece[1] = 0; }
        size_t length = strlen(piece);
        if (n + length + 2 > size) return 0;
        memcpy(out + n, piece, length);
        n += length;
    }
    out[n++] = '"';
    out[n] = 0;
    return 1;
}

/* Asks the daemon whether this is the parent's password; on yes, it lifts the lock. */
static int parent_password(pam_handle_t *pamh, const char *user, const char *password) {
    char quoted_user[160], quoted_password[1100], request[1400], reply[512];
    const char *service = NULL;
    pam_get_item(pamh, PAM_SERVICE, (const void **)&service);
    if (!json_string(quoted_user, sizeof quoted_user, user) ||
        !json_string(quoted_password, sizeof quoted_password, password))
        return 0;
    snprintf(request, sizeof request, "{\"op\": \"check\", \"user\": %s, \"password\": %s, \"from\": \"%s\"}\n",
             quoted_user, quoted_password, service && strcmp(service, "cosmic-greeter") == 0 ? "screen" : "login");

    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return 0;
    struct timeval wait = {20, 0};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &wait, sizeof wait);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &wait, sizeof wait);
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    strncpy(address.sun_path, SOCKET_PATH, sizeof address.sun_path - 1);
    int ok = 0;
    if (connect(fd, (struct sockaddr *)&address, sizeof address) == 0 &&
        write(fd, request, strlen(request)) == (ssize_t)strlen(request)) {
        ssize_t got = 0, n;
        while (got < (ssize_t)sizeof reply - 1 && (n = read(fd, reply + got, sizeof reply - 1 - got)) > 0) {
            got += n;
            if (memchr(reply, '\n', got)) break;
        }
        reply[got > 0 ? got : 0] = 0;
        ok = strstr(reply, "\"ok\": true") != NULL;
    } else {
        pam_syslog(pamh, LOG_WARNING, "can't reach luxos-parental-daemon: %s is locked until it's back", user);
    }
    memset(request, 0, sizeof request);
    memset(quoted_password, 0, sizeof quoted_password);
    close(fd);
    return ok;
}

PAM_EXTERN int pam_sm_authenticate(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    (void)flags; (void)argc; (void)argv;
    const char *user = NULL;
    char reason[128], message[256];
    if (pam_get_user(pamh, &user, NULL) != PAM_SUCCESS ||
        !locked(user, reason, sizeof reason, message, sizeof message))
        return PAM_IGNORE;

    /* As an error message: COSMIC's lock screen shows those under the password, and not info ones.
       It shows only the last one, and starts over after each try, so a wrong password goes in front. */
    const char *wrong = wrong_lately(user) ? "That isn't the parent's password. " : "";
    if (strcmp(reason, "time") == 0)
        pam_error(pamh, "%sNo screen time left today. A parent can give more.", wrong);
    else if (strcmp(reason, "hours") == 0)
        pam_error(pamh, "%sNot allowed at this time. A parent can give more.", wrong);
    else if (message[0])
        pam_error(pamh, "%sLocked by a parent: %s", wrong, message);
    else
        pam_error(pamh, "%sLocked by a parent.", wrong);
    char *password = NULL;
    if (pam_prompt(pamh, PAM_PROMPT_ECHO_OFF, &password, "Parent's password: ") != PAM_SUCCESS || !password)
        return PAM_AUTH_ERR;
    int ok = parent_password(pamh, user, password);
    memset(password, 0, strlen(password));
    free(password);
    if (!ok) {
        pam_syslog(pamh, LOG_NOTICE, "not the parent's password, for %s", user);
        return PAM_AUTH_ERR;
    }
    return PAM_SUCCESS;
}

PAM_EXTERN int pam_sm_setcred(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    (void)pamh; (void)flags; (void)argc; (void)argv;
    return PAM_IGNORE;
}

PAM_EXTERN int pam_sm_acct_mgmt(pam_handle_t *pamh, int flags, int argc, const char **argv) {
    (void)flags; (void)argc; (void)argv;
    const char *user = NULL, *service = NULL;
    if (pam_get_user(pamh, &user, NULL) != PAM_SUCCESS || !locked(user, NULL, 0, NULL, 0))
        return PAM_IGNORE;
    pam_get_item(pamh, PAM_SERVICE, (const void **)&service);
    pam_error(pamh, "This account is locked by a parent.");
    pam_syslog(pamh, LOG_NOTICE, "%s is locked by a parent: refused to %s", user, service ? service : "?");
    return PAM_PERM_DENIED;
}
