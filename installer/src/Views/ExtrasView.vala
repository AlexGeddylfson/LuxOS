// -*- Mode: vala; indent-tabs-mode: nil; tab-width: 4 -*-
/*-
 * Copyright (c) 2026 LuxOS Team
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

/**
 * What isn't on the installation medium, but can be downloaded once LuxOS has started. The list is
 * luxos-extras's. distinst copies the choice to the new system, where luxos-extras finds it.
 */
public class ExtrasView : AbstractInstallerView {
    public const string LIST = "/usr/share/luxos/extras/extras.ini";
    private const string CHOICE = "/run/luxos/extras-wanted";
    private const string DRIVES = "/run/luxos/drives-wanted";

    public signal void next_step ();

    private GenericArray<Gtk.CheckButton> choices;
    private Gtk.CheckButton? brain = null;
    private Gtk.ComboBoxText models;
    private Gtk.Label total;
    private HashTable<string, int> sizes;

    /** The drives and partitions that the installation empties: nothing there can be used. */
    public string lost { get; construct; }

    private KeyFile? drives;
    private bool has_models = false;
    private Gtk.ComboBoxText? places = null;
    private GenericArray<Gtk.CheckButton> uses;
    private KeyFile? offered = null;

    public ExtrasView (string lost) {
        Object (
            lost: lost,
            cancellable: false,
            title: _("Extras"),
            artwork: "encrypt"
        );
    }

    construct {
        choices = new GenericArray<Gtk.CheckButton> ();
        sizes = new HashTable<string, int> (str_hash, str_equal);
        uses = new GenericArray<Gtk.CheckButton> ();

        var grid = new Gtk.Grid () {
            orientation = Gtk.Orientation.VERTICAL,
            row_spacing = 12,
            margin_end = 18
        };

        total = new Gtk.Label (null) {
            max_width_chars = 52,
            wrap = true,
            xalign = 0
        };

        try {
            // It looks at the graphics card, and leaves out the AI models that don't fit.
            string offer;
            int status;
            Process.spawn_sync (null, { "/usr/bin/luxos-extras", "offer" }, null, 0, null, out offer, null, out status);
            Process.check_exit_status (status);

            var list = new KeyFile ();
            list.load_from_data (offer, offer.length, KeyFileFlags.NONE);
            offered = list;
            add_drives (grid);

            grid.add (new Granite.HeaderLabel (_("Crane recommends these!")));
            foreach (unowned string id in list.get_groups ()) {
                if (list.has_key (id, "model")) {
                    sizes.insert (id, list.get_integer (id, "size"));
                    if (brain == null) {
                        add_brain (grid, _("chosen for: %s").printf (list.get_string (id, "recommended")));
                    }
                }
            }
            // None fits a small computer, but one may be on another drive.
            if (brain == null && has_models) {
                add_brain (grid, _("already on another drive"));
            }
            fill_models ();
            add_tier (grid, list, "recommended", true);

            grid.add (new Granite.HeaderLabel (_("If you want them")));
            add_tier (grid, list, "optional", false);
        } catch (Error e) {
            warning ("could not read the extras: %s", e.message);
        }

        // The scrollbar always shows: with GTK's, which appear only under the pointer, the list looked
        // like it ended at the model, though six recommended apps were ticked below it.
        var scroll = new Gtk.ScrolledWindow (null, null) {
            hscrollbar_policy = Gtk.PolicyType.NEVER,
            vscrollbar_policy = Gtk.PolicyType.ALWAYS,
            overlay_scrolling = false,
            vexpand = true
        };
        scroll.add (grid);

        var page = new Gtk.Grid () {
            orientation = Gtk.Orientation.VERTICAL,
            row_spacing = 12
        };
        page.add (scroll);
        page.add (total);
        content_area.attach (page, 1, 0, 1, 2);

        var next_button = new Gtk.Button.with_label (_("Install")) { can_default = true };
        next_button.get_style_context ().add_class (Gtk.STYLE_CLASS_SUGGESTED_ACTION);
        next_button.clicked.connect (() => {
            save ();
            next_step ();
        });

        action_area.add (next_button);
        update_total ();
        show_all ();
    }

