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

    public signal void next_step ();

    private GenericArray<Gtk.CheckButton> choices;
    private Gtk.CheckButton? brain = null;
    private Gtk.ComboBoxText models;
    private Gtk.Label total;
    private HashTable<string, int> sizes;

    public ExtrasView () {
        Object (
            cancellable: false,
            title: _("Extras"),
            artwork: "encrypt"
        );
    }

    construct {
        choices = new GenericArray<Gtk.CheckButton> ();
        sizes = new HashTable<string, int> (str_hash, str_equal);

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

            grid.add (new Granite.HeaderLabel (_("Crane recommends these!")));
            foreach (unowned string id in list.get_groups ()) {
                if (list.has_key (id, "model")) {
                    add_model (grid, list, id);
                }
            }
            add_tier (grid, list, "recommended", true);

            grid.add (new Granite.HeaderLabel (_("If you want them")));
            add_tier (grid, list, "optional", false);
        } catch (Error e) {
            warning ("could not read the extras: %s", e.message);
        }

        var scroll = new Gtk.ScrolledWindow (null, null) {
            hscrollbar_policy = Gtk.PolicyType.NEVER,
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

    /** The first one is the recommended one. */
    private void add_model (Gtk.Grid grid, KeyFile list, string id) throws Error {
        int size = list.get_integer (id, "size");
        string line = "%s, %s".printf (list.get_string (id, "name"), amount (size));
        sizes.insert (id, size);
        if (list.has_key (id, "recommended")) {
            line = _("%s (recommended)").printf (line);
        }

        if (brain == null) {
            brain = new Gtk.CheckButton () { active = true };
            brain.add (text (_("<b>The AI model that suits this computer</b>\nCrane's brain, chosen for: %s").printf (
                Markup.escape_text (list.get_string (id, "recommended")))));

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

            models.append (id, line);
            models.active = 0;
        } else {
            models.append (id, line);
        }
    }

    private void add_tier (Gtk.Grid grid, KeyFile list, string tier, bool ticked) throws Error {
        foreach (unowned string id in list.get_groups ()) {
            if (list.has_key (id, "model") || list.get_string (id, "tier") != tier) {
                continue;
            }

            int size = list.get_integer (id, "size");
            sizes.insert (id, size);

            var choice = new Gtk.CheckButton () { active = ticked };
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
        if (brain != null && brain.active && models.active_id != null) {
            names += models.active_id;
        }
        return names;
    }

    private void update_total () {
        int size = 0;
        foreach (unowned string id in wanted ()) {
            size += sizes[id];
        }

        total.label = size == 0
            ? _("Nothing to download. You can always choose more in the app Extras.")
            : _("%s to download once LuxOS has started, in the background. It needs the internet. You can change this later in the app Extras.").printf (amount (size));
    }

    private void save () {
        string names = string.joinv ("\n", wanted ()) + "\n";

        // A mistake here isn't worth an installation: the app Extras can do it later.
        try {
            DirUtils.create_with_parents ("/run/luxos", 0755);
            FileUtils.set_contents (CHOICE, names);
        } catch (Error e) {
            warning ("could not save the extras: %s", e.message);
        }
    }
}
