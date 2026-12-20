def sticker_decoder(path):
    drawable = jclass("org.telegram.ui.Components.AnimatedFileDrawable")
    args = (File(path), True, 0, 0, None, None, None, 0, UserConfig.selectedAccount, False)

    try:
        return drawable(*args, None)
    except TypeError:
        return drawable(*args, 0, 0, None)


def video_timeline(source, cancelled):
    extractor = jclass("android.media.MediaExtractor")()

    try:
        extractor.setDataSource(source)
        for i in range(extractor.getTrackCount()):
            fmt = extractor.getTrackFormat(i)
            if str(fmt.getString("mime")).startswith("video/"):
                extractor.selectTrack(i)
                break
        else:
            raise ValueError("No video track")

        stamps = []
        while extractor.getSampleTime() >= 0:
            if cancelled():
                raise InterruptedError()

            stamps.append(int(extractor.getSampleTime()))
            if not extractor.advance():
                break

        if not stamps:
            raise ValueError("Empty video track")

        duration = int(fmt.getLong("durationUs")) if fmt.containsKey("durationUs") else 0
        stamps.sort()
        stamps = [t - stamps[0] for t in stamps]

        if duration <= stamps[-1]:
            duration = stamps[-1] + (max(1, stamps[-1] - stamps[-2]) if len(stamps) > 1 else 33333)

        return stamps, duration
    finally:
        extractor.release()


def check_video_motion(path, count, cancelled):
    reader = sticker_decoder(path)
    first = None

    try:
        for i in range(count):
            if cancelled():
                raise InterruptedError()

            frame = reader.getNextFrame(False)
            if frame is None:
                break

            if first is None:
                first = frame.copy(jclass("android.graphics.Bitmap$Config").ARGB_8888, False)
            elif not first.sameAs(frame):
                return

        raise RuntimeError("MP4: no frame changes detected")
    finally:
        if first is not None:
            first.recycle()

        reader.recycle()