    private static string amount (int size) {
        return size >= 1000 ? "%.1f GB".printf (size / 1000.0) : "%d MB".printf (size);
    }

    private static Gtk.Label text (string markup) {
        var label = new Gtk.Label (null) {
            max_width_chars = 44,
            wrap = true,
            xalign = 0
        };
        label.set_markup (markup);
        return label;
    }

    private void add_brain (Gtk.Grid grid, string why) {
        brain = new Gtk.CheckButton () { active = true };
        brain.add (text (_("<b>The AI model that suits this computer</b>\nCrane's brain, %s").printf (Markup.escape_text (why))));

        models = new Gtk.ComboBoxText () { margin_start = 24 };
        models.changed.connect (update_total);

        var without = new Gtk.Revealer ();
        without.add (text (_("<b>This is Crane's brain! Are you sure you have another one lying around?!</b>\n<small>Without it, Crane needs another language model to do everything it can: one with an API like OpenAI's, on this computer or somewhere else. Its address goes in Crane's settings.</small>")));
        without.margin_start = 24;

        brain.toggled.connect (() => {
            models.sensitive = brain.active;
            without.reveal_child = !brain.active;
            update_total ();
        });

        grid.add (brain);
        grid.add (models);
        grid.add (without);
    }

    private bool is_lost (string drive) {
        string[] parts = lost.split (";");
        return OtherDrives.get (drives, drive, "disk") in parts[0].split (" ")
            || OtherDrives.get (drives, drive, "device") in parts[1].split (" ");
    }

    /** What is on drives that stay as they are, and where AI models go. */
    private void add_drives (Gtk.Grid grid) {
        drives = OtherDrives.read ();
        if (drives == null) {
            return;
        }

        places = new Gtk.ComboBoxText ();
        places.append ("", _("The drive LuxOS is on"));
        int most = 0;
        string best = "";
        string[] notes = {};
        foreach (unowned string drive in drives.get_groups ()) {
            if (is_lost (drive)) {
                continue;
            }
            if (OtherDrives.get (drives, drive, "kind") == "bitlocker") {
                notes += _("<b>A Windows drive locked with BitLocker</b>\nLuxOS can't read it. To bring its files over, turn off encryption in Windows first (Settings, Privacy &amp; security, Device encryption), then start the installer again. The guide Coming from Windows in Help says more.");
                continue;
            }
            add_windows (drive);

            string name = OtherDrives.get (drives, drive, "name");
            string free = OtherDrives.get (drives, drive, "free");
            int models_there = OtherDrives.get_all (drives, drive, "models_names").length;
            int size = int.parse (OtherDrives.get (drives, drive, "models_size"));
            if (models_there > 0) {
                has_models = true;
                places.append (drive, ngettext ("%s, with the %d model that is there, %s free", "%s, with the %d models that are there, %s free", models_there)
                    .printf (name, models_there, free + " GB"));
                if (size > most) {
                    most = size;
                    best = drive;
                }
            } else {
                places.append (drive, _("%s, %s free").printf (name, free + " GB"));
            }

            string games = OtherDrives.get (drives, drive, "games");
            string[] folders = OtherDrives.get_all (drives, drive, "steam");
            if (folders.length > 0) {
                string[] lines = {};
                foreach (unowned string folder in folders) {
                    lines += "steam %s %s".printf (drive, folder);
                }
                add_use (_("<b>Steam games on %s</b>\n%s games, ready to play without downloading them again.").printf (Markup.escape_text (name), games), string.joinv ("\n", lines));
            }

            string comfyui = OtherDrives.get (drives, drive, "comfyui");
            if (comfyui != "") {
                add_use (_("<b>ComfyUI on %s</b>\nIts models and workflows, for the extra ComfyUI.").printf (Markup.escape_text (name)), "comfyui %s %s".printf (drive, comfyui));
            }
        }

        if (places.model.iter_n_children (null) < 2) {
            places = null;
            return;
        }

        grid.add (new Granite.HeaderLabel (_("Your other drives")));
        grid.add (text (_("They are used as they are, and Windows files are copied: nothing on them is moved or erased.")));
        for (int i = 0; i < uses.length; i++) {
            grid.add (uses[i]);
        }
        foreach (unowned string note in notes) {
            grid.add (text (note));
        }
        grid.add (text (_("<b>Keep AI models on</b>")));
        places.active_id = best;
        places.changed.connect (fill_models);
        grid.add (places);
    }

