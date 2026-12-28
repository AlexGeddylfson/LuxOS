public class UserView : AbstractInstallerView {
    public signal void next_step ();

    private ErrorRevealer confirm_entry_revealer;
    private ErrorRevealer pw_error_revealer;
    private Gtk.Button next_button;
    private Username username;
    private ValidatedEntry confirm_entry;
    private ValidatedEntry pw_entry;
    private Gtk.LevelBar pw_levelbar;
    private Gtk.CheckButton ssh;
    private Gtk.CheckButton autologin;
    private Gtk.CheckButton keyring_open;
    private Gtk.CheckButton child_pc;

    /** For distinst: it installs SSH, and luxos-firewall lets this network reach it. */
    private const string SSH_WANTED = "/run/luxos/ssh-wanted";
    /** For distinst: it runs luxos-autologin for this account. */
    private const string AUTOLOGIN_WANTED = "/run/luxos/autologin-wanted";
    /** For distinst: it runs luxos-autologin keyring-open for this account. */
    private const string KEYRING_OPEN_WANTED = "/run/luxos/keyring-open-wanted";
    /** For distinst: it installs parental controls (luxos-parental) from the ISO's pool. */
    private const string PARENTAL_WANTED = "/run/luxos/parental-wanted";

    public Gtk.Stack stack;
    public Gtk.Container password_section;
    public Gtk.Container user_section;

    public UserView() {
        Object(cancellable: true);
    }

    construct {
        cancel_button.label = _("Back");
        var user_icon = new IconChooser("/usr/share/pixmaps/faces/pop-robot.png") {
            halign = Gtk.Align.CENTER,
            hexpand = true
        };

        var artwork = new Gtk.Grid () { vexpand = true };
        artwork.get_style_context ().add_class ("create-account");
        artwork.get_style_context ().add_class ("artwork");

        var title_label = new Gtk.Label (_("Create User Account")) { valign = Gtk.Align.START };
        title_label.get_style_context ().add_class ("h2");

        username = new Username () {
            orientation = Gtk.Orientation.VERTICAL,
            valign = Gtk.Align.CENTER
        };

        var pw_label = new Granite.HeaderLabel (_("Choose Account Password"));

        pw_entry = new ValidatedEntry () { visibility = false };

        pw_levelbar = new Gtk.LevelBar.for_interval (0.0, 100.0);
        pw_levelbar.set_mode (Gtk.LevelBarMode.CONTINUOUS);
        pw_levelbar.add_offset_value ("low", 50.0);
        pw_levelbar.add_offset_value ("high", 75.0);
        pw_levelbar.add_offset_value ("middle", 75.0);

        pw_error_revealer = new ErrorRevealer (".");
        pw_error_revealer.label_widget.get_style_context ().add_class (Gtk.STYLE_CLASS_WARNING);

        var confirm_label = new Granite.HeaderLabel (_("Confirm Password"));

        confirm_entry = new ValidatedEntry () {
            sensitive = false,
            visibility = false
        };

        confirm_entry_revealer = new ErrorRevealer (".");
        confirm_entry_revealer.label_widget.get_style_context ().add_class (Gtk.STYLE_CLASS_ERROR);

        password_section = new Gtk.Box(Gtk.Orientation.VERTICAL, 3) { valign = Gtk.Align.CENTER };
        password_section.add (pw_label);
        password_section.add (pw_entry);
        password_section.add (pw_levelbar);
        password_section.add (pw_error_revealer);
        password_section.add (confirm_label);
        password_section.add (confirm_entry);
        password_section.add (confirm_entry_revealer);

        // For those who log in to their computers from others.
        ssh = new Gtk.CheckButton () { margin_top = 12 };
        var ssh_text = new Gtk.Label (null) { max_width_chars = 44, wrap = true, xalign = 0 };
        ssh_text.set_markup (_("<b>Log in from other computers with SSH</b>\n<small>With this account and password, from computers on this network only. You can turn it off later: sudo systemctl disable --now ssh</small>"));
        ssh.add (ssh_text);
        password_section.add (ssh);

        // For a computer that runs the AI model for others, or is restarted from far away.
        autologin = new Gtk.CheckButton () { margin_top = 6 };
        var autologin_text = new Gtk.Label (null) { max_width_chars = 44, wrap = true, xalign = 0 };
        autologin_text.set_markup (_("<b>Log in by itself when it starts</b>\n<small>So that after a restart, even one from another computer, everything is running again without anyone here. Anyone at this computer can use it. You can turn it off later: luxos-autologin off</small>"));
        autologin.add (autologin_text);
        password_section.add (autologin);

        // Logged in by itself, nobody types the password that unlocks saved passwords (the keyring).
        keyring_open = new Gtk.CheckButton () { margin_start = 24, sensitive = false };
        var keyring_text = new Gtk.Label (null) { max_width_chars = 40, wrap = true, xalign = 0 };
        keyring_text.set_markup (_("<b>Open saved passwords without asking</b>\n<small>Without this, the first program after each start that needs a saved password (Wi-Fi, an app's login) asks for yours. With it, nothing asks, but saved passwords are kept unencrypted: anyone who can read this drive can read them.</small>"));
        keyring_open.add (keyring_text);
        password_section.add (keyring_open);
        autologin.toggled.connect (() => {
            keyring_open.sensitive = autologin.active;
            if (!autologin.active) {
                keyring_open.active = false;
            }
        });

        // A child's PC: parental controls, set up at the parent's first login. This account stays the
        // administrator, so it mustn't log in by itself: a child turning the PC on would be in it.
        child_pc = new Gtk.CheckButton () { margin_top = 6 };
        var child_text = new Gtk.Label (null) { max_width_chars = 44, wrap = true, xalign = 0 };
        child_text.set_markup (_("<b>This PC is also for a child</b>\n<small>Parental controls: after LuxOS starts, the Parental controls app helps you add their account and choose their screen time, apps, websites and AI. This account stays yours, the administrator, and asks for its password at each start.</small>"));
        child_pc.add (child_text);
        password_section.add (child_pc);
        child_pc.toggled.connect (() => {
            if (child_pc.active) {
                autologin.active = false;
            }
            autologin.sensitive = !child_pc.active;
        });

        user_section = new Gtk.Box(Gtk.Orientation.VERTICAL, 3) { valign = Gtk.Align.CENTER };
        user_section.add (user_icon);
        user_section.add (username);

        stack = new Gtk.Stack();
        stack.add(user_section);
        stack.add(password_section);

        content_area.attach (artwork, 0, 0, 1, 1);
        content_area.attach (title_label, 0, 1, 1, 1);
        content_area.attach (stack, 1, 0, 1, 2);

        next_button = new Gtk.Button.with_label (_("Next")) {
            can_default = true,
            sensitive = true
        };

        next_button.get_style_context ().add_class (Gtk.STYLE_CLASS_SUGGESTED_ACTION);

        action_area.add (next_button);

        next_button.clicked.connect (() => {
            if (stack.visible_child == user_section) {
                stack.visible_child = password_section;
                update_next_button();
                pw_entry.grab_focus();
                this.cancel_button.show();
                return;
            }
            var config = Configuration.get_default ();
            config.username = username.get_user_name ();
            config.realname = username.get_real_name ();
            config.password = pw_entry.get_text ();
            config.profile_icon = user_icon.icon_path;
            save_ssh ();
            save_choice (AUTOLOGIN_WANTED, autologin.active);
            save_choice (KEYRING_OPEN_WANTED, autologin.active && keyring_open.active);
            save_choice (PARENTAL_WANTED, child_pc.active);
            next_step ();
        });

        username.activate.connect (() => {
            if (username.is_ready ()) {
                next_button.clicked ();
            }
        });
        username.changed.connect (() => {
            update_next_button ();
        });

        pw_entry.changed.connect (() => {
            pw_entry.is_valid = check_password ();
            confirm_entry.is_valid = confirm_password ();
            update_next_button ();
        });

        confirm_entry.changed.connect (() => {
            confirm_entry.is_valid = confirm_password ();
            update_next_button ();
        });

        cancel.connect(() => {
            if (this.stack.visible_child != this.user_section) {
                this.stack.visible_child = this.user_section;
                this.update_next_button();
                this.reset_password();
                this.cancel_button.hide();
            }
        });

        show_all ();
    }

    private void save_ssh () {
        // A mistake here isn't worth an installation: SSH can be installed later.
        try {
            if (ssh.active) {
                DirUtils.create_with_parents ("/run/luxos", 0755);
                FileUtils.set_contents (SSH_WANTED, "yes\n");
            } else if (FileUtils.test (SSH_WANTED, FileTest.EXISTS)) {
                FileUtils.remove (SSH_WANTED);
            }
        } catch (Error e) {
            warning ("could not save the SSH choice: %s", e.message);
        }
    }

    private void save_choice (string file, bool on) {
        try {
            if (on) {
                DirUtils.create_with_parents ("/run/luxos", 0755);
                FileUtils.set_contents (file, "yes\n");
            } else if (FileUtils.test (file, FileTest.EXISTS)) {
                FileUtils.remove (file);
            }
        } catch (Error e) {
            warning ("could not save the choice in %s: %s", file, e.message);
        }
    }

    private bool check_password () {
        if (pw_entry.text == "") {
            confirm_entry.text = "";
            confirm_entry.sensitive = false;

            pw_levelbar.value = 0;

            pw_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, null);
            pw_error_revealer.reveal_child = false;
        } else {
            confirm_entry.sensitive = true;

            var pwquality = new PasswordQuality.Settings ();
            void* error;
            var quality = pwquality.check (pw_entry.text, null, null, out error);

            if (quality >= 0) {
                pw_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, "process-completed-symbolic");
                pw_error_revealer.reveal_child = false;

                pw_levelbar.value = quality;
            } else {
                pw_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, "dialog-warning-symbolic");

                pw_error_revealer.reveal_child = true;
                pw_error_revealer.label = ((PasswordQuality.Error) quality).to_string (error);

                pw_levelbar.value = 0;
            }
            return true;
        }

        return false;
    }

    private bool confirm_password () {
        if (confirm_entry.text != "") {
            if (pw_entry.text != confirm_entry.text) {
                confirm_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, "dialog-error-symbolic");
                confirm_entry_revealer.label = _("Passwords do not match");
                confirm_entry_revealer.reveal_child = true;
            } else {
                confirm_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, "process-completed-symbolic");
                confirm_entry_revealer.reveal_child = false;
                return true;
            }
        } else {
            confirm_entry.set_icon_from_icon_name (Gtk.EntryIconPosition.SECONDARY, null);
            confirm_entry_revealer.reveal_child = false;
        }

        return false;
    }

    public void update_next_button() {
        bool enable;

        if (stack.visible_child == password_section) {
            enable = pw_entry.is_valid
                && confirm_entry.is_valid;
        } else {
            enable = username.is_ready();
        }

        if (enable) {
            next_button.sensitive = true;
            next_button.has_default = true;
        } else {
            next_button.sensitive = false;
        }
    }

    public void reset_password() {
        pw_entry.text = "";
        confirm_entry.text = "";
    }

    public new void grab_focus() {
        update_next_button ();
        username.grab_focus();
    }
}


