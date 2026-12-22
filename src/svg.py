STILL_TGS = ("tgs", "webp", "png", "svg", "jpg")


def svg_document(width, height, body):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>'
    ).encode()


def compress_bitmap(bitmap, fmt, quality=100):
    formats = jclass("android.graphics.Bitmap$CompressFormat")
    if fmt == "webp":
        codec = getattr(formats, "WEBP_LOSSLESS" if quality == 100 else "WEBP_LOSSY", formats.WEBP)
    else:
        codec = formats.JPEG if fmt == "jpg" else formats.PNG

    out = jclass("java.io.ByteArrayOutputStream")()
    try:
        if not bitmap.compress(codec, quality, out):
            raise IOError(fmt.upper() + " compression failed")

        return bytes(out.toByteArray())
    finally:
        out.close()


def fit_size(width, height, size, limit=None):
    scale = size / max(width, height) if size else 1.0
    if limit:
        scale = min(scale, limit / max(width, height))

    return max(1, round(width * scale)), max(1, round(height * scale))


def redraw_bitmap(bitmap, w, h, background=0):
    config = jclass("android.graphics.Bitmap$Config").ARGB_8888
    result = jclass("android.graphics.Bitmap").createBitmap(w, h, config)
    result.eraseColor(jint(background))
    bounds = jclass("android.graphics.Rect")(0, 0, w, h)
    paint = jclass("android.graphics.Paint")(2)
    jclass("android.graphics.Canvas")(result).drawBitmap(bitmap, None, bounds, paint)
    return result


def bitmap_svg(bitmap):
    data = base64.b64encode(compress_bitmap(bitmap, "png")).decode("ascii")
    w, h = bitmap.getWidth(), bitmap.getHeight()
    return svg_document(
        w, h, f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{data}"/>'
    )


def svg_property(obj, key, default=None):
    if key not in obj:
        return default

    prop = obj[key]
    if prop.get("a") or prop.get("x") or prop.get("s"):
        raise ValueError("Dynamic property")

    return prop["k"]


def svg_group(transform, body):
    if svg_property(transform, "sk", 0) or transform.get("rx") or transform.get("ry"):
        raise ValueError("Unsupported transform")

    x, y = svg_property(transform, "p", (0, 0))[:2]
    ax, ay = svg_property(transform, "a", (0, 0))[:2]
    sx, sy = svg_property(transform, "s", (100, 100))[:2]
    angle = svg_property(transform, "r", 0)
    opacity = svg_property(transform, "o", 100) / 100

    return (
        f'<g opacity="{opacity:g}" transform="translate({x:g} {y:g}) rotate({angle:g}) '
        f'scale({sx / 100:g} {sy / 100:g}) translate({-ax:g} {-ay:g})">{body}</g>'
    )


def svg_curve(shape):
    vertices, incoming, outgoing = shape["v"], shape["i"], shape["o"]
    x, y = vertices[0]
    parts = [f"M{x:g} {y:g}"]

    for i in range(len(vertices) if shape.get("c") else len(vertices) - 1):
        j = (i + 1) % len(vertices)
        a, b = vertices[i]
        x, y = vertices[j]
        parts.append(
            f"C{a + outgoing[i][0]:g} {b + outgoing[i][1]:g} "
            f"{x + incoming[j][0]:g} {y + incoming[j][1]:g} {x:g} {y:g}"
        )

    return "".join(parts) + ("Z" if shape.get("c") else "")


def svg_shapes(items):
    paths, groups = [], []
    transform, fill = {}, None
    for item in items:
        if item.get("hd"):
            continue

        kind = item["ty"]
        if item.get("bm"):
            raise ValueError("Blend mode")

        if kind == "tr":
            transform = item
        elif kind == "gr":
            groups.append(svg_shapes(item["it"]))
        elif kind == "sh" and fill is None:
            paths.append(svg_curve(svg_property(item, "ks")))
        elif kind in ("el", "rc") and fill is None:
            x, y = svg_property(item, "p")[:2]
            w, h = svg_property(item, "s")[:2]
            if item.get("d") == 3:
                raise ValueError("Reversed path")

            if kind == "el":
                paths.append(
                    f"M{x:g} {y - h / 2:g}a{w / 2:g} {h / 2:g} 0 1 1 0 {h:g}"
                    f"a{w / 2:g} {h / 2:g} 0 1 1 0 {-h:g}Z"
                )
            elif not svg_property(item, "r", 0):
                paths.append(f"M{x - w / 2:g} {y - h / 2:g}h{w:g}v{h:g}h{-w:g}Z")
            else:
                raise ValueError("Rounded rectangle")
        elif kind == "fl" and fill is None:
            fill = item
        else:
            raise ValueError("Unsupported shape")

    if paths or fill:
        if groups or not fill or not paths:
            raise ValueError("Complex fill")

        color = svg_property(fill, "c")
        rgb = "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in color[:3])
        alpha = svg_property(fill, "o", 100) / 100
        rule = "evenodd" if fill.get("r") == 2 else "nonzero"
        groups.append(
            f'<path fill="#{rgb}" fill-opacity="{alpha:g}" fill-rule="{rule}" d="{"".join(paths)}"/>'
        )

    return svg_group(transform, "".join(reversed(groups)))


def tgs_svg(meta, bitmap):
    try:
        layers = []
        frame = meta.get("ip", 0)
        for layer in reversed(meta["layers"]):
            if layer.get("hd") or not layer.get("ip", frame) <= frame < layer.get("op", frame + 1):
                continue

            if layer["ty"] != 4 or any(
                layer.get(k) for k in ("parent", "masksProperties", "tt", "td", "ef", "bm", "ddd")
            ):
                raise ValueError("Complex layer")

            layers.append(svg_group(layer["ks"], svg_shapes(layer["shapes"])))

        if layers and "<path " in "".join(layers):
            return svg_document(int(meta["w"]), int(meta["h"]), "".join(layers))
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
        pass

    return bitmap_svg(bitmap)


def image_bytes(bitmap, fmt, options, meta=None):
    if fmt == "svg" and meta:
        return tgs_svg(meta, bitmap)

    size = bitmap.getWidth(), bitmap.getHeight()
    target = fit_size(*size, options["size"])
    ready = bitmap
    if target != size or fmt == "jpg":
        ready = redraw_bitmap(bitmap, *target, options["background"] if fmt == "jpg" else 0)

    try:
        return bitmap_svg(ready) if fmt == "svg" else compress_bitmap(ready, fmt, 95 if fmt == "jpg" else 100)
    finally:
        if ready is not bitmap:
            ready.recycle()


def write_still(bitmap, dest, fmt, options, meta=None):
    with open(dest, "wb") as out:
        out.write(image_bytes(bitmap, fmt, options, meta))
