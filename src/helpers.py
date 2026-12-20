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
