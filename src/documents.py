def custom_emoji(doc):
    try:
        attrs = doc.attributes
        for i in range(attrs.size()):
            if str(attrs.get(i).getClass().getSimpleName()) == "TL_documentAttributeCustomEmoji":
                return True
    except Exception:
        pass

    try:
        return bool(MessageObject.isAnimatedEmoji(doc))
    except Exception:
        return False


def message_emoji(msg):
    doc = getattr(msg, "emojiAnimatedSticker", None)
    if doc is None:
        doc = msg.getDocument()

    if getattr(msg, "emojiAnimatedSticker", None) is not None or custom_emoji(doc):
        return doc

    return None


def message_emoji_ids(msg):
    entities = msg.messageOwner.entities
    ids = (
        [
            int(e.document_id)
            for e in java_items(entities)
            if str(e.getClass().getSimpleName()) == "TL_messageEntityCustomEmoji"
        ]
        if entities is not None
        else []
    )

    single = getattr(msg, "emojiAnimatedStickerId", None)
    return ids or ([int(single)] if single else [])


def image_container(path):
    with open(path, "rb") as source:
        header = source.read(32)
        if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
            animated = header[12:16] == b"VP8X" and len(header) > 20 and bool(header[20] & 2)
            return "webp", animated

        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            source.seek(8)
            while True:
                chunk = source.read(8)
                if len(chunk) < 8 or chunk[4:] in (b"IDAT", b"IEND"):
                    break

                if chunk[4:] == b"acTL":
                    return "png", True

                source.seek(int.from_bytes(chunk[:4], "big") + 4, 1)

            return "png", False

        if header.startswith(b"\x1f\x8b"):
            return "tgs", True

        if header.startswith(b"\x1aE\xdf\xa3"):
            return "webm", True

    return None, False


def kind_of(doc):
    mime = str(doc.mime_type or "")
    if mime == TGS_MIME:
        return "tgs"

    if mime == "image/gif":
        return "gif"

    if mime == "video/webm":
        return "webm"

    if mime.startswith("video/"):
        return "video"

    if mime == "image/webp":
        return "webp"

    if mime == "image/png":
        return "png"

    return "other"


def read_field(obj, name):
    cls = obj.getClass()
    while cls is not None:
        try:
            field = cls.getDeclaredField(name)
            field.setAccessible(True)
            return field.get(obj)
        except Exception:
            cls = cls.getSuperclass()

    return None


def emoji_of(doc):
    try:
        attrs = doc.attributes
        for i in range(attrs.size()):
            alt = getattr(attrs.get(i), "alt", None)
            if alt:
                return str(alt)
    except Exception:
        pass

    return ""


def valid_input_set(input_set):
    if input_set is None:
        return False

    try:
        return "Empty" not in str(input_set.getClass().getSimpleName())
    except Exception:
        return True
