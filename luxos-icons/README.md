# luxos-icons

LuxOS's icon theme, built from [Lucide](https://lucide.dev)'s drawings (ISC licence), the set Oracle
draws with.

- `names.py`: which drawing each icon name gets.
- `make-icons.py`: makes `LuxOS/`, and `variants.txt`, the looks whose colour isn't LuxOS blue.
  Needs `picosvg`.
  `make-icons.py --take DIR` copies the drawings used from Lucide's `icons/` folder into `lucide/`.
![The icons on five looks](contact-sheet.png)

- `check-icons.py OUT.png [NAME…]`: a contact sheet on the looks' colours, drawn with resvg as
  COSMIC draws. Needs `resvg-py`.

- `make-variants.py OUT`: one colour of the theme per line of `variants.txt` (`LuxOS-mars`…), the
  same drawings with the blue swapped. The package build runs it.

- `make-cursors.py`: makes `cursors/`, the mouse pointer: 40 pointers in the icons' drawings,
  under all of Pop's pointer names. Needs `resvg-py` and `xcursorgen`.
- `make-sounds.py`: makes `sounds/LuxOS/`, synthesised in Python (no recordings). Needs `ffmpeg`.

`LuxOS/`, `cursors/` and `sounds/` are kept in git, so the package build needs none of these.
