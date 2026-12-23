#!/usr/bin/env bash
# Makes the boot menu's and splash screen's pictures from luxos-logo.svg, after
# changing it. Needs ImageMagick 7 and rsvg-convert. The results are kept in the repository.
set -euo pipefail
cd "$(dirname "$0")/.."
grub=grub-theme/usr/share/grub/themes/luxos splash=plymouth-theme/pop-basic
blue='#2a86cc' night='#080c11'
logo() { rsvg-convert -w "$1" -h "$1" branding/luxos-logo.svg; }
logo 100 | magick png:- -strip "PNG32:$grub/logo.png"
magick -size 640x480 "xc:$night" -strip "PNG24:$grub/background.png"
# Only the color of these: their shapes stay.
for part in "$grub"/select_*.png "$splash/progress_bar.png" "$splash/entry.png"; do
  magick "$part" -fill "$blue" -colorize 100 -strip "PNG32:$part"
done
magick "$splash/endcap.png" -channel RGB -fuzz 45% -fill "$blue" -opaque '#faa41a' +channel -strip "PNG32:$splash/endcap.png"
logo 200 | magick -size 200x250 xc:none png:- -gravity north -composite -strip "PNG32:$splash/header-image.png"
install -Dm644 branding/luxos-logo.svg luxos-settings/files/luxos-logo.svg
