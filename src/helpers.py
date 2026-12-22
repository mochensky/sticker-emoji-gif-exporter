def java_items(items):
    for i in range(items.size()):
        yield items.get(i)


def icon(*names):
    for name in names:
        value = getattr(R.drawable, name, 0)
        if value:
            return value

    return 0


def safe_name(text, fallback):
    text = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", str(text or "")).strip(" .")
    return text or fallback


def pack_folder_name(info, mode):
    title = safe_name(info.title, "")
    username = safe_name(info.short_name, "")
    if mode == 2 and title and username and title != username:
        name = f"{title} ({username})"
    elif mode == 1:
        name = username or title
    else:
        name = title or username

    return name.encode("utf-8")[:255].decode("utf-8", "ignore").rstrip(" .") or "pack"


def pack_names(text):
    links = re.findall(r"(?:addstickers|addemoji)(?:/|\?set=)(\w+)", text)
    return list(dict.fromkeys(links or re.findall(r"(?<!\S)[A-Za-z]\w+(?!\S)", text)))


def mark_original(names):
    return [names[0] + " (" + strings()["original"] + ")", *names[1:]]


def format_names(key):
    t = strings()
    if key == "image":
        original = t["original"].capitalize()
        return {None: original, "png": "PNG", "jpg": "JPG", "webp": "WebP", "svg": "SVG"}

    animated = {
        "webp": f"WebP ({t['formats'][1]})",
        "png": "APNG",
        "frame": f"PNG ({t['frame']})",
    }
    names = {
        "tgs": {"tgs": "TGS", "json": "JSON", "mp4": "MP4", "webm": "WebM", "gif": "GIF"},
        "webm": {"webm": "WebM", "mp4": "MP4", "gif": "GIF"},
        "gif": {"mp4": "MP4", "gif": "GIF", "webm": "WebM"},
    }.get(key)
    return {**names, **animated} if names else {}