def convert_video_frames(source, target, dest, cancelled, report, still_format):
    from bisect import bisect_right

    stamps, duration = video_timeline(source, cancelled)
    reader = sticker_decoder(source)
    first = output = None

    try:
        config = jclass("android.graphics.Bitmap$Config").ARGB_8888
        initial = reader.getNextFrame(False)
        if initial is None:
            raise RuntimeError("WebM: cannot decode first frame")

        first = initial.copy(config, False)
        w, h = first.getWidth(), first.getHeight()
        if target == "gif":
            scale = min(1.0, 512 / max(w, h))
            w, h = max(1, round(w * scale)), max(1, round(h * scale))
        else:
            w, h = w + w % 2, h + h % 2

        output = jclass("android.graphics.Bitmap").createBitmap(w, h, config)
        canvas = jclass("android.graphics.Canvas")(output)
        bounds = jclass("android.graphics.Rect")(0, 0, w, h)
        paint = jclass("android.graphics.Paint")(2)
        fps = max(1, min(30, round(len(stamps) * 1000000 / duration)))

        frames = max(2, round(duration * fps / 1000000))
        if target == "gif":
            frames = max(2, min(len(stamps), round(duration * 15 / 1000000)))

        if len(stamps) == 1:
            if still_format:
                write_still(first, dest, still_format)
                return still_format

            raise RuntimeError("WebM: only one video frame")

        if still_format:
            for i in range(1, len(stamps)):
                if cancelled():
                    raise InterruptedError()

                frame = reader.getNextFrame(False)
                if frame is None:
                    raise RuntimeError("WebM: decode failed")

                if not first.sameAs(frame):
                    break
            else:
                write_still(first, dest, still_format)
                return still_format

        pos = -1
        frame = None

        def render(i):
            nonlocal reader, pos, frame
            if cancelled():
                raise InterruptedError()

            if i == 0:
                reader.recycle()
                reader = None
                reader = sticker_decoder(source)
                pos = -1

            if report is not None:
                report(i, frames)

            wanted = (
                i
                if frames == len(stamps)
                else max(0, bisect_right(stamps, (i * duration + duration // 2) // frames) - 1)
            )

            while pos < wanted:
                frame = reader.getNextFrame(False)
                if frame is None:
                    raise RuntimeError("WebM: missing frame %d" % (pos + 1))

                pos += 1

            output.eraseColor(-16777216)
            canvas.drawBitmap(frame, None, bounds, paint)
            return output

        if target == "gif":
            encode_gif(dest, w, h, frames, duration / 1000, render, True)
        else:
            encode_video(dest, "mp4", w, h, fps, frames, render)
            check_video_motion(dest, frames, cancelled)
    finally:
        if reader is not None:
            reader.recycle()
        if first is not None:
            first.recycle()

        if output is not None:
            output.recycle()


def convert_animation(
    source, kind, target, dest, cancelled, report=None, still_format=None, on_conversion=None
):
    if kind in ("webm", "video"):
        return convert_video_frames(source, target, dest, cancelled, report, still_format)

    Bitmap = jclass("android.graphics.Bitmap")
    config = jclass("android.graphics.Bitmap$Config").ARGB_8888
    movie = lottie = drawable = bitmap = None

    try:
        if kind == "tgs":
            with open(source, "rb") as f:
                payload = f.read()

            if payload.startswith(b"\x1f\x8b"):
                payload = gzip.decompress(payload)

            raw = payload.decode("utf-8-sig")
            meta = json.loads(raw)
            width, height = int(meta["w"]), int(meta["h"])

            try:
                native = jclass("org.telegram.ui.Components.RLottieNative")
                lottie = native.createFromRawJson(raw)
            except Exception:
                lottie = None

            if lottie is not None:
                rate = int(lottie.getFps())
                count = int(lottie.getFrameCount())
            else:
                rate = int(meta["fr"])
                count = int(meta["op"] - meta.get("ip", 0))

            if count <= 0 and meta["op"] - meta.get("ip", 0) > 1:
                raise ValueError("Invalid TGS frame count")

            count = max(1, count)
            rate = max(1, rate)
            duration = max(1, round(count * 1000 / rate))
        elif kind == "gif":
            movie = jclass("android.graphics.Movie").decodeFile(source)
            width, height, duration = movie.width(), movie.height(), movie.duration()
            rate = 30
        else:
            raise ValueError("Unsupported animation type")

        if min(width, height, duration, rate) <= 0:
            raise ValueError("Invalid animation metadata")

        fps = min(rate, 15 if target == "gif" else 30)
        frames = max(1, round(duration * fps / 1000))
        scale = min(1.0, (512 if target == "gif" and kind != "tgs" else 1280) / max(width, height))
        unit = 1 if target == "gif" else 2
        w, h = [max(unit, round(n * scale / unit) * unit) for n in (width, height)]

        if kind == "tgs" and lottie is None:
            Drawable = jclass("org.telegram.ui.Components.RLottieDrawable")
            args = (File(source), raw, w, h, None, False, None, 0)

            try:
                drawable = Drawable(*args, False)
            except TypeError:
                drawable = Drawable(*args)

            drawable.prepareForGenerateCache()

        bitmap = Bitmap.createBitmap(w, h, config)
        canvas = jclass("android.graphics.Canvas")(bitmap)

        def draw_sample(sample):
            if cancelled():
                raise InterruptedError("Cancelled")

            bitmap.eraseColor(0 if kind in ("tgs", "webm") else -16777216)
            if lottie is not None:
                if lottie.getFrame(sample, bitmap, True) < 0:
                    raise RuntimeError("TGS render failed")
            elif drawable is not None:
                drawable.setGeneratingFrame(sample)
                if drawable.getNextFrame(bitmap) != 1:
                    raise RuntimeError("TGS render failed")
            elif movie is not None:
                movie.setTime(sample // 1000)
                canvas.save()
                canvas.scale(float(w / width), float(h / height))
                movie.draw(canvas, 0.0, 0.0)
                canvas.restore()

            return bitmap

        still = False
        if still_format and kind == "tgs":
            still = identical_frames(range(count), draw_sample, config)

        if cancelled():
            raise InterruptedError("Cancelled")

        output = still_format if still else target
        if on_conversion and output != kind:
            on_conversion(output)

        if still or target in ("json", "tgs"):
            if output in ("json", "tgs"):
                with open(dest, "wb") as out:
                    if output == "json":
                        out.write(payload)
                    else:
                        with open(source, "rb") as src:
                            out.write(src.read())
            else:
                write_still(bitmap, dest, output, meta)

            return output

        def render(i):
            if report is not None:
                report(i, frames)

            sample = i * count // frames if kind == "tgs" else i * duration * 1000 // frames
            return draw_sample(sample)

        if target == "gif":
            encode_gif(dest, w, h, frames, duration, render)
        else:
            encode_video(dest, target, w, h, fps, frames, render)
    finally:
        if bitmap is not None:
            bitmap.recycle()
        if lottie is not None:
            lottie.recycle()

        if drawable is not None:
            drawable.releaseForGenerateCache()
            drawable.recycle(False)
