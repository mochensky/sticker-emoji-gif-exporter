# Sticker, Emoji & GIF Exporter

Save stickers, custom emoji and GIFs from [exteraGram](https://exteragram.app/) to your Android device. Download a single emoji from a message, save a whole pack as a ZIP archive or export all your favorite stickers at once.

Keep the original Telegram files or choose a format that works with your editor. For example, you can save static emoji as PNG images and animated stickers as MP4 videos.

[Download the plugin](https://github.com/mochensky/sticker-emoji-gif-exporter/releases) · Version **1.0.0** · Requires **exteraGram 13.1.1** or later on Android

## Installation

1. Enable plugins in **exteraGram Preferences → Plugins**.
2. Download `sticker_emoji_gif_exporter.plugin` from **Assets** on the [Releases page](https://github.com/mochensky/sticker-emoji-gif-exporter/releases).
3. Send the file to **Saved Messages** in exteraGram, tap it and follow the installation prompts.

## Downloading from Telegram

| What you want to save | How to save it |
| --- | --- |
| A sticker, custom emoji or GIF | Long-press the item and tap **Download** in the preview menu. |
| Media from a chat message | Open the message menu and choose **Download sticker**, **Download emoji** or **Download GIF**. |
| All custom emoji in one message | Tap **Download emoji** once. The plugin saves them together in a folder named after the chat and message ID. |
| A sticker or emoji pack | Open the pack, tap **⋮** and choose **Download whole pack**. |
| Favorite stickers or saved GIFs | Open the plugin settings and go to **Collections**. Tap **Download favorite stickers** or **Download saved GIFs**. |

By default, files go to `Downloads/Sticker, Emoji & GIF Exporter/`. Tap the path in the completion notification to open the folder.

## Choosing a format

Open **Formats → Emoji** or **Formats → Stickers**. Each has its own **Static** and **Animated** settings. For GIFs, choose **MP4** or **GIF** directly under **Formats**.

| Type | Setting | Default | Other formats |
| --- | --- | --- | --- |
| Static image | Static → Images | Original WebP or PNG | PNG, SVG |
| Static vector | Static → Vector | TGS | WebP, PNG, SVG |
| Vector animation | Animated → Vector | TGS | JSON, MP4, WebM, GIF |
| Video animation | Animated → Video | WebM | MP4, GIF |
| Telegram GIF | GIFs | MP4 | GIF |

**Want every static emoji as a PNG?** Choose **PNG** for both **Images** and **Vector** under **Emoji → Static**. Telegram can store a motionless emoji in a TGS animation file. When the output formats differ, the plugin compares the rendered frames to decide which setting to use.

> [!NOTE]
> SVG export preserves vector paths for supported TGS shapes. For raster images and complex effects, the SVG contains an embedded PNG. Those images retain their original resolution.

## Files and folders

| Setting | Default | What it controls |
| --- | --- | --- |
| Download folder | Sticker, Emoji & GIF Exporter | The main folder inside Android's Downloads directory. |
| File names | Number + ID | Choose an ID, a sequence number, both or a number plus emoji. |
| Separate folder for each pack | On | Groups each pack in its own folder. |
| Pack folder name | Title (username) | Use the pack title, its Telegram username or both. |
| Chat download folder | Chat name (message ID) | Choose how to identify exports from messages. |
| Save packs as ZIP | Off | Creates one ZIP archive per pack. |
| Skip duplicates in this download | Off | Saves repeated items only once during the current export. |

When you export a pack again, the plugin checks the destination for matching files. If it finds the complete pack, it shows the existing location. This check is separate from skipping duplicates within a single download.

## Menus and progress

Under **Context menus**, choose which download buttons appear in chats, previews and pack menus. **Button placement** puts them near related actions or at the bottom of the menu. You can also hide **Copy ID**.

The progress window shows download and conversion progress. Tap **Cancel** to stop the export. Files already saved stay on your device.

If you turn off **Show download progress** and keep notifications enabled, the plugin announces how many files are in a batch. For a single file, it announces the start only when conversion is required.

The plugin follows Telegram's interface language and supports 19 languages.

## Author

[Telegram](https://t.me/mochensky) · [GitHub](https://github.com/mochensky) · [Repository](https://github.com/mochensky/sticker-emoji-gif-exporter)
