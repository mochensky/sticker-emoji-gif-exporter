# Sticker, Emoji & GIF Exporter

<p align="center">
  <img src="assets/icon.png" alt="Sticker, Emoji & GIF Exporter" width="160">
</p>

A plugin for [exteraGram](http://t.me/exteraGram) and [AyuGram](https://t.me/ayugram) that saves stickers, custom emoji and GIFs to your Android device. Download a single emoji from a message, save a whole pack as a ZIP archive or export all your favorite stickers at once.

> [!NOTE]
> Requires **exteraGram [13.1.1+](https://t.me/exteraReleases/160)** or **AyuGram [2026.11.04+](https://t.me/AyuGramReleases/65)** on Android.

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Downloading](#downloading)
- [Formats](#formats)
- [Files and folders](#files-and-folders)
- [Menus and progress](#menus-and-progress)
- [License](#license)

## Features

**Downloading**

- **Everything you see** - stickers, custom emoji and GIFs.
- **Whole packs** - save a sticker or emoji pack in one tap, as files or a ZIP archive.
- **Collections** - export favorite stickers and saved GIFs.
- **All emoji from a message** - saved together in one folder.

**Formats**

- **Originals** - keep the files exactly as Telegram stores them.
- **Conversion** - PNG, SVG, WebP, JSON, MP4, WebM and GIF, depending on the source.

**Convenience**

- **Flexible naming** - choose how files and folders are named.
- **Progress window** - shows the current stage and lets you cancel.
- **19 languages** - the plugin follows Telegram's interface language.

## Quick start

1. Enable plugins in **exteraGram Preferences → Plugins**.
2. Download `sticker_emoji_gif_exporter.plugin` from the [releases page](https://github.com/mochensky/sticker-emoji-gif-exporter/releases/latest).
3. Send the file to **Saved Messages**, tap it and follow the installation prompts.

## Downloading

| What you want to save | How to save it |
| --- | --- |
| A sticker, custom emoji or GIF | Long-press the item and tap **Download** in the preview menu. |
| Media from a chat message | Open the message menu and choose **Download sticker**, **Download emoji** or **Download GIF**. |
| All custom emoji in one message | Tap **Download emoji** once. They are saved in a folder named after the chat and message ID. |
| A sticker or emoji pack | Open the pack, tap **⋮** and choose **Download whole pack**. |
| Favorite stickers or saved GIFs | Open the plugin settings, go to **Collections** and tap the matching button. |

By default, files go to `Downloads/Sticker, Emoji & GIF Exporter/`. Tap the path in the completion notification to open the folder.

## Formats

Open **Formats → Stickers** or **Formats → Emoji**, each has its own **Static** and **Animated** settings. For GIFs, choose the format directly under **Formats**.

| Type | Setting | Default | Other formats |
| --- | --- | --- | --- |
| Static image | Static → Images | Original WebP or PNG | PNG, SVG |
| Static vector | Static → Vector | TGS | WebP, PNG, SVG |
| Vector animation | Animated → Vector | TGS | JSON, MP4, WebM, GIF |
| Video animation | Animated → Video | WebM | MP4, GIF |
| Telegram GIF | GIFs | MP4 | GIF |

To get every static emoji as a PNG, choose **PNG** for both **Images** and **Vector** under **Emoji → Static**.

> [!TIP]
> SVG export preserves vector paths for supported TGS shapes. For raster images and complex effects, the SVG contains an embedded PNG at the original resolution.

## Files and folders

| Setting | Default | What it controls |
| --- | --- | --- |
| Download folder | Sticker, Emoji & GIF Exporter | The main folder inside Downloads. |
| File names | Number + ID | ID, sequence number, both or number plus emoji. |
| Separate folder for each pack | On | Groups each pack in its own folder. |
| Pack folder name | Title (username) | Pack title, username or both. |
| Chat download folder | Chat name (message ID) | How exports from messages are identified. |
| Save packs as ZIP | Off | Creates one ZIP archive per pack. |
| Skip duplicates in this download | Off | Saves repeated items only once during the current export. |

If a complete pack has already been exported, the plugin shows its location instead of saving it again.

## Menus and progress

Under **Context menus**, choose which download buttons appear in chats, previews and pack menus. **Button placement** puts them near related actions or at the bottom of the menu. You can also hide **Copy ID**.

The progress window shows downloading and conversion. Tap **Cancel** to stop the export, files already saved stay on your device.

Found a bug? [Open an issue](https://github.com/mochensky/sticker-emoji-gif-exporter/issues) and attach the error log, the name of your client and its version.

## License

MIT