    /** A Windows person's files, and Steam games installed in Windows: copied once LuxOS has started. */
    private void add_windows (string drive) {
        string name = Markup.escape_text (OtherDrives.get (drives, drive, "name"));
        string[] homes = OtherDrives.get_all (drives, drive, "windows");
        string[] sizes = OtherDrives.get_all (drives, drive, "windows_sizes");
        string[] folders = OtherDrives.get_all (drives, drive, "windows_folders");
        string[] counted = OtherDrives.get_all (drives, drive, "windows_counted");
        for (int i = 0; i < homes.length && i < sizes.length && i < folders.length; i++) {
            string size = OtherDrives.gigabytes (sizes[i]);
            if (i < counted.length && counted[i] != "yes") {
                size = _("at least %s").printf (size);
            }
            // With more people on that Windows, nobody's are ticked: the one installing chooses.
            add_use (_("<b>The Windows files of %s, on %s</b>\n%s: %s. Copied into your folders once LuxOS has started, in the background. Windows keeps them too.")
                .printf (Markup.escape_text (homes[i].substring (6)), name, Markup.escape_text (folders[i].replace (",", ", ")), size),
                "windows %s %s".printf (drive, homes[i]), homes.length == 1);
        }
        string[] libraries = OtherDrives.get_all (drives, drive, "windows_steam");
        string[] games = OtherDrives.get_all (drives, drive, "windows_steam_games");
        string[] megabytes = OtherDrives.get_all (drives, drive, "windows_steam_sizes");
        for (int i = 0; i < libraries.length && i < games.length && i < megabytes.length; i++) {
            int count = int.parse (games[i]);
            // Not ticked: games are large, and they stay where they are unless asked for.
            add_use (ngettext ("<b>Steam games of Windows, on %s</b>\n%d game, %s. Tick to copy it to the drive LuxOS is on, if it fits with a quarter of that drive left free, so it doesn't download again. Steam runs it with Proton.",
                               "<b>Steam games of Windows, on %s</b>\n%d games, %s. Tick to copy them to the drive LuxOS is on, as many as fit with a quarter of that drive left free, so they don't download again. Steam runs them with Proton.", count)
                .printf (name, count, OtherDrives.gigabytes (megabytes[i])),
                "windows %s steam:%s".printf (drive, libraries[i]), false);
        }
    }

    private void add_use (string markup, string lines, bool ticked = true) {
        var choice = new Gtk.CheckButton () { active = ticked };
        choice.add (text (markup));
        choice.set_data<string> ("lines", lines);
        uses.add (choice);
    }

