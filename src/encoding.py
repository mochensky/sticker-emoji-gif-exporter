class GifWriter:
    unit = 10

    def __init__(self, out, w, h, opaque):
        self.out, self.size, self.opaque = out, (w, h), opaque
        self.previous = None
        out.write(b"GIF89a" + struct.pack("<HHBBB", w, h, 0, 0, 0))
        out.write(b"!\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")

    def encode(self, bitmap, pixels):
        image = Image.frombuffer("RGBa", self.size, pixels, "raw", "RGBa", 0, 1).convert("RGBA")
        colors = image.convert("RGB")
        params = {}

        if self.opaque:
            box = (0, 0, *self.size)
            if self.previous is not None:
                box = ImageChops.difference(colors, self.previous).getbbox() or (0, 0, 1, 1)

            self.previous = colors
            frame = colors.crop(box).quantize(256, dither=0)
        else:
            solid = image.getchannel("A").point([0] * 128 + [255] * 128)
            box = solid.getbbox() or (0, 0, 1, 1)
            frame = colors.crop(box).quantize(255, dither=0)
            palette = (frame.getpalette() or [])[:765]
            frame.putpalette(palette + [0] * (768 - len(palette)))
            frame.paste(255, mask=ImageChops.invert(solid.crop(box)))
            params["transparency"] = 255

        data = io.BytesIO()
        frame.save(data, "GIF", optimize=False, interlace=0, **params)
        return box, data.getvalue()

    def write(self, frame, delay):
        (left, top, right, bottom), data = frame
        bits = data[10] & 7
        pos = 13 + 3 * (2 << bits)
        table = data[13:pos]
        flags, transparent = 4 if self.opaque else 8, 0

        while data[pos] == 0x21:
            if data[pos + 1] == 0xF9 and data[pos + 3] & 1:
                flags |= 1
                transparent = data[pos + 6]

            pos += 2
            while data[pos]:
                pos += data[pos] + 1
            pos += 1

        layout = data[pos + 9]
        pos += 10
        if layout & 0x80:
            bits = layout & 7
            table = data[pos : pos + 3 * (2 << bits)]
            pos += len(table)

        self.out.write(struct.pack("<4BHBB", 0x21, 0xF9, 4, flags, delay, transparent, 0))
        self.out.write(
            struct.pack(
                "<BHHHHB", 0x2C, left, top, right - left, bottom - top, 0x80 | layout & 0x40 | bits
            )
        )
        self.out.write(table)
        self.out.write(data[pos:-1])

    def finish(self):
        self.out.write(b";")


class ApngWriter:
    unit = 1

    def __init__(self, out, w, h, opaque):
        self.out, self.size = out, (w, h)
        self.previous = None
        self.frames = self.sequence = 0
        out.write(b"\x89PNG\r\n\x1a\n")
        self.chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        self.control = out.tell()
        self.chunk(b"acTL", struct.pack(">II", 0, 0))

    def chunk(self, name, data):
        self.out.write(struct.pack(">I", len(data)) + name + data)
        self.out.write(struct.pack(">I", zlib.crc32(name + data)))

    def encode(self, bitmap, pixels):
        image = Image.frombuffer("RGBa", self.size, pixels, "raw", "RGBa", 0, 1).convert("RGBA")
        raw = Image.frombytes("CMYK", self.size, image.tobytes())
        box = (0, 0, *self.size)
        if self.previous is not None:
            box = ImageChops.difference(raw, self.previous).getbbox() or (0, 0, 1, 1)

        self.previous = raw
        data = io.BytesIO()
        image.crop(box).save(data, "PNG")
        data = data.getvalue()

        parts, pos = [], 8
        while pos < len(data):
            size = int.from_bytes(data[pos : pos + 4], "big")
            if data[pos + 4 : pos + 8] == b"IDAT":
                parts.append(data[pos + 8 : pos + 8 + size])
            pos += size + 12

        return box, b"".join(parts)

    def write(self, frame, delay):
        (left, top, right, bottom), data = frame
        layout = (self.sequence, right - left, bottom - top, left, top, delay, 1000, 0, 0)
        self.chunk(b"fcTL", struct.pack(">5IHHBB", *layout))
        self.sequence += 1

        if self.frames:
            self.chunk(b"fdAT", struct.pack(">I", self.sequence) + data)
            self.sequence += 1
        else:
            self.chunk(b"IDAT", data)

        self.frames += 1

    def finish(self):
        self.chunk(b"IEND", b"")
        self.out.seek(self.control)
        self.chunk(b"acTL", struct.pack(">II", self.frames, 0))


class WebpWriter:
    unit = 1

    def __init__(self, out, w, h, opaque):
        self.out, self.size = out, (w, h)
        canvas = (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
        out.write(b"RIFF\x00\x00\x00\x00WEBP")
        self.chunk(b"VP8X", b"\x12\x00\x00\x00" + canvas)
        self.chunk(b"ANIM", b"\x00" * 6)

    def chunk(self, name, data):
        self.out.write(name + struct.pack("<I", len(data)) + data + b"\x00" * (len(data) % 2))

    def encode(self, bitmap, pixels):
        data = compress_bitmap(bitmap, "webp", 90)
        parts, pos = [], 12
        while pos + 8 <= len(data):
            size = int.from_bytes(data[pos + 4 : pos + 8], "little")
            end = pos + 8 + size + size % 2
            if data[pos : pos + 4] in (b"ALPH", b"VP8 ", b"VP8L"):
                parts.append(data[pos:end])
            pos = end

        if not parts:
            raise RuntimeError("WebP: frame compression failed")

        return b"".join(parts)

    def write(self, frame, delay):
        w, h = self.size
        layout = (0, 0, w - 1, h - 1, delay)
        header = b"".join(value.to_bytes(3, "little") for value in layout)
        self.chunk(b"ANMF", header + b"\x02" + frame)

    def finish(self):
        size = self.out.tell() - 8
        self.out.seek(4)
        self.out.write(struct.pack("<I", size))


def encode_animation(dest, fmt, w, h, frames, duration, render, opaque=False, require_motion=False):
    buffer = jclass("java.nio.ByteBuffer").allocate(w * h * 4)
    previous = pending = None
    start = count = 0

    with open(dest, "wb") as out:
        writer = {"gif": GifWriter, "png": ApngWriter, "webp": WebpWriter}[fmt](out, w, h, opaque)

        for i in range(frames):
            bitmap = render(i)
            buffer.clear()
            bitmap.copyPixelsToBuffer(buffer)
            pixels = bytes(buffer.array())
            if pixels == previous:
                continue

            now = round(i * duration / (frames * writer.unit))
            if pending is not None:
                writer.write(pending, min(65535, max(1, now - start)))

            pending = writer.encode(bitmap, pixels)
            previous, start = pixels, now
            count += 1

        writer.write(pending, min(65535, max(1, round(duration / writer.unit) - start)))
        writer.finish()

    if require_motion and count < 2:
        raise RuntimeError(fmt.upper() + ": no frame changes detected")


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
                    canvas.drawColor(jint(-16777216))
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
