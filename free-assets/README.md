# Creator Forge free transition and effect assets

This pack contains original CC0 1.0 presets authored for Creator Forge and supplied as editable data. It does not include third-party footage, fonts, plugins, or paid assets.

## EffectCraft

`effectcraft/transitions.json` contains 12 reusable animation presets: fades, directional pushes and wipes, zoom reveals/exits, radial, mosaic, venetian, and card transitions. EffectCraft scans JSON presets from `Documents/EffectCraft/Presets` by default. Run `install-free-assets.ps1` to copy the pack there. EffectCraft is not installed on this PC at present, so its preset browser will expose the pack after the app is installed and opened. EffectCraft’s preset format and default folder are documented upstream; its own shipped transition library is separate.

## FilmCraft

`filmcraft/effect-presets.json` contains six native color/effect presets: Arctic Cinema, Warm Memory, Noir, Golden Hour, Soft Dream, and Punch. The installer imports these into FilmCraft’s user preset library using its CLI. FilmCraft already includes native transitions; transition packs are not a supported install format in the current project-file documentation. Use its built-in Effects panel for dissolves, wipes, and other transitions.

## Install

Run `install-free-assets.ps1` from PowerShell in this folder. It installs FilmCraft effect presets and copies the EffectCraft animation preset JSON into the documented user presets directory. EffectCraft needs to be installed separately from its official release.

All Creator Forge-authored preset data in this pack is dedicated to the public domain under CC0 1.0. EffectCraft itself is MIT or Apache-2.0; FilmCraft itself has its own upstream license.