    /** Those on the chosen drive first: they don't have to be downloaded. */
    private void fill_models () {
        if (brain == null) {
            return;
        }

        models.remove_all ();
        if (places != null && places.active_id != null && places.active_id != "") {
            string drive = places.active_id;
            string[] megabytes = OtherDrives.get_all (drives, drive, "models_sizes");
            int i = 0;
            foreach (unowned string name in OtherDrives.get_all (drives, drive, "models_names")) {
                string id = "there:" + name;
                sizes.insert (id, 0);
                string[] parts = name.split ("/");
                models.append (id, _("%s, on %s (%s)").printf (parts[parts.length - 1], OtherDrives.get (drives, drive, "name"), OtherDrives.gigabytes (megabytes[i])));
                i++;
            }
        }

        foreach (unowned string id in offered.get_groups ()) {
            try {
                if (offered.has_key (id, "model")) {
                    string line = "%s, %s".printf (offered.get_string (id, "name"), amount (sizes[id]));
                    models.append (id, offered.has_key (id, "recommended") ? _("%s (recommended)").printf (line) : line);
                }
            } catch (Error e) {
                warning ("could not read the extra %s: %s", id, e.message);
            }
        }
        models.active = 0;
        brain.sensitive = models.active_id != null;
    }

    private void add_tier (Gtk.Grid grid, KeyFile list, string tier, bool ticked) throws Error {
        foreach (unowned string id in list.get_groups ()) {
            if (list.has_key (id, "model") || list.get_string (id, "tier") != tier) {
                continue;
            }

            int size = list.get_integer (id, "size");
            sizes.insert (id, size);

            // Who has a ComfyUI folder probably wants ComfyUI, if the graphics card can run it.
            bool has = false;
            for (int i = 0; list.has_key (id, "fits") && i < uses.length; i++) {
                has = has || uses[i].get_data<string> ("lines").has_prefix ("comfyui ");
            }

            var choice = new Gtk.CheckButton () { active = ticked || has };
            choice.add (text ("<b>%s</b>  %s\n%s".printf (
                Markup.escape_text (list.get_string (id, "name")), amount (size),
                Markup.escape_text (list.get_string (id, "about")))));
            choice.set_data<string> ("id", id);
            choice.toggled.connect (update_total);
            choices.add (choice);
            grid.add (choice);
        }
    }

    private string[] wanted () {
        string[] names = {};
        // Small things first: they are there while the model still downloads.
        for (int i = 0; i < choices.length; i++) {
            if (choices[i].active) {
                names += choices[i].get_data<string> ("id");
            }
        }
        if (brain != null && brain.active && models.active_id != null && !models.active_id.has_prefix ("there:")) {
            names += models.active_id;
        }
        return names;
    }

    private void update_total () {
        int size = 0;
        string[] chosen = wanted ();
        foreach (unowned string id in chosen) {
            size += sizes[id];
        }

        // Says how many are ticked, since some may be below, out of sight.
        total.label = size == 0
            ? _("Nothing to download. You can always choose more in the app Extras.")
            : ngettext ("%d chosen: %s to download once LuxOS has started, in the background. It needs the internet. You can change this later in the app Extras.",
                        "%d chosen: %s to download once LuxOS has started, in the background. It needs the internet. You can change this later in the app Extras.",
                        chosen.length).printf (chosen.length, amount (size));
    }

    private void save () {
        string names = string.joinv ("\n", wanted ()) + "\n";

        // What luxos-drives does when LuxOS starts for the first time, in this order.
        string plan = "";
        if (places != null && places.active_id != null && places.active_id != "") {
            plan += "models %s %s\n".printf (places.active_id, OtherDrives.get (drives, places.active_id, "models"));
        }
        for (int i = 0; i < uses.length; i++) {
            if (uses[i].active) {
                plan += uses[i].get_data<string> ("lines") + "\n";
            }
        }
        if (brain != null && brain.active && models.active_id != null && models.active_id.has_prefix ("there:")) {
            plan += "brain %s\n".printf (models.active_id.substring (6));
        }

        // A mistake here isn't worth an installation: the app Extras can do it later.
        try {
            DirUtils.create_with_parents ("/run/luxos", 0755);
            FileUtils.set_contents (CHOICE, names);
            if (plan != "") {
                FileUtils.set_contents (DRIVES, plan);
            } else {
                FileUtils.remove (DRIVES);
            }
        } catch (Error e) {
            warning ("could not save the extras: %s", e.message);
        }
    }
}
