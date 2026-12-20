def gif_lzw(pixels):
    output = bytearray()
    codes = {}
    width, next_code = 9, 258
    bits, count = 256, 9
    prefix = pixels[0]

    for value in pixels[1:]:
        key = (prefix << 8) | value
        found = codes.get(key)
        if found is not None:
            prefix = found
            continue

        bits |= prefix << count
        count += width
        if next_code == 1 << width and width < 12:
            width += 1

        if next_code < 4096:
            codes[key] = next_code
            next_code += 1
        else:
            bits |= 256 << count
            count += width
            codes.clear()
            width, next_code = 9, 258

        while count >= 8:
            output.append(bits & 255)
            bits >>= 8
            count -= 8

        prefix = value

    bits |= prefix << count
    count += width
    if next_code == 1 << width and width < 12:
        width += 1

    bits |= 257 << count
    count += width
    while count > 0:
        output.append(bits & 255)
        bits >>= 8
        count -= 8

    return output


def gif_start(out, w, h):
    out.write(b"GIF89a" + struct.pack("<HHBBB", w, h, 247, 0, 0))
    for i in range(256):
        out.write(bytes(((i >> 5) * 255 // 7, ((i >> 2) & 7) * 255 // 7, (i & 3) * 85)))

    out.write(b"!\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")


def gif_frame(out, w, h, rgba, delay, previous=None):
    n = w * h
    r = int.from_bytes(rgba[::4], "little") & int.from_bytes(b"\xe0" * n, "little")
    g = (int.from_bytes(rgba[1::4], "little") >> 3) & int.from_bytes(b"\x1c" * n, "little")
    b = (int.from_bytes(rgba[2::4], "little") >> 6) & int.from_bytes(b"\x03" * n, "little")
    packed = r | g | b

    pixels = packed.to_bytes(n, "little")
    top = 0
    if previous is not None:
        delta = packed ^ previous
        if not delta:
            w = h = 1
            pixels = pixels[:1]
        else:
            top = ((delta & -delta).bit_length() - 1) // (8 * w)
            bottom = (delta.bit_length() - 1) // (8 * w) + 1
            pixels = pixels[top * w : bottom * w]
            h = bottom - top

    out.write(b"!\xf9\x04\x04" + struct.pack("<H", delay) + b"\x00\x00,")
    out.write(struct.pack("<HHHHBB", 0, top, w, h, 0, 8))
    data = gif_lzw(pixels)

    for i in range(0, len(data), 255):
        block = data[i : i + 255]
        out.write(bytes([len(block)]))
        out.write(block)

    out.write(b"\x00")
    return packed


def rgba_to_i420(data, w, h):
    n = w * h
    if len(data) != 4 * n:
        raise ValueError("Unexpected bitmap stride")

    def channel(offset):
        lanes = bytearray(n * 2)
        lanes[::2] = data[offset::4]
        return int.from_bytes(lanes, "little")

    r, g, b = (channel(i) for i in range(3))
    y = 66 * r + 129 * g + 25 * b + int.from_bytes(b"\x80\x10" * n, "little")
    bias = int.from_bytes(b"\x80\x80" * n, "little")

    def chroma(value):
        samples = value.to_bytes(n * 2, "little")[1::4]
        return b"".join(samples[i : i + w // 2] for i in range(0, n // 2, w))

    return (
        y.to_bytes(n * 2, "little")[1::2]
        + chroma(bias + 112 * b - 38 * r - 74 * g)
        + chroma(bias + 112 * r - 94 * g - 18 * b)
    )


def encode_video(path, fmt, w, h, fps, frames, render):
    try:
        encode_stream(path, fmt, w, h, fps, frames, render, True)
    except InterruptedError:
        raise
    except Exception as first:
        try:
            encode_stream(path, fmt, w, h, fps, frames, render, False)
        except InterruptedError:
            raise
        except Exception as second:
            raise RuntimeError(
                "YUV: %s\nSurface: %s" % (str(first)[:240], str(second)[:240])
            ) from second


def encode_stream(path, fmt, w, h, fps, frames, render, planar):
    Codec = jclass("android.media.MediaCodec")
    Format = jclass("android.media.MediaFormat")
    Muxer = jclass("android.media.MediaMuxer")
    mime = "video/avc" if fmt == "mp4" else "video/x-vnd.on2.vp8"
    config = Format.createVideoFormat(mime, w, h)

    for key, value in (
        ("color-format", 19 if planar else 0x7F000789),
        ("bitrate", max(600000, w * h * 7)),
        ("frame-rate", fps),
        ("i-frame-interval", 1),
    ):
        config.setInteger(key, value)

    if planar:
        codec_names = (
            ("c2.android.avc.encoder", "OMX.google.h264.encoder")
            if fmt == "mp4"
            else ("c2.android.vp8.encoder", "OMX.google.vp8.encoder")
        )

        try:
            codec = Codec.createByCodecName(codec_names[0])
        except Exception:
            codec = Codec.createByCodecName(codec_names[1])
    else:
        codec = Codec.createEncoderByType(mime)

    muxer = surface = None
    track, written = -1, 0
    info = jclass("android.media.MediaCodec$BufferInfo")()

    def drain(final):
        nonlocal track, written
        deadline = time.monotonic() + 15
        while True:
            idx = codec.dequeueOutputBuffer(info, 20000 if final else 0)
            if idx == -1:
                if not final:
                    return

                if time.monotonic() > deadline:
                    raise TimeoutError("Video encoder timed out")

                continue

            if idx == -2:
                track = muxer.addTrack(codec.getOutputFormat())
                muxer.start()
            elif idx >= 0:
                try:
                    if info.size and not (info.flags & 2):
                        info.presentationTimeUs = written * 1000000 // fps
                        muxer.writeSampleData(track, codec.getOutputBuffer(idx), info)
                        written += 1

                    if info.flags & 4:
                        return
                finally:
                    codec.releaseOutputBuffer(idx, False)

    try:
        codec.configure(config, None, None, 1)
        if planar:
            pixels = jclass("java.nio.ByteBuffer").allocate(w * h * 4)
        else:
            surface = codec.createInputSurface()

        codec.start()
        muxer = Muxer(path, 0 if fmt == "mp4" else 1)
        if planar:
            for i in range(frames + 1):
                deadline = time.monotonic() + 10
                while True:
                    drain(False)
                    idx = codec.dequeueInputBuffer(10000)
                    if idx >= 0:
                        break

                    if time.monotonic() > deadline:
                        raise TimeoutError("Video input timeout")

                pts = i * 1000000 // fps
                if i == frames:
                    codec.queueInputBuffer(idx, 0, 0, pts, 4)
                    break

                pixels.clear()
                render(i).copyPixelsToBuffer(pixels)
                data = rgba_to_i420(bytes(pixels.array()), w, h)
                buf = codec.getInputBuffer(idx)
                buf.clear()
                buf.put(data, 0, len(data))
                codec.queueInputBuffer(idx, 0, len(data), pts, 0)
        else:
            for i in range(frames):
                drain(False)
                bitmap = render(i)
                canvas = surface.lockHardwareCanvas()

                try:
                    canvas.drawColor(-16777216)
                    canvas.drawBitmap(bitmap, 0.0, 0.0, None)
                finally:
                    surface.unlockCanvasAndPost(canvas)

            codec.signalEndOfInputStream()

        drain(True)
        if written != frames:
            raise RuntimeError("Incomplete video: %d/%d" % (written, frames))

        muxer.stop()
    finally:
        for resource in (surface, codec, muxer):
            if resource is not None:
                try:
                    resource.release()
                except Exception:
                    pass


def identical_frames(samples, draw, config):
    first = None

    try:
        for sample in samples:
            current = draw(sample)
            if first is None:
                first = current.copy(config, False)
                if first is None:
                    return False
            elif not first.sameAs(current):
                return False

        return first is not None
    finally:
        if first is not None:
            first.recycle()


def encode_gif(dest, w, h, frames, duration, render, require_motion=False):
    buf = jclass("java.nio.ByteBuffer").allocate(w * h * 4)
    changed = False
    with open(dest, "wb") as out:
        gif_start(out, w, h)
        previous = None
        for i in range(frames):
            buf.clear()
            render(i).copyPixelsToBuffer(buf)
            delay = round((i + 1) * duration / (10 * frames)) - round(i * duration / (10 * frames))
            packed = gif_frame(out, w, h, bytes(buf.array()), max(1, delay), previous)

            if previous is not None and packed != previous:
                changed = True

            previous = packed

        out.write(b";")

    if require_motion and not changed:
        raise RuntimeError("GIF: no frame changes detected")
