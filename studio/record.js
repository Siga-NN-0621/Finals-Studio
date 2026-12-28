/* Offline rendering worker. Each invocation resets the whole time line. */
async ({ chapter, mode, width, height, useAvc }) => {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const { fps, frames, cues } = chapter.time[mode];
  const starts = new Set(cues.map((c) => c.start));
  let next = 0;
  if (useAvc) {
    if (typeof VideoEncoder === "undefined") throw Error("AVC unavailable");
    const config = {
      codec: "avc1.64002A",
      width,
      height,
      framerate: fps,
      bitrate: Math.round(width * height * fps * 0.115 + 1200000),
      latencyMode: "realtime",
      hardwareAcceleration: "prefer-software",
      avc: { format: "annexb" },
    };
    if (!(await VideoEncoder.isConfigSupported(config)).supported)
      throw Error("Unsupported AVC profile");
    let chunks = [],
      received = 0,
      failure = "";
    const writer = new VideoEncoder({
      output: (chunk) => {
        const ix = Math.round((chunk.timestamp * fps) / 1e6);
        if (ix !== received++) failure = "Encoder dropped or reordered frames";
        const bytes = new Uint8Array(chunk.byteLength);
        chunk.copyTo(bytes);
        chunks.push(bytes);
      },
      error: (e) => {
        failure = String(e);
      },
    });
    writer.configure(config);
    window.capture = async (end) => {
      while (next < end) {
        if (failure) throw Error(failure);
        FinalsMotion.draw(canvas, chapter, mode, next);
        const us = (n) => Math.round((n * 1e6) / fps);
        const vf = new VideoFrame(canvas, { timestamp: us(next), duration: us(next + 1) - us(next) });
        writer.encode(vf, { keyFrame: next % (fps * 3) === 0 || starts.has(next) });
        vf.close();
        next++;
        while (writer.encodeQueueSize > 8) await new Promise((resolve) => setTimeout(resolve, 2));
      }
      if (end === frames) {
        await writer.flush();
        writer.close();
        if (received !== frames || failure) throw Error(failure || "Unexpected frame count");
      }
      const size = chunks.reduce((n, b) => n + b.length, 0);
      const joined = new Uint8Array(size);
      let offset = 0;
      for (const bytes of chunks) {
        joined.set(bytes, offset);
        offset += bytes.length;
      }
      chunks = [];
      if (joined.toBase64) return joined.toBase64();
      const parts = [];
      for (let k = 0; k < size; k += 16384)
        parts.push(String.fromCharCode(...joined.subarray(k, k + 16384)));
      return btoa(parts.join(""));
    };
  } else {
    window.capture = (end) => {
      const parts = [];
      while (next < end) {
        FinalsMotion.draw(canvas, chapter, mode, next++);
        parts.push(canvas.toDataURL("image/jpeg", 0.97).split(",")[1]);
      }
      return parts;
    };
  }
};
