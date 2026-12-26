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

/** What luxos-drives finds on the drives: AI models, Steam games, ComfyUI and Windows files. It only looks. */
namespace OtherDrives {
    private const string LIST = "/run/luxos/drives.ini";

    /** Started with the installer, so that it's done when somebody comes to the drives. */
    public void look () {
        try {
            Process.spawn_async (null, { "/usr/bin/luxos-drives", "scan" }, null, 0, null, null);
        } catch (Error e) {
            warning ("could not look on the drives: %s", e.message);
        }
    }

    public KeyFile? read () {
        var list = new KeyFile ();
        try {
            list.load_from_file (LIST, KeyFileFlags.NONE);
        } catch (Error e) {
            return null;
        }
        return list;
    }

    public string get (KeyFile list, string drive, string key) {
        try {
            return list.has_key (drive, key) ? list.get_value (drive, key) : "";
        } catch (Error e) {
            return "";
        }
    }

    public string[] get_all (KeyFile list, string drive, string key) {
        string[] found = {};
        foreach (unowned string one in get (list, drive, key).split (";")) {
            if (one != "") {
                found += one;
            }
        }
        return found;
    }

    public string gigabytes (string megabytes) {
        return "%.0f GB".printf (int.parse (megabytes) / 1000.0);
    }

    /** What would be lost with a drive, in a few words. */
    public string describe (string disk) {
        string[] words = {};
        var list = read ();
        if (list == null) {
            return "";
        }
        foreach (unowned string drive in list.get_groups ()) {
            if (get (list, drive, "disk") != disk) {
                continue;
            }
            int models = get_all (list, drive, "models_names").length;
            if (models > 0) {
                words += ngettext ("%d AI model", "%d AI models", models).printf (models);
            }
            int games = int.parse (get (list, drive, "games"));
            if (games > 0) {
                words += ngettext ("%d Steam game", "%d Steam games", games).printf (games);
            }
            if (get (list, drive, "comfyui") != "") {
                words += "ComfyUI";
            }
            string[] homes = get_all (list, drive, "windows");
            string[] sizes = get_all (list, drive, "windows_sizes");
            for (int i = 0; i < homes.length && i < sizes.length; i++) {
                words += _("the Windows files of %s (%s)").printf (homes[i].substring (6), gigabytes (sizes[i]));
            }
            foreach (unowned string windows_games in get_all (list, drive, "windows_steam_games")) {
                int count = int.parse (windows_games);
                words += ngettext ("%d Steam game of Windows", "%d Steam games of Windows", count).printf (count);
            }
            if (get (list, drive, "kind") == "bitlocker") {
                words += _("a Windows drive locked with BitLocker");
            }
        }
        return string.joinv (", ", words);
    }
}
