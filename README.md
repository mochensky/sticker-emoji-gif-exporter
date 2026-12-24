# Sticker, Emoji & GIF Exporter

<p align="center">
  <img src="assets/icon.png" alt="Sticker, Emoji & GIF Exporter" width="160">
</p>

A plugin for [exteraGram](http://t.me/exteraGram) and [AyuGram](https://t.me/ayugram) that saves stickers, custom emoji and GIFs to your Android device. Save a single emoji in the format you need, pick a few stickers from a pack, export a whole pack as a ZIP archive or all your favorite stickers at once.

> [!NOTE]
> Requires **exteraGram [13.1.1+](https://t.me/exteraReleases/160)** or **AyuGram [2026.11.04+](https://t.me/AyuGramReleases/65)** on Android.

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Exporting](#exporting)
- [Export as…](#export-as)
- [Collections and links](#collections-and-links)
- [Formats](#formats)
- [Conversion settings](#conversion-settings)
- [Files and folders](#files-and-folders)
- [Menus and progress](#menus-and-progress)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Features

**Exporting**

- **Everything you see** - stickers, custom emoji and GIFs.
- **Whole packs** - save a sticker or emoji pack in one tap, as files or a ZIP archive.
- **Only what you need** - pick individual stickers or emoji from a pack.
- **Any format on the spot** - **Export as…** converts one item without changing the settings.
- **Packs by link** - paste one or several `t.me/addstickers` or `t.me/addemoji` links.
- **Collections** - export favorite and recent stickers, saved GIFs and all installed packs.
- **All emoji from a message** - saved together in one folder.

**Formats**

- **Originals** - keep the files exactly as Telegram stores them.
- **Conversion** - PNG, JPG, SVG, WebP, APNG, JSON, MP4, WebM and GIF, depending on the source.
- **Smart choice** - **Export as…** lists only the formats that suit the file. Motionless stickers and emoji are offered as images.
- **Transparency** - GIF, APNG and animated WebP keep the transparent background.
- **Size and frame rate** - choose the output size, FPS and background color.

**Convenience**

- **Flexible naming** - choose how files and folders are named.
- **Downloads or gallery** - choose where images and videos are saved.
- **No extra copies** - a repeated pack export saves only the missing files.
- **Progress window** - shows the current stage and lets you cancel.
- **19 languages** - the plugin follows Telegram's interface language.

## Quick start

1. Enable plugins in **exteraGram Preferences → Plugins**.
2. Download `sticker_emoji_gif_exporter.plugin` from the [releases page](https://github.com/mochensky/sticker-emoji-gif-exporter/releases/latest).
3. Send the file to **Saved Messages**, tap it and follow the installation prompts.

## Exporting

| What you want to save | How to save it |
| --- | --- |
| A sticker, custom emoji or GIF | Long-press the item and tap **Export** in the preview menu. |
| One item in another format | Long-press the item, tap **Export as…** and choose the format. |
| Media from a chat message | Open the message menu and choose **Export sticker**, **Export emoji** or **Export GIF**. |
| All custom emoji in one message | Tap **Export emoji** once. They are saved in a folder named after the chat and message ID. |
| A sticker or emoji pack | Open the pack, tap **⋮** and choose **Export whole pack**. |
| Some items from a pack | Open the pack, tap **⋮**, choose **Choose from pack** and tap the items. |
| Favorites, recent stickers, saved GIFs or installed packs | Open the plugin settings, go to **Collections** and tap the matching button. |
| Packs by link | Open the plugin settings and tap **Export packs by link**. |

By default, files go to `Downloads/Sticker, Emoji & GIF Exporter/`. Tap the path in the completion notification to open the folder.

## Export as…

The list depends on the file, so it never offers a video for a motionless sticker.

| File | Available formats |
| --- | --- |
| Static sticker or emoji | WebP, PNG, SVG, JPG |
| Animated vector | TGS, JSON, MP4, WebM, GIF, animated WebP, APNG, single PNG frame |
| Motionless vector | TGS, JSON, WebP, PNG, SVG, JPG |
| Video sticker or emoji | WebM, MP4, GIF, animated WebP, APNG, single PNG frame |
| Motionless video | WebM, WebP, PNG, SVG, JPG |
| Telegram GIF | MP4, GIF, WebM, animated WebP, APNG, single PNG frame |

The choice applies to this item only and does not change the default formats.

## Collections and links

Open the plugin settings and scroll to **Collections**.

| Button | What it exports |
| --- | --- |
| Export favorite stickers | Stickers from your favorites. |
| Export saved GIFs | GIFs saved in your account. |
| Export recent stickers | Recently used stickers. |
| Export installed sticker packs | Every sticker pack you have added. |
| Export installed emoji packs | Every emoji pack you have added. |
| Export packs by link | Packs from one or several `t.me/addstickers` or `t.me/addemoji` links. |

Before exporting installed packs, the plugin shows the number of packs and files and asks for confirmation.

## Formats

Open **Formats → Stickers** or **Formats → Emoji**, each has its own **Static** and **Animated** settings. For GIFs, choose the format directly under **Formats**.

| Type | Setting | Default | Other formats |
| --- | --- | --- | --- |
| Static image | Static → Images | Original WebP or PNG | PNG, SVG, JPG, WebP |
| Static vector | Static → Vector | TGS | WebP, PNG, SVG, JPG |
| Vector animation | Animated → Vector | TGS | JSON, MP4, WebM, GIF, animated WebP, APNG, single PNG frame |
| Video animation | Animated → Video | WebM | MP4, GIF, animated WebP, APNG, single PNG frame |
| Telegram GIF | GIFs | MP4 | GIF, WebM, animated WebP, APNG, single PNG frame |

To get every static emoji as a PNG, choose **PNG** for both **Images** and **Vector** under **Emoji → Static**.

> [!TIP]
> SVG export preserves vector paths for supported TGS shapes. For raster images and complex effects, the SVG contains an embedded PNG at the original resolution.

## Conversion settings

Open **Formats → Conversion settings**. These settings apply only when a file is converted, original files are never changed.

| Setting | Default | Options |
| --- | --- | --- |
| Size | Original | 1024, 512, 320, 256, 128 or 100 px |
| Frame rate | Auto | 10, 15, 20, 25, 30, 50 or 60 FPS |
| JPG and video background | Black | Black, white or green |
| Frame to save as PNG | First | First, middle or last |

> [!TIP]
> Choose the green background to remove it later in a video editor.

## Files and folders

| Setting | Default | What it controls |
| --- | --- | --- |
| Save to | Downloads | Downloads or the gallery (DCIM). TGS, JSON, SVG and ZIP files always go to Downloads. |
| Download folder | Sticker, Emoji & GIF Exporter | The main folder inside Downloads. |
| File names | Number + ID | ID, sequence number, both or number plus emoji. |
| Separate folder for each pack | On | Groups each pack in its own folder. |
| Pack folder name | Title (username) | Pack title, username or both. |
| Chat download folder | Chat name (message ID) | How exports from messages are identified. |
| Save packs as ZIP | Off | Creates one ZIP archive per pack. |
| Save emoji list | Off | Adds `pack.json` with the pack link and the emoji of every item. |
| Skip duplicates in this download | Off | Saves repeated items only once during the current export. |

If a complete pack has already been exported, the plugin shows its location instead of saving it again. If only some of its files are there, the plugin saves the rest.

## Menus and progress

Under **Context menus**, choose which export buttons appear in chats, previews and pack menus. **Button placement** puts them near related actions or at the bottom of the menu. You can also hide **Export as…**, **Choose from pack** and **Copy ID**. The plugin hides the similar **Save to Gallery** button that exteraGram adds to this menu. Turn off **Hide the built-in "Save to Gallery"** to bring it back.

The progress window shows downloading and conversion. Tap **Cancel** to stop the export, files already saved stay on your device.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| There is no **Export** button | Check the switches under **Context menus** and make sure the plugin is enabled. |
| **Save to Gallery** has disappeared | Turn off **Hide the built-in "Save to Gallery"** under **Context menus**. |
| Files are not in the gallery | Set **Save to** to **Gallery**. TGS, JSON, SVG and ZIP files always go to Downloads. |
| A GIF or APNG file is too large | Reduce **Size** or **Frame rate** in **Conversion settings**. |
| "Another export is still running" | Wait for the current export to finish or tap **Cancel** in its window. |

Found a bug? [Open an issue](https://github.com/mochensky/sticker-emoji-gif-exporter/issues) and attach the error log, the name of your client and its version.

## License

MIT
