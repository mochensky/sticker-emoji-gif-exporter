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


def frame_limit(target, options):
    limit = options["fps"] or (25 if target == "gif" else 30)
    return min(50, limit) if target == "gif" else limit


def convert_video_frames(source, kind, target, dest, cancelled, options, report, still_format):
    from bisect import bisect_right

    stamps, duration = video_timeline(source, cancelled)
    reader = sticker_decoder(source)
    first = output = None
    video = target in ("mp4", "webm")

    try:
        config = jclass("android.graphics.Bitmap$Config").ARGB_8888
        initial = reader.getNextFrame(False)
        if initial is None:
            raise RuntimeError("WebM: cannot decode first frame")

        first = initial.copy(config, False)
        w, h = fit_size(
            first.getWidth(),
            first.getHeight(),
            options["size"],
            None if options["size"] or video else 512,
        )
        if video:
            w, h = w + w % 2, h + h % 2

        if len(stamps) == 1 and target != "frame":
            if target is None:
                return True

            if still_format:
                write_still(first, dest, still_format, options)
                return still_format

            raise RuntimeError("WebM: only one video frame")

        if target is None or (still_format and target != "frame"):
            for i in range(1, len(stamps)):
                if cancelled():
                    raise InterruptedError()

                frame = reader.getNextFrame(False)
                if frame is None:
                    raise RuntimeError("WebM: decode failed")

                if not first.sameAs(frame):
                    break
            else:
                if target is None:
                    return True

                write_still(first, dest, still_format, options)
                return still_format

            if target is None:
                return False

        output = jclass("android.graphics.Bitmap").createBitmap(w, h, config)
        canvas = jclass("android.graphics.Canvas")(output)
        bounds = jclass("android.graphics.Rect")(0, 0, w, h)
        paint = jclass("android.graphics.Paint")(2)
        limit = frame_limit(target, options)
        fps = max(1, min(limit, round(len(stamps) * 1000000 / duration)))
        frames = max(2, round(duration * fps / 1000000))
        if not video:
            frames = max(2, min(len(stamps), round(duration * limit / 1000000)))

        background = 0
        if kind == "video":
            background = -16777216
        elif video:
            background = options["background"]

        pos = -1
        frame = None

        def advance(wanted):
            nonlocal pos, frame
            while pos < wanted:
                if cancelled():
                    raise InterruptedError()

                frame = reader.getNextFrame(False)
                if frame is None:
                    raise RuntimeError("WebM: missing frame %d" % (pos + 1))

                pos += 1

        def restart():
            nonlocal reader, pos
            reader.recycle()
            reader = None
            reader = sticker_decoder(source)
            pos = -1

        if target == "frame":
            restart()
            advance((len(stamps) - 1) * options["frame"] // 2)
            write_still(frame, dest, "png", options)
            return "png"

        def render(i):
            if i == 0:
                restart()

            if report is not None:
                report(i, frames)

            wanted = (
                i
                if frames == len(stamps)
                else max(0, bisect_right(stamps, (i * duration + duration // 2) // frames) - 1)
            )
            advance(wanted)
            if cancelled():
                raise InterruptedError()

            output.eraseColor(jint(background))
            canvas.drawBitmap(frame, None, bounds, paint)
            return output

        if video:
            encode_video(dest, target, w, h, fps, frames, render)
            check_video_motion(dest, frames, cancelled)
        else:
            encode_animation(
                dest, target, w, h, frames, duration / 1000, render, kind == "video", True
            )
    finally:
        if reader is not None:
            reader.recycle()
        if first is not None:
            first.recycle()

        if output is not None:
            output.recycle()


def tgs_bytes(data):
    return data if data.startswith(b"\x1f\x8b") else gzip.compress(data, 9, mtime=0)


def convert_animation(
    source,
    kind,
    target,
    dest,
    cancelled,
    options,
    report=None,
    still_format=None,
    on_conversion=None,
):
    if kind in ("webm", "video"):
        return convert_video_frames(
            source, kind, target, dest, cancelled, options, report, still_format
        )

    Bitmap = jclass("android.graphics.Bitmap")
    config = jclass("android.graphics.Bitmap$Config").ARGB_8888
    movie = lottie = drawable = bitmap = backdrop = None
    video = target in ("mp4", "webm")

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

        fps = min(rate, frame_limit(target, options))
        frames = max(1, round(duration * fps / 1000))
        limit = 512 if kind != "tgs" and not video else 1280
        w, h = fit_size(width, height, options["size"], None if options["size"] else limit)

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

            bitmap.eraseColor(jint(0))
            if lottie is not None:
                result = lottie.getFrame(sample, bitmap, True)
                attempts = 0
                while result == -5 and attempts < 100:
                    if cancelled():
                        raise InterruptedError("Cancelled")

                    time.sleep(0.01)
                    result = lottie.getFrame(sample, bitmap, True)
                    attempts += 1

                if result < 0:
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
        if target is None:
            return identical_frames(range(count), draw_sample, config)

        if target == "frame":
            last_sample = count - 1 if kind == "tgs" else duration * 1000 - 1
            draw_sample(last_sample * options["frame"] // 2)
        elif still_format and kind == "tgs":
            still = identical_frames(range(count), draw_sample, config)

        if cancelled():
            raise InterruptedError("Cancelled")

        output = "png" if target == "frame" else still_format if still else target
        if on_conversion and output != kind:
            on_conversion(output)

        if still or target in ("json", "tgs", "frame"):
            if output in ("json", "tgs"):
                with open(dest, "wb") as out:
                    if output == "json":
                        out.write(payload)
                    else:
                        out.write(tgs_bytes(payload))
            else:
                write_still(bitmap, dest, output, options, meta if kind == "tgs" else None)

            return output

        if video and (w % 2 or h % 2):
            bitmap.recycle()
            w, h = w + w % 2, h + h % 2
            bitmap = Bitmap.createBitmap(w, h, config)
            canvas = jclass("android.graphics.Canvas")(bitmap)

        def render(i):
            if report is not None:
                report(i, frames)

            sample = i * count // frames if kind == "tgs" else i * duration * 1000 // frames
            frame = draw_sample(sample)
            if backdrop is None:
                return frame

            backdrop.eraseColor(jint(options["background"]))
            surface.drawBitmap(frame, 0.0, 0.0, None)
            return backdrop

        if video and options["background"] != -16777216:
            backdrop = Bitmap.createBitmap(w, h, config)
            surface = jclass("android.graphics.Canvas")(backdrop)

        if not video:
            encode_animation(dest, target, w, h, frames, duration, render)
        else:
            encode_video(dest, target, w, h, fps, frames, render)
    finally:
        if bitmap is not None:
            bitmap.recycle()
        if backdrop is not None:
            backdrop.recycle()
        if lottie is not None:
            lottie.recycle()

        if drawable is not None:
            drawable.releaseForGenerateCache()
            drawable.recycle(False)


def is_motionless(source, kind, cancelled):
    options = {"size": 0, "fps": 0, "background": 0, "frame": 0}
    return bool(convert_animation(source, kind, None, None, cancelled, options))
